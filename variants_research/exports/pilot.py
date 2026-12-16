"""Muestra técnica fija de 10–20 productos del export mixto; sin importación al PIM."""
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from ..catalog import digest
from ..research.local import NOT_FOUND, LocalReviewer
from ..storage import atomic_json, read_json
from ..telemetry import Run, count
from .assistance import enqueue
from .evidence import evidence_reports
from .inventory import pilot_candidates
from .proposal import reconcile, save_metrics
from .status import REVIEWED
from .workflow import prepare, workflow

FINISHED = {"completed", "needs_review"}
NEEDS_AI = "needs_ai"  # sin IA no se pudo demostrar; solo Codex lo retoma


def prepare_pilot(path, root, *, size=12, slugs=None, mapping=None):
    if not isinstance(size, int) or isinstance(size, bool) or not 10 <= size <= 20:
        raise ValueError("La muestra fija requiere de 10 a 20 productos")
    frame, info, folder = prepare(path, root, mapping)
    eligible = pilot_candidates(frame, info)
    by_slug = {g["slug"]: g for g in eligible}
    if slugs is None:
        if len(eligible) < size:
            raise ValueError("El export no tiene suficientes productos técnicamente elegibles")
        selected = [eligible[0]]
        # Incluir singles y parents si ambos existen, sin fingir resultados de investigación.
        for kind in ("parent", "single"):
            candidate = next((g for g in eligible if g["kind"] == kind and g not in selected), None)
            if candidate and len(selected) < size:
                selected.append(candidate)
        selected += [g for g in eligible if g not in selected][:size - len(selected)]
    else:
        if (not isinstance(slugs, list) or len(slugs) != size or any(not isinstance(s, str) for s in slugs)
                or len(set(slugs)) != size or any(s not in by_slug for s in slugs)):
            raise ValueError("La selección debe contener 10–20 Slugs distintos y técnicamente elegibles")
        selected = [by_slug[slug] for slug in slugs]
    brands = {g["brand"] for g in selected}
    if len(brands) != 1:
        raise ValueError("La muestra debe pertenecer a una sola marca; indique su selección exacta")
    selection = [g["slug"] for g in selected]
    manifest = {"version": 1, "mode": "technical", "source": info["source"],
                "source_sha256": info["sha256"], "scope": folder.parent.name,
                "brand": next(iter(brands)), "size": size, "slugs": selection,
                "selection_sha256": digest(selection), "kinds": dict(Counter(g["kind"] for g in selected)),
                "existing_references": sum(len(g["references"]) for g in selected),
                "eligibility": "declared_unoptimized", "import_ready": False,
                "notice": "Export declarado sin investigar ni optimizar. Solo el Status del programa acredita avance; falta auditar la muestra y aceptar contrato PIM."}
    path = folder / ("piloto-" + digest(selection)[:12] + ".json")
    if path.exists():
        if read_json(path) != manifest:
            raise ValueError("El manifiesto existente fue modificado; revise su selección antes de sustituirlo")
    else:
        atomic_json(path, manifest)
    return {**manifest, "manifest": str(path)}


def load_pilot(path, root, manifest_path, mapping=None):
    frame, info, folder = prepare(path, root, mapping)
    manifest_path = Path(manifest_path).resolve()
    if not manifest_path.is_relative_to(folder.resolve()):
        raise ValueError("El manifiesto no pertenece al alcance actual del export")
    manifest = read_json(manifest_path)
    selection = manifest.get("slugs")
    if (manifest.get("mode") != "technical" or manifest.get("source_sha256") != info["sha256"]
            or manifest.get("scope") != folder.parent.name or manifest.get("source") != info["source"]
            or not isinstance(selection, list) or not 10 <= len(selection) <= 20
            or not all(isinstance(s, str) for s in selection) or len(set(selection)) != len(selection)
            or manifest.get("size") != len(selection) or manifest.get("selection_sha256") != digest(selection)
            or manifest_path.name != "piloto-" + digest(selection)[:12] + ".json"):
        raise ValueError("El archivo, código o selección del piloto cambió; prepare una nueva muestra")
    by_slug = {g["slug"]: g for g in pilot_candidates(frame, info)}
    if (any(s not in by_slug for s in selection)
            or {by_slug[s]["brand"] for s in selection} != {manifest.get("brand")}):
        raise ValueError("La selección del piloto dejó de ser elegible o tiene acciones PIM pendientes")
    return frame, info, folder, manifest


def _run_pilot(path, root, manifest_path, *, mapping=None, engine=None, assist=False):
    engine = engine or LocalReviewer()
    frame, info, folder, manifest = load_pilot(path, root, manifest_path, mapping)
    journal_path = Path(manifest_path).with_suffix(".progress.json")
    journal = read_json(journal_path, {})
    selection = manifest["slugs"]
    skipped = FINISHED | ({NEEDS_AI} if isinstance(engine, LocalReviewer) else set())
    try:
        for slug in selection:
            if journal.get(slug, {}).get("state") in skipped:
                count("products_resumed")
                continue
            journal[slug] = {"state": "started", "updated_at": datetime.now(UTC).isoformat()}
            atomic_json(journal_path, journal)
            result = workflow(path, root, slug=slug, investigate=True, mapping=mapping, engine=engine)
            # Si el sitio oficial no tiene la referencia, la IA tampoco la demostraría.
            helps = any(item["outcome"] != NOT_FOUND for item in result.get("needs_ai", []))
            journal[slug] = {"state": NEEDS_AI if helps else result["status"],
                             "updated_at": datetime.now(UTC).isoformat()}
            atomic_json(journal_path, journal)
    finally:
        # Reconstruir siempre con toda la muestra: no perder propuestas de productos anteriores.
        combined = reconcile(frame, info, folder, evidence_reports(root), target_slugs=selection)
    if assist:
        combined["assistance"] = enqueue(frame, info, folder, evidence_reports(root), root)
    ledger = read_json(folder / "status.json")
    states = [ledger["products"][slug]["Status"] for slug in selection]
    combined["pilot"] = {"manifest": str(Path(manifest_path)), "size": len(selection),
                         "processed": sum(journal.get(s, {}).get("state") in FINISHED for s in selection),
                         "needs_ai": sum(journal.get(s, {}).get("state") == NEEDS_AI for s in selection),
                         "mode": "technical", "manual_audit_pending": any(s not in REVIEWED for s in states),
                         "validated_products": states.count("validated"), "rejected_products": states.count("rejected")}
    return combined


def run_pilot(path, root, manifest_path, **kwargs):
    with Run(root, "mixed_pilot", file=Path(path).name) as run:
        result = _run_pilot(path, root, manifest_path, **kwargs)
        run.data.update(result=result["status"], source_sha256=result["source_sha256"])
    return save_metrics(result, run)
