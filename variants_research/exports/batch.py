"""Recorrido de pendientes por bloques, con guardado por producto y parada por acceso."""
import math
import time

from ..frame import TEXT, Board, short
from ..research.local import LocalReviewer
from ..storage import atomic_json, read_json
from ..telemetry import Run
from .assistance import GROUP, enqueue, resume
from .evidence import evidence_reports
from .inventory import MAX_REFERENCES, child_indexes
from .outcomes import access_failed, load_attempts, retryable
from .proposal import reconcile, save_metrics
from .status import REVIEWED, labelled
from .workflow import prepare, workflow

MAX_FAILURES = 4  # seguidos; antes de cada reintento ya se esperó cada vez más


def _unattempted(info, folder):
    products = read_json(folder / "status.json", {}).get("products", {})
    attempted = load_attempts(folder)
    return [group for group in info["groups"] if group["eligible"]
            and len(group["references"]) <= MAX_REFERENCES
            and products.get(group["slug"], {}).get("Status", "pending") == "pending"
            and any(str(index) not in attempted for index in child_indexes(group))]


def next_group(info, folder):
    return next(iter(_unattempted(info, folder)), None)


def remaining_time(done, elapsed, left):
    """Estimación con el ritmo real de la corrida; vacía hasta tener tres productos."""
    if done < 3 or left < 1:
        return ""
    hours, minutes = divmod(math.ceil(elapsed / done * left / 5 / 60) * 5 if elapsed / done * left > 600
                            else max(1, math.ceil(elapsed / done * left / 60)), 60)
    return "≈ " + (f"{hours} h {minutes} min" if hours else f"{minutes} min")


def failed_groups(info, folder):
    """Productos sin respuesta del sitio, primero los que llevan más tiempo sin intentarse."""
    products = read_json(folder / "status.json", {}).get("products", {})
    attempts, found = load_attempts(folder), []
    for group in info["groups"]:
        tried = [attempts[str(index)] for index in child_indexes(group) if str(index) in attempts]
        failed = [attempt.get("attempted_at", "") for attempt in tried if retryable(attempt)]
        if (failed and group["eligible"] and len(group["references"]) <= MAX_REFERENCES
                and products.get(group["slug"], {}).get("Status") not in REVIEWED):
            found.append((max(failed), group))
    return [group for _, group in sorted(found, key=lambda item: item[0])]


def _selection(info, folder):
    """Primero lo que nunca se intentó; al final, una sola vez, lo que falló por acceso."""
    while group := next_group(info, folder):
        yield group, False
    seen = set()
    while group := next((g for g in failed_groups(info, folder) if g["slug"] not in seen), None):
        seen.add(group["slug"])
        yield group, True


def _stop_reason(errors, failures):
    if any(marker in error for error in errors for marker in ("(blocked)", "(challenge)", "(cooldown)")):
        return "access_restriction"
    return "repeated_access_errors" if failures >= MAX_FAILURES else ""


def _estimate(info, folder, processed, started, initial, size):
    """Una familia puede resolver varios pendientes a la vez: cuenta lo que de verdad ha bajado la lista."""
    pending, retries = len(_unattempted(info, folder)), len(failed_groups(info, folder))
    elapsed = time.monotonic() - started
    if size is not None:
        return remaining_time(len(processed), elapsed, min(size - len(processed), pending + retries))
    return remaining_time(max(len(processed), initial - pending), elapsed, pending + retries)


def _announce(board, group, number, size, again):
    references = len(group["references"])
    board.say()
    board.say((f"{number} de {size}   " if size else f"{number}   ") + short(group["title"], 48), TEXT)
    board.wait(("Reintentando" if again else "Buscando en la web oficial")
               + (f" · {references} referencias" if references > 1 else ""))


def _outcome(board, folder, slug, failed, size, estimate):
    status = read_json(folder / "status.json")
    text = ("↻  Sin respuesta; se reintentará" if failed
            else labelled(status["products"][slug]["Status"]))
    missing = " · ".join(filter(None, ["" if size else f"faltan {status['counts'].get('pending', 0)}", estimate]))
    board.say("   " + text + (f"   ·   {missing}" if missing else ""))


def run_batch(path, root, *, size=20, assist=False, mapping=None):
    if size is not None and (type(size) is not int or size < 1):
        raise ValueError("El lote debe ser un entero positivo o completo")
    frame, info, folder = prepare(path, root, mapping)
    processed, failures, reason = [], 0, "completed"
    started, initial = time.monotonic(), len(_unattempted(info, folder))
    if assist:
        resume(root)
    with Run(root, "export_batch", file=str(path).replace("\\", "/").split("/")[-1]) as run, Board("INVESTIGANDO") as board:
        board.say("· Ctrl+C para detener. El avance se guarda siempre.")
        try:
            selection = _selection(info, folder)
            while size is None or len(processed) < size:
                group, again = next(selection, (None, False))
                if group is None:
                    reason = "no_unattempted_products"
                    break
                _announce(board, group, len(processed) + 1, size, again)
                workflow(path, root, slug=group["slug"], investigate=True, mapping=mapping,
                         engine=LocalReviewer(), retry=again)
                processed.append(group["slug"])
                attempts = load_attempts(folder)
                errors = [attempts.get(str(index), {}).get("reason", "") for index in child_indexes(group)]
                failures = failures + 1 if any(access_failed({"reason": error}) for error in errors) else 0
                _outcome(board, folder, group["slug"], failures, size,
                         _estimate(info, folder, processed, started, initial, size))
                if assist:
                    enqueue(frame, info, folder, evidence_reports(root), root, minimum=GROUP)
                stop = _stop_reason(errors, failures)
                if stop:
                    reason = stop
                    break
        except BaseException:
            reason = "interrupted"
            raise
        finally:
            board.wait("Guardando resultados")
            result = reconcile(frame, info, folder, evidence_reports(root), target_slugs=processed or None)
            result["batch"] = {"requested": size, "processed": len(processed), "slugs": processed,
                               "stop_reason": reason, "access_errors": len(failed_groups(info, folder)),
                               "remaining": read_json(folder / "status.json")["counts"].get("pending", 0)}
            atomic_json(folder / "ultimo_lote.json", result["batch"])
            run.data["result"] = reason
        if assist:
            result["assistance"] = enqueue(frame, info, folder, evidence_reports(root), root)
    return save_metrics(result, run)
