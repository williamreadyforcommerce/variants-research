"""Recorrido de pendientes por bloques, con guardado por producto y parada por acceso."""
from ..research.local import LocalReviewer
from ..storage import atomic_json, read_json
from ..telemetry import Run
from .assistance import resume
from .evidence import evidence_reports
from .inventory import MAX_REFERENCES, child_indexes
from .outcomes import load_attempts
from .proposal import reconcile, save_metrics
from .workflow import prepare, workflow


def next_group(info, folder):
    products = read_json(folder / "status.json", {}).get("products", {})
    attempted = load_attempts(folder)
    return next((group for group in info["groups"] if group["eligible"]
                 and len(group["references"]) <= MAX_REFERENCES
                 and products.get(group["slug"], {}).get("Status", "pending") == "pending"
                 and any(str(index) not in attempted for index in child_indexes(group))), None)


def run_batch(path, root, *, size=20, assist=False, mapping=None):
    if size is not None and (type(size) is not int or size < 1):
        raise ValueError("El lote debe ser un entero positivo o completo")
    frame, info, folder = prepare(path, root, mapping)
    processed, failures, reason = [], 0, "completed"
    if assist:
        resume(root)
    with Run(root, "export_batch", file=str(path).replace("\\", "/").split("/")[-1]) as run:
        try:
            while size is None or len(processed) < size:
                group = next_group(info, folder)
                if group is None:
                    reason = "no_unattempted_products"
                    break
                print(f"Producto {len(processed) + 1}" + (f"/{size}" if size else "") +
                      f": {group['title']} ({group['slug']})", flush=True)
                workflow(path, root, slug=group["slug"], investigate=True, mapping=mapping,
                         engine=LocalReviewer(), assist=assist)
                processed.append(group["slug"])
                attempts = load_attempts(folder)
                errors = [attempts.get(str(index), {}).get("reason", "") for index in child_indexes(group)]
                access = any("Visita detenida en " in error for error in errors)
                failures = failures + 1 if access else 0
                if any(marker in error for error in errors for marker in ("(blocked)", "(challenge)", "(cooldown)")):
                    reason = "access_restriction"
                    break
                if failures >= 3:
                    reason = "repeated_access_errors"
                    break
        except BaseException:
            reason = "interrupted"
            raise
        finally:
            result = reconcile(frame, info, folder, evidence_reports(root), target_slugs=processed or None)
            result["batch"] = {"requested": size, "processed": len(processed), "slugs": processed,
                               "stop_reason": reason, "remaining": read_json(folder / "status.json")["counts"].get("pending", 0)}
            atomic_json(folder / "ultimo_lote.json", result["batch"])
            run.data["result"] = reason
    return save_metrics(result, run)
