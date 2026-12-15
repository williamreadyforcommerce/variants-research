"""Muestra técnica fija de 10–20 productos del export mixto; sin importación al PIM."""
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from catalog import digest
from export_workflow import evidence_reports, prepare, reconcile, save_json, workflow


def prepare_pilot(path, root, *, size=12, slugs=None, mapping=None):
    if not isinstance(size, int) or isinstance(size, bool) or not 10 <= size <= 20:
        raise ValueError("La muestra fija requiere de 10 a 20 productos")
    frame, info, folder = prepare(path, root, mapping)
    eligible = [g for g in info["groups"] if g["eligible"] and len(g["references"]) <= 20
                and all(frame.iloc[i]["Action"] in {"", "No Change"} for i in g["indexes"])]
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
                "source_sha256": info["sha256"], "scope": folder.name,
                "brand": next(iter(brands)), "size": size, "slugs": selection,
                "selection_sha256": digest(selection), "kinds": dict(Counter(g["kind"] for g in selected)),
                "existing_references": sum(len(g["references"]) for g in selected),
                "eligibility": "declared_unoptimized", "import_ready": False,
                "notice": "Export declarado sin investigar ni optimizar. Solo el Status del programa acredita avance; falta auditar la muestra y aceptar contrato PIM."}
    path = folder / ("piloto-" + digest(selection)[:12] + ".json")
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        if previous != manifest:
            raise ValueError("El manifiesto existente fue modificado; revise su selección antes de sustituirlo")
    else:
        save_json(path, manifest)
    return {**manifest, "manifest": str(path)}


def load_pilot(path, root, manifest_path, mapping=None):
    frame, info, folder = prepare(path, root, mapping)
    manifest_path = Path(manifest_path).resolve()
    if not manifest_path.is_relative_to(folder.resolve()):
        raise ValueError("El manifiesto no pertenece al alcance actual del export")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    selection = manifest.get("slugs")
    if (manifest.get("mode") != "technical" or manifest.get("source_sha256") != info["sha256"]
            or manifest.get("scope") != folder.name or manifest.get("source") != info["source"]
            or not isinstance(selection, list) or not 10 <= len(selection) <= 20
            or not all(isinstance(s, str) for s in selection) or len(set(selection)) != len(selection)
            or manifest.get("size") != len(selection) or manifest.get("selection_sha256") != digest(selection)
            or manifest_path.name != "piloto-" + digest(selection)[:12] + ".json"):
        raise ValueError("El archivo, código o selección del piloto cambió; prepare una nueva muestra")
    by_slug = {g["slug"]: g for g in info["groups"]}
    if (any(s not in by_slug or not by_slug[s]["eligible"] or len(by_slug[s]["references"]) > 20 for s in selection)
            or {by_slug[s]["brand"] for s in selection} != {manifest.get("brand")}):
        raise ValueError("La selección del piloto dejó de ser elegible")
    if any(frame.iloc[i]["Action"] not in {"", "No Change"} for s in selection for i in by_slug[s]["indexes"]):
        raise ValueError("La muestra contiene acciones PIM pendientes de aplicar")
    return frame, info, folder, manifest


def _run_pilot(path, root, manifest_path, *, mapping=None, engine=None):
    frame, info, folder, manifest = load_pilot(path, root, manifest_path, mapping)
    journal_path = Path(manifest_path).with_suffix(".progress.json")
    journal = json.loads(journal_path.read_text(encoding="utf-8")) if journal_path.exists() else {}
    selection = manifest["slugs"]
    try:
        for slug in selection:
            if journal.get(slug, {}).get("state") in {"completed", "needs_review"}:
                from telemetry import count
                count("products_resumed")
                continue
            journal[slug] = {"state": "started", "updated_at": datetime.now(timezone.utc).isoformat()}
            save_json(journal_path, journal)
            result = workflow(path, root, slug=slug, investigate=True, mapping=mapping, engine=engine)
            journal[slug] = {"state": result["status"], "updated_at": datetime.now(timezone.utc).isoformat()}
            save_json(journal_path, journal)
    finally:
        # Reconstruir siempre con toda la muestra: no perder propuestas de productos anteriores.
        combined = reconcile(frame, info, folder, evidence_reports(root), target_slugs=selection)
    ledger = json.loads((folder / "status.json").read_text(encoding="utf-8"))
    states = [ledger["products"][slug]["Status"] for slug in selection]
    combined["pilot"] = {"manifest": str(Path(manifest_path)), "size": len(selection),
                         "processed": len([s for s in selection if journal.get(s, {}).get("state") in {"completed", "needs_review"}]),
                         "mode": "technical", "manual_audit_pending": any(s not in {"validated", "rejected"} for s in states),
                         "validated_products": states.count("validated"), "rejected_products": states.count("rejected")}
    save_json(folder / "plan.json", combined)
    return combined


def run_pilot(path, root, manifest_path, **kwargs):
    from telemetry import Run
    with Run(root, "mixed_pilot", file=Path(path).name) as run:
        result = _run_pilot(path, root, manifest_path, **kwargs)
        run.data["result"] = result["status"]
        run.data["source_sha256"] = result["source_sha256"]
    result["metrics"] = {"path": str(run.path), **run.data}
    save_json(Path(result["csv"]).parent / "plan.json", result)
    return result
