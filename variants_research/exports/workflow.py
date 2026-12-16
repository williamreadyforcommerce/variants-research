"""Alcance de un export, reconstrucción conservadora e investigación por producto."""
import hashlib
import logging
import shutil
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from ..catalog import digest
from ..codex import CodexUnavailable
from ..paths import DATA, evidence_dir, export_dir
from ..policy import load_rules, normalize
from ..research.local import LocalReviewer, NeedsAI
from ..research.trial import trial
from ..storage import atomic_json, read_json
from ..telemetry import Run, count
from .assistance import adopt, enqueue
from .evidence import evidence_reports
from .inventory import MAX_REFERENCES, child_indexes, inventory, select_slug
from .outcomes import AWAITING, REOPENED, access_failed, unfinished
from .proposal import reconcile, save_metrics
from .status import REVIEWED, initial_status, mark_researching
from .tables import field_roles, read_table

VERSION = "mixed-export-actions-5"
# El estado va al final: si la copia se interrumpe, la siguiente apertura la repite.
INHERITED = ("progreso.json", AWAITING, "opciones.json", "agrupacion.json", "titulos.json", "combinaciones.json",
             "reviews.json", "plan.json", "status.json")

logger = logging.getLogger(__name__)


def inspect_local(path, root, mapping=None):
    """Lee el export y resuelve su carpeta sin escribir nada."""
    path, root = Path(path).resolve(), Path(root).resolve()
    roles, rules = field_roles(mapping), load_rules()
    frame = read_table(path, numeric=roles)
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()
    # Identidad semántica estable. Un cambio incompatible debe incrementar VERSION;
    # formatear, mover código o cambiar la interfaz no crea otra investigación.
    scope = digest([fingerprint, path.suffix.lower(), rules, roles, VERSION])[:16]
    folder = export_dir(root, scope)
    info = inventory(frame)
    info.update(source=str(path), sha256=fingerprint, columns=list(frame.columns), version=VERSION,
                format=path.suffix.lower(), inspected_at=datetime.now(UTC).isoformat(),
                source_modified_at=datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
                rules=rules, field_roles=roles, snapshot=str(folder / "fuente.json"),
                status_counts={"pending": info["products"]})
    ledger = read_json((folder if (folder / "status.json").exists() else _previous(folder, info) or folder)
                       / "status.json", {})
    if ledger.get("authority") == "script" and ledger.get("source_sha256") == fingerprint:
        info["status_counts"] = dict(Counter(p["Status"] for p in ledger["products"].values()))
    return frame, info, folder


def _previous(folder, info):
    """Última propuesta del mismo archivo hecha con otras reglas o con la carpeta sin separar."""
    found = []
    exports = folder.parent.parent
    for path in (*exports.glob("export-*/status.json"), *exports.glob(f"export-*/{DATA}/status.json")):
        inventory = read_json(path.parent / "inventario.json", {})
        if path.parent != folder and all(inventory.get(key) == info[key] for key in ("sha256", "version", "field_roles")):
            found.append((path.stat().st_mtime, path.parent))
    return max(found)[1] if found else None


def _inherit(folder, info):
    """Unas reglas nuevas conservan el avance; solo se repite lo que las anteriores no podían resolver."""
    previous = _previous(folder, info)
    if previous is None:
        return
    adopt(folder.parents[2], previous, folder)
    reopened = set()
    for name in INHERITED:
        data = read_json(previous / name, None)
        if data is None:
            continue
        if name in ("progreso.json", AWAITING):
            retired = {key for key, attempt in data.items()
                       if any(reason in attempt.get("reason", "") for reason in REOPENED)}
            reopened |= {data[key]["slug"] for key in retired}
            data = {key: attempt for key, attempt in data.items() if key not in retired}
        if name == "status.json":
            for slug in reopened:
                data["products"][slug] = {"Status": "pending", "reason": "Las reglas nuevas permiten volver a intentarlo"}
            data["counts"] = dict(Counter(product["Status"] for product in data["products"].values()))
        atomic_json(folder / name, data)
    _archive(previous.parent if previous.name == DATA else previous, folder.parents[2])


def _archive(previous, root):
    """Aparta la propuesta sustituida, sin borrarla. Si está en uso, se queda donde estaba."""
    target = root / "archive" / "exports" / previous.name
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        previous.rename(target)
    except OSError:
        logger.warning("La carpeta anterior %s está en uso; puedes moverla a archive más tarde.", previous.name)


def prepare(path, root, mapping=None):
    """Crea o recupera la carpeta del alcance con una copia exacta del origen."""
    frame, info, folder = inspect_local(path, root, mapping)
    path = Path(path)
    if not (folder / "status.json").exists():
        _inherit(folder, info)
    folder.mkdir(parents=True, exist_ok=True)
    original = folder / ("original" + path.suffix.lower())
    if not original.exists():
        shutil.copyfile(path, original)
    if hashlib.sha256(original.read_bytes()).hexdigest() != info["sha256"]:
        raise ValueError("La copia de origen no coincide con la huella del export.")
    atomic_json(folder / "fuente.json", {"sha256": info["sha256"], "columns": list(frame.columns),
                                         "records": frame.to_dict("records")})
    atomic_json(folder / "inventario.json", info)
    initial_status(info, folder)
    return frame, info, folder


def workflow(path, root, *, slug=None, product_number=None, investigate=False, mapping=None, engine=None,
             retry=False, refresh=False, assist=False):
    """Reconstruye la propuesta; con `investigate`, consulta antes un solo producto."""
    with Run(root, "investigate_product" if investigate else "reconstruct",
             file=Path(path).name, slug=slug, product_number=product_number) as run:
        frame, info, folder = prepare(path, root, mapping)
        slug = select_slug(info, slug=slug, product_number=product_number)
        awaiting = []
        if investigate:
            group = _researchable_group(info, slug)
            reviewed = read_json(folder / "status.json")["products"][slug]["Status"] in REVIEWED
            if reviewed and not retry and not refresh:
                count("products_resumed")
            else:
                awaiting = _investigate(frame, info, folder, root, group, engine, retry=retry, refresh=refresh)
        result = reconcile(frame, info, folder, evidence_reports(root), target_slug=slug)
        if awaiting:
            result["needs_ai"] = awaiting
        run.data.update(result=result["status"], source_sha256=result["source_sha256"])
    if assist:
        result["assistance"] = enqueue(frame, info, folder, evidence_reports(root), root)
    return save_metrics(result, run)


def _researchable_group(info, slug):
    group = next((g for g in info["groups"] if g["slug"] == slug), None)
    if group is None or not group["eligible"]:
        raise ValueError("Seleccione un Slug elegible del inventario antes de investigar")
    if len(group["references"]) > MAX_REFERENCES:
        raise ValueError(f"El ensayo por producto admite hasta {MAX_REFERENCES} referencias existentes; "
                         "revisar este alcance")
    return group


def _keep_pending(folder, journal, key, previous, slug, reason):
    """No fue un intento: la referencia sigue pendiente y se consultará al reanudar."""
    journal.pop(key)
    access_error = access_failed({"reason": str(reason)})
    # Una respuesta nueva del sitio sustituye a la anterior; un fallo de acceso la conserva.
    if previous and not unfinished(previous) and not getattr(reason, "outcome", ""):
        journal[key] = previous
    answered = key in journal or read_json(folder / AWAITING, {}).get(key, {}).get("outcome")
    if access_error and answered:
        atomic_json(folder / "progreso.json", journal)
        return
    if access_error:
        journal[key] = {"slug": slug, "status": "access_error", "reason": str(reason), "outcome": "",
                        "attempted_at": datetime.now(UTC).isoformat()}
    atomic_json(folder / "progreso.json", journal)
    mark_researching(folder, slug, status="needs_review" if access_error else "pending",
                     reason=f"Sin demostrar todavía: {reason}")
    if isinstance(reason, NeedsAI):
        path = folder / AWAITING
        atomic_json(path, {**read_json(path, {}), key: {"slug": slug, "reason": str(reason), "outcome": reason.outcome,
                                                     "page": reason.page}})


def _investigate(frame, info, folder, root, group, engine, *, retry, refresh):
    """Investiga las referencias sin evidencia y guarda el avance después de cada una.

    Devuelve las que la revisión local deja pendientes para Codex.
    """
    slug, records = group["slug"], frame.to_dict("records")
    reports = evidence_reports(root)
    journal_path = folder / "progreso.json"
    journal = read_json(journal_path, {})
    awaiting = []
    for index in child_indexes(group):
        row, key = records[index], str(index)
        known = {ref for r in reports if normalize(r["brand"]) == normalize(group["brand"]) for ref in r["variants"]}
        if row["Part Numbers"] in known and not refresh:
            count("references_reused")
            continue
        if key in journal and not retry and not refresh:
            count("references_not_repeated")
            logger.info("Referencia ya intentada; estado %s. No se repite automáticamente.", journal[key]["status"])
            continue
        engine = engine or LocalReviewer()
        logger.info("Investigar referencia %s del producto %s", row["Part Numbers"], slug)
        # El SKU no se usa para buscar: solo es la clave local del ensayo.
        item = {"Brands": group["brand"], "Part Numbers": row["Part Numbers"],
                "Barcodes": row["Barcodes"],
                "SKU": row["SKU"] or "local-" + digest([info["sha256"], index])[:12],
                "Title": records[group["indexes"][0]]["Title"]}
        previous = journal.get(key)
        journal[key] = {"slug": slug, "source_row": index + 2, "status": "started"}
        atomic_json(journal_path, journal)
        mark_researching(folder, slug)
        try:
            report = trial(None, group["brand"], Path(root), engine, item=item, refresh=refresh)
        except (CodexUnavailable, NeedsAI) as pause:
            _keep_pending(folder, journal, key, previous, slug, pause)
            if isinstance(pause, CodexUnavailable):
                raise
            logger.info("Referencia %s sin demostrar: %s", row["Part Numbers"], pause)
            count("references_left_for_ai")
            awaiting.append({"reference": row["Part Numbers"], "reason": str(pause), "outcome": pause.outcome})
            continue
        except BaseException as error:
            name = type(error).__name__
            journal[key].update(status="interrupted", reason=name)
            atomic_json(journal_path, journal)
            mark_researching(folder, slug, status="needs_review", reason="Intento interrumpido: " + name)
            try:
                reconcile(frame, info, folder, evidence_reports(root), target_slug=slug)
            except (OSError, ValueError):
                logger.warning("No se pudo regenerar la copia; el intento interrumpido permanece registrado.")
            raise
        journal[key].update(status=report["status"], reason=report.get("reason") or report.get("error", ""),
                            outcome=report.get("outcome", ""), page=report.get("page", ""),
                            report=str(evidence_dir(root, digest(item)[:16]) / "informe.json"))
        atomic_json(journal_path, journal)
        reports = evidence_reports(root)
        # Guardar la propuesta después de cada referencia para poder reanudar.
        reconcile(frame, info, folder, reports, target_slug=slug)
    return awaiting
