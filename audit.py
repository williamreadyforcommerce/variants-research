"""Status propio del programa y revisión local de propuestas indivisibles."""
import getpass
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from catalog import digest

STATES = {"pending", "researching", "researched", "needs_review", "validated", "rejected"}
LABELS = {"pending": "Pendiente", "researching": "Investigando", "researched": "Investigado · falta revisión",
          "needs_review": "Requiere revisión", "validated": "Validado", "rejected": "Rechazado"}


def save(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def initial_status(info, folder):
    path = folder / "status.json"
    if not path.exists():
        save(path, {"source_sha256": info["sha256"], "authority": "script", "counts": {"pending": len(info["groups"])}, "products": {
            g["slug"]: {"Status": "pending", "reason": "Export recibido sin investigar ni optimizar"}
            for g in info["groups"]}})


def mark_researching(folder, slug, *, status="researching", reason="Investigación en curso"):
    path = folder / "status.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["products"][slug] = {"Status": status, "reason": reason}
    data["counts"] = dict(Counter(product["Status"] for product in data["products"].values()))
    save(path, data)


def build_review(frame, info, output, lineage, operations, reports, folder):
    """Conecta donantes y destinos para que una revisión nunca rompa un traslado."""
    source = frame.to_dict("records")
    groups = {g["slug"]: g for g in info["groups"]}
    row_group = {i: g["slug"] for g in info["groups"] for i in g["indexes"]}
    parents = {slug: slug for slug in groups}
    slug_owner = {g["slug"]: g["slug"] for g in info["groups"]}

    def find(slug):
        while parents[slug] != slug:
            parents[slug] = parents[parents[slug]]
            slug = parents[slug]
        return slug

    for row, origin in zip(output, lineage):
        if origin["role"] == "new_parent":
            slug_owner[row["Slug"]] = row_group[origin["template_index"]]
        elif origin["role"] == "new_single":
            slug_owner[row["Slug"]] = row_group[origin["copied_from_index"]]
    assigned = []
    for row, origin in zip(output, lineage):
        index = origin.get("source_index")
        owner = row_group[index] if index is not None else slug_owner.get(row["Slug"])
        if owner is None:
            raise ValueError("Fila de propuesta sin producto de origen")
        assigned.append(owner)
        copied = origin.get("copied_from_index")
        if copied is not None:
            parents[find(row_group[copied])] = find(owner)
    components = {}
    for slug in groups:
        components.setdefault(find(slug), []).append(slug)
    op_map = {op["slug"]: op for op in operations}
    journal_path = folder / "progreso.json"
    journal = json.loads(journal_path.read_text(encoding="utf-8")) if journal_path.exists() else {}
    cases, group_case = {}, {}
    for slugs in components.values():
        case_id = digest(sorted(slugs))[:16]
        for slug in slugs:
            group_case[slug] = case_id
        indexes = [i for slug in slugs for i in groups[slug]["indexes"]]
        proposals = [row for row, owner in zip(output, assigned) if owner in slugs]
        proof = sorted({path for slug in slugs for path in op_map[slug].get("evidence", [])}
                       | {journal[str(i)]["report"] for i in indexes if str(i) in journal and journal[str(i)].get("report")})
        proof_digests = []
        for path in proof:
            p = Path(path)
            proof_digests.append([str(p), digest(p.read_text(encoding="utf-8")) if p.is_file() else "missing"])
        fingerprint = digest([info["sha256"], folder.name, sorted(slugs), [source[i] for i in indexes],
                              proposals, proof_digests, [op_map[s] for s in slugs]])
        eligible = (all(op_map[s]["status"] == "proposed" and op_map[s]["fully_researched"] for s in slugs)
                    and bool(proof) and all(Path(filename).is_file() for filename in proof))
        attempted = any(str(i) in journal for i in indexes)
        issues = [reason for slug in slugs for reason in groups[slug]["issues"]]
        has_proposal = any(op_map[s]["status"] == "proposed" for s in slugs)
        reason = "; ".join(sorted({op_map[s].get("reason", "") for s in slugs} - {""}))
        attempts = [journal[str(i)] for i in indexes if str(i) in journal]
        failures = sorted({attempt.get("reason", "") for attempt in attempts if attempt.get("status") not in {"confirmed", "single"}} - {""})
        if failures:
            reason += "; " + "; ".join(failures)
        reported_problem = reason and not reason.startswith("Falta evidencia confirmada")
        base = "researched" if eligible else "needs_review" if attempted or issues or has_proposal or reported_problem else "pending"
        cases[case_id] = {"id": case_id, "slugs": slugs, "fingerprint": fingerprint,
                          "can_validate": eligible, "Status": base, "reason": reason,
                          "source_rows": [i + 2 for i in indexes], "before": [source[i] for i in indexes],
                          "proposed": proposals, "evidence": proof,
                          "attempts": attempts,
                          "action_counts": dict(Counter(row["Action"] for row in proposals))}
    return cases, group_case, assigned


def apply_review(frame, info, output, lineage, operations, reports, folder):
    from actions import validate_plan
    cases, group_case, assigned = build_review(frame, info, output, lineage, operations, reports, folder)
    decisions_path = folder / "reviews.json"
    decisions = json.loads(decisions_path.read_text(encoding="utf-8")) if decisions_path.exists() else {"latest": {}, "history": []}
    rejected = set()
    for case_id, case in cases.items():
        decision = decisions["latest"].get(case_id)
        if decision and decision["fingerprint"] == case["fingerprint"]:
            if decision["decision"] == "validated" and case["can_validate"]:
                case["Status"] = "validated"
            elif decision["decision"] == "rejected":
                case["Status"] = "rejected"
                rejected.add(case_id)
            case["review"] = decision
        elif decision:
            case["previous_review_stale"] = True
    source = frame.to_dict("records")
    effective, origins, owners = [], [], []
    for row, origin, owner in zip(output, lineage, assigned):
        case_id = group_case[owner]
        if case_id in rejected:
            index = origin.get("source_index")
            if index is None:
                continue
            row = dict(source[index])
            origin = {"source_index": index, "role": "original", "before": source[index], "after": row}
        effective.append(row)
        origins.append(origin)
        owners.append(owner)
    # Rechazar restaura componentes completos y vuelve a comprobar todas las invariantes.
    validate_plan(source, effective, origins, info)
    products = {}
    for group in info["groups"]:
        case = cases[group_case[group["slug"]]]
        products[group["slug"]] = {"Status": case["Status"], "case_id": case["id"],
                                   "fingerprint": case["fingerprint"], "reason": case["reason"],
                                   "title": group["title"], "kind": group["kind"], "brand": group["brand"]}
        if case.get("review") and case["Status"] in {"validated", "rejected"}:
            products[group["slug"]].update(reviewed_at=case["review"]["at"], reviewer=case["review"]["reviewer"])
    for row, origin, owner in zip(effective, origins, owners):
        row["Status"] = products[owner]["Status"]
        origin["after"] = row
    for op in operations:
        op["Status"] = products[op["slug"]]["Status"]
        op["case_id"] = products[op["slug"]]["case_id"]
    for case in cases.values():
        for row in case["proposed"]:
            row["Status"] = case["Status"]
    ledger = {"source_sha256": info["sha256"], "authority": "script", "products": products,
              "counts": dict(Counter(product["Status"] for product in products.values()))}
    return effective, origins, operations, ledger, cases


def refresh_plan(path, root, mapping=None):
    from export_workflow import prepare, reconcile, evidence_reports
    frame, info, folder = prepare(path, root, mapping)
    previous_path = folder / "plan.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else {}
    result = reconcile(frame, info, folder, evidence_reports(root),
                       target_slug=previous.get("requested_slug"), target_slugs=previous.get("requested_slugs"))
    if previous.get("metrics"):
        result["metrics"] = previous["metrics"]
        save(previous_path, result)
    return info, folder, result


def review_case(path, root, *, product_number=None, slug=None, mapping=None):
    info, folder, _ = refresh_plan(path, root, mapping)
    if product_number is not None:
        if slug is not None or not 1 <= product_number <= len(info["groups"]):
            raise ValueError("Seleccione un producto del inventario")
        slug = info["groups"][product_number - 1]["slug"]
    status = json.loads((folder / "status.json").read_text(encoding="utf-8"))
    cases = json.loads((folder / "cases.json").read_text(encoding="utf-8"))
    if slug is None:
        return {"counts": status["counts"], "products": status["products"], "folder": str(folder)}
    if slug not in status["products"]:
        raise ValueError("Producto de revisión desconocido")
    case = cases[status["products"][slug]["case_id"]]
    facts, links = [], set()
    for filename in case["evidence"]:
        p = Path(filename)
        if not p.is_file():
            continue
        report = json.loads(p.read_text(encoding="utf-8"))
        evidence = report.get("evidence", {})
        links.update(s["url"] for s in evidence.get("sources", []) if s.get("url"))
        for fact in evidence.get("facts", []):
            facts.append({k: fact[k] for k in ("ref", "model", "options", "statement") if k in fact})
    return {**case, "facts": facts, "urls": sorted(links), "folder": str(folder)}


def _decide(path, root, *, slug=None, product_number=None, decision, fingerprint, note="", reviewer=None, mapping=None):
    if decision not in {"validated", "rejected", "pending"}:
        raise ValueError("Decisión de revisión desconocida")
    case = review_case(path, root, slug=slug, product_number=product_number, mapping=mapping)
    if "fingerprint" not in case or fingerprint != case["fingerprint"]:
        raise ValueError("La propuesta cambió desde su lectura; vuelva a revisarla")
    if decision == "validated" and not case["can_validate"]:
        raise ValueError("No se puede validar sin evidencia completa para todos los productos relacionados")
    if decision == "rejected" and not note.strip():
        raise ValueError("Indique el motivo del rechazo")
    folder = Path(case["folder"])
    reviews_path = folder / "reviews.json"
    reviews = json.loads(reviews_path.read_text(encoding="utf-8")) if reviews_path.exists() else {"latest": {}, "history": []}
    entry = {"case_id": case["id"], "slugs": case["slugs"], "fingerprint": fingerprint,
             "decision": decision, "reviewer": reviewer or getpass.getuser(), "note": note[:2000],
             "at": datetime.now(timezone.utc).isoformat()}
    reviews["latest"][case["id"]] = entry
    reviews["history"].append(entry)
    save(reviews_path, reviews)
    from telemetry import count
    count("review_decisions")
    _, _, result = refresh_plan(path, root, mapping)
    return {"decision": entry, "status_counts": result["status_counts"], "xlsx": result["xlsx"]}


def decide(path, root, **kwargs):
    from telemetry import Run
    with Run(root, "review_decision", file=Path(path).name) as run:
        result = _decide(path, root, **kwargs)
    result["metrics"] = str(run.path)
    return result
