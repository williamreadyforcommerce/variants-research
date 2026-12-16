"""Revisión local: consulta de casos y decisiones explícitas vinculadas a su huella."""
import getpass
from datetime import UTC, datetime
from pathlib import Path

from ..research.local import NO_VARIANTS
from ..storage import atomic_json, read_json
from ..telemetry import Run, count
from . import combine
from .assistance import enqueue
from .evidence import evidence_reports
from .grouping import review_groups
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
    """Revisa con la IA los grupos dudosos y los nombres de opción, y reconstruye la propuesta."""
    with Run(root, "clarify_options", file=Path(path).name) as run:
        frame, info, folder = prepare(path, root, mapping)
        reports = evidence_reports(root)
        if engine is None:
            _, _, result = refresh_plan(path, root, mapping)
            result["assistance"] = enqueue(frame, info, folder, reports, root, resume=True)
            run.data.update(result="queued")
        else:
            engine, reviewed = review_groups(frame.to_dict("records"), info, folder, reports, engine)
            combine.review(info, folder, reports, engine)
            clarify(info, folder, combine.apply(reports, folder), engine)
            _, _, result = refresh_plan(path, root, mapping)
            result["grouping"]["reviewed"] = reviewed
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


def _save_decisions(folder, cases, decision, note, reviewer):
    entries = [{"case_id": case["id"], "slugs": case["slugs"], "fingerprint": case["fingerprint"],
                "decision": decision, "reviewer": reviewer or getpass.getuser(), "note": note[:2000],
                "at": datetime.now(UTC).isoformat()} for case in cases]
    reviews = load_reviews(folder)
    reviews["latest"].update({entry["case_id"]: entry for entry in entries})
    reviews["history"] += entries
    atomic_json(folder / "reviews.json", reviews)
    count("review_decisions", len(entries))
    return entries


def unchanged_products(path, root, *, mapping=None):
    """Productos con ficha oficial sin opciones que esperan tu aprobación."""
    _, folder, _ = refresh_plan(path, root, mapping)
    products = read_json(folder / "status.json")["products"].values()
    return [product for product in products if product["Status"] == NO_VARIANTS]


def approve_unchanged(path, root, fingerprints, *, reviewer=None, mapping=None):
    """Aprueba juntos los productos mostrados; ninguno si alguna propuesta cambió desde su lectura."""
    with Run(root, "review_decision", file=Path(path).name):
        current = {product["case_id"]: product["fingerprint"] for product in unchanged_products(path, root, mapping=mapping)}
        if not fingerprints or any(current.get(case) != value for case, value in fingerprints.items()):
            raise ValueError("La propuesta cambió desde su lectura; vuelva a revisarla")
        _, _, folder = prepare(path, root, mapping)
        cases = read_json(folder / "cases.json")
        _save_decisions(folder, [cases[case] for case in fingerprints], "validated",
                        "Sin variantes publicadas; aprobado en grupo", reviewer)
        _, _, result = refresh_plan(path, root, mapping)
    return result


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
        entry, = _save_decisions(Path(case["folder"]), [case], decision, note, reviewer)
        _, _, result = refresh_plan(path, root, mapping)
    return {"decision": entry, "status_counts": result["status_counts"], "xlsx": result["xlsx"],
            "metrics": str(run.path)}
