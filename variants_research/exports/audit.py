"""Revisión local: consulta de casos y decisiones explícitas vinculadas a su huella."""
import getpass
from datetime import UTC, datetime
from pathlib import Path

from ..storage import atomic_json, read_json
from ..telemetry import Run, count
from .evidence import evidence_reports
from .inventory import select_slug
from .options import clarify
from .proposal import reconcile, save_metrics
from .status import REVIEWED, load_reviews
from .workflow import prepare


def refresh_plan(path, root, mapping=None):
    """Reconstruye con la evidencia vigente, conservando la selección y la medición previas."""
    frame, info, folder = prepare(path, root, mapping)
    plan_path = folder / "plan.json"
    previous = read_json(plan_path, {})
    result = reconcile(frame, info, folder, evidence_reports(root),
                       target_slug=previous.get("requested_slug"), target_slugs=previous.get("requested_slugs"))
    if previous.get("metrics"):
        result["metrics"] = previous["metrics"]
        atomic_json(plan_path, result)
    return info, folder, result


def clarify_export(path, root, *, mapping=None, engine=None):
    """Revisa con la IA los nombres de opción pendientes y reconstruye la propuesta."""
    with Run(root, "clarify_options", file=Path(path).name) as run:
        _, info, folder = prepare(path, root, mapping)
        clarify(info, folder, evidence_reports(root), engine)
        _, _, result = refresh_plan(path, root, mapping)
        run.data.update(result=result["status"], source_sha256=result["source_sha256"])
    return save_metrics(result, run)


def review_case(path, root, *, product_number=None, slug=None, mapping=None):
    info, folder, _ = refresh_plan(path, root, mapping)
    slug = select_slug(info, slug=slug, product_number=product_number)
    status = read_json(folder / "status.json")
    if slug is None:
        return {"counts": status["counts"], "products": status["products"], "folder": str(folder)}
    if slug not in status["products"]:
        raise ValueError("Producto de revisión desconocido")
    case = read_json(folder / "cases.json")[status["products"][slug]["case_id"]]
    facts, links = [], set()
    for proof in map(Path, case["evidence"]):
        if not proof.is_file():
            continue
        evidence = read_json(proof).get("evidence", {})
        links.update(s["url"] for s in evidence.get("sources", []) if s.get("url"))
        facts.extend({k: fact[k] for k in ("ref", "model", "options", "statement") if k in fact}
                     for fact in evidence.get("facts", []))
    return {**case, "facts": facts, "urls": sorted(links), "folder": str(folder)}


def decide(path, root, *, slug=None, product_number=None, decision, fingerprint, note="", reviewer=None, mapping=None):
    with Run(root, "review_decision", file=Path(path).name) as run:
        if decision not in {*REVIEWED, "pending"}:
            raise ValueError("Decisión de revisión desconocida")
        case = review_case(path, root, slug=slug, product_number=product_number, mapping=mapping)
        if "fingerprint" not in case or fingerprint != case["fingerprint"]:
            raise ValueError("La propuesta cambió desde su lectura; vuelva a revisarla")
        if decision == "validated" and not case["can_validate"]:
            raise ValueError("No se puede validar sin evidencia completa para todos los productos relacionados")
        if decision == "rejected" and not note.strip():
            raise ValueError("Indique el motivo del rechazo")
        entry = {"case_id": case["id"], "slugs": case["slugs"], "fingerprint": fingerprint,
                 "decision": decision, "reviewer": reviewer or getpass.getuser(), "note": note[:2000],
                 "at": datetime.now(UTC).isoformat()}
        folder = Path(case["folder"])
        reviews = load_reviews(folder)
        reviews["latest"][case["id"]] = entry
        reviews["history"].append(entry)
        atomic_json(folder / "reviews.json", reviews)
        count("review_decisions")
        _, _, result = refresh_plan(path, root, mapping)
    return {"decision": entry, "status_counts": result["status_counts"], "xlsx": result["xlsx"],
            "metrics": str(run.path)}
