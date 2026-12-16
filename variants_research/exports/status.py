"""Status propio del programa: casos indivisibles y efecto de las decisiones guardadas."""
from collections import Counter
from pathlib import Path

from ..catalog import digest
from ..paths import sheets_dir
from ..storage import atomic_json, read_json
from .actions import MISSING_EVIDENCE, validate_plan
from .information import without_links
from .outcomes import STATUSES, case_detail, load_attempts

LABELS = {"pending": "Pendiente", "researching": "Investigando", "researched": "Con variantes",
          "needs_review": "Por revisar", "no_variants": "Sin variantes publicadas",
          "not_found": "No encontrado", "validated": "Aprobado", "rejected": "Rechazado"}
MARKS = {"researched": "✓", "validated": "✓", "no_variants": "=", "not_found": "–"}


def labelled(status):
    return f"{MARKS.get(status, '!')}  {LABELS[status]}"
REVIEWED = {"validated", "rejected"}


def initial_status(info, folder):
    path = folder / "status.json"
    if not path.exists():
        atomic_json(path, {
            "source_sha256": info["sha256"], "authority": "script", "counts": {"pending": len(info["groups"])},
            "products": {g["slug"]: {"Status": "pending", "reason": "Export recibido sin investigar ni optimizar"}
                         for g in info["groups"]}})


def mark_researching(folder, slug, *, status="researching", reason="Investigación en curso"):
    path = folder / "status.json"
    data = read_json(path)
    data["products"][slug] = {"Status": status, "reason": reason}
    data["counts"] = _counts(data["products"])
    atomic_json(path, data)


def load_reviews(folder):
    return read_json(folder / "reviews.json", {"latest": {}, "history": []})


def _counts(products):
    return dict(Counter(product["Status"] for product in products.values()))


def build_review(frame, info, output, lineage, operations, folder):
    """Conecta donantes y destinos para que una revisión nunca rompa un traslado."""
    source = frame.to_dict("records")
    groups = {g["slug"]: g for g in info["groups"]}
    owners, components = _link_products(info, output, lineage)
    component_of = {slug: number for number, slugs in enumerate(components) for slug in slugs}
    proposals = [[] for _ in components]
    for row, owner in zip(output, owners, strict=True):
        proposals[component_of[owner]].append(row)
    by_slug = {op["slug"]: op for op in operations}
    journal = read_json(folder / "progreso.json", {})
    # Lo ya investigado sin una respuesta útil requiere revisión; no vuelve a figurar como pendiente.
    journal = {**{key: attempt for key, attempt in load_attempts(folder).items()
                  if not attempt.get("outcome")}, **journal}
    cases, group_case = {}, {}
    for slugs, rows in zip(components, proposals, strict=True):
        case = _case(slugs, source, [groups[s] for s in slugs], rows, [by_slug[s] for s in slugs],
                     journal, [info["sha256"], sheets_dir(folder).name])
        cases[case["id"]] = case
        group_case.update(dict.fromkeys(slugs, case["id"]))
    return cases, group_case, owners


def _link_products(info, output, lineage):
    """Dueño de cada fila y productos unidos por algún traslado entre ellos."""
    row_group = {i: g["slug"] for g in info["groups"] for i in g["indexes"]}
    slug_owner = {g["slug"]: g["slug"] for g in info["groups"]}
    parents = dict(slug_owner)

    def find(slug):
        while parents[slug] != slug:
            parents[slug] = parents[parents[slug]]
            slug = parents[slug]
        return slug

    for row, origin in zip(output, lineage, strict=True):
        if origin["role"] == "new_parent":
            slug_owner[row["Slug"]] = row_group[origin["template_index"]]
        elif origin["role"] == "new_single":
            slug_owner[row["Slug"]] = row_group[origin["copied_from_index"]]
    owners = []
    for row, origin in zip(output, lineage, strict=True):
        index = origin.get("source_index")
        owner = row_group[index] if index is not None else slug_owner.get(row["Slug"])
        if owner is None:
            raise ValueError("Fila de propuesta sin producto de origen")
        owners.append(owner)
        copied = origin.get("copied_from_index")
        if copied is not None:
            parents[find(row_group[copied])] = find(owner)
    components = {}
    for group in info["groups"]:
        components.setdefault(find(group["slug"]), []).append(group["slug"])
    return owners, list(components.values())


def _case(slugs, source, groups, proposals, operations, journal, scope):
    indexes = [i for group in groups for i in group["indexes"]]
    before = [source[i] for i in indexes]
    attempts = [journal[str(i)] for i in indexes if str(i) in journal]
    proof = sorted({path for op in operations for path in op.get("evidence", [])}
                   | {attempt["report"] for attempt in attempts if attempt.get("report")})
    files = [Path(path) for path in proof]
    digests = [[str(p), digest(p.read_text(encoding="utf-8")) if p.is_file() else "missing"] for p in files]
    complete = (bool(proof) and all(p.is_file() for p in files)
                and all(op["status"] == "proposed" and op["fully_researched"] for op in operations))
    reason = "; ".join(sorted({op.get("reason", "") for op in operations} - {""}))
    failures = sorted({attempt.get("reason", "") for attempt in attempts
                       if attempt.get("status") not in {"confirmed", "single", "no_variants"}} - {""})
    if failures:
        reason += "; " + "; ".join(failures)
    flagged = (attempts or any(group["issues"] for group in groups)
               or any(op["status"] == "proposed" for op in operations)
               or (reason and not reason.startswith(MISSING_EVIDENCE)))
    outcome = operations[0].get("outcome", "") if len(slugs) == 1 else ""
    status = STATUSES.get(outcome, "researched" if complete else "needs_review" if flagged else "pending")
    return {"id": digest(sorted(slugs))[:16], "slugs": slugs, "outcome": outcome,
            "detail": operations[0].get("detail", "") if len(slugs) == 1 else "",
            "fingerprint": digest([*scope, sorted(slugs), before, proposals, digests, operations]),
            "can_validate": complete,
            "Status": status,
            "reason": reason, "source_rows": [i + 2 for i in indexes], "before": before,
            "proposed": proposals, "evidence": proof, "attempts": attempts,
            "action_counts": dict(Counter(row["Action"] for row in proposals))}


def apply_review(frame, info, output, lineage, operations, folder):
    """Aplica las decisiones vigentes; una huella distinta invalida la revisión anterior."""
    cases, group_case, owners = build_review(frame, info, output, lineage, operations, folder)
    _apply_decisions(cases, load_reviews(folder)["latest"])
    source = frame.to_dict("records")
    effective, origins, kept_owners = [], [], []
    for row, origin, owner in zip(output, lineage, owners, strict=True):
        if cases[group_case[owner]]["Status"] == "rejected":
            index = origin.get("source_index")
            if index is None:
                continue
            row = {**source[index], "Information source": row.get("Information source", "")}
            origin = {"source_index": index, "role": "original", "before": source[index], "after": row}
        effective.append(row)
        origins.append(origin)
        kept_owners.append(owner)
    # Rechazar restaura componentes completos y vuelve a comprobar todas las invariantes.
    validate_plan(source, effective, origins, info)
    products = {group["slug"]: _product_status(group, cases[group_case[group["slug"]]]) for group in info["groups"]}
    for row, origin, owner in zip(effective, origins, kept_owners, strict=True):
        row["Status"], row["Status Detail"] = products[owner]["Status"], products[owner]["detail"]
        origin["after"] = row
    for op in operations:
        op.update({key: products[op["slug"]][key] for key in ("Status", "case_id")})
    for case in cases.values():
        for row in case["proposed"]:
            row["Status"] = case["Status"]
    ledger = {"source_sha256": info["sha256"], "authority": "script", "products": products,
              "counts": _counts(products)}
    return effective, origins, operations, ledger, cases


def _apply_decisions(cases, latest):
    for case_id, case in cases.items():
        decision = latest.get(case_id)
        if not decision:
            continue
        if decision["fingerprint"] != case["fingerprint"]:
            case["previous_review_stale"] = True
            continue
        if decision["decision"] == "rejected" or (decision["decision"] == "validated" and case["can_validate"]):
            case["Status"] = decision["decision"]
        case["review"] = decision


def _product_status(group, case):
    product = {"Status": case["Status"], "case_id": case["id"], "fingerprint": case["fingerprint"],
               "reason": case["reason"], "title": group["title"], "kind": group["kind"], "brand": group["brand"],
               "outcome": case["outcome"], "detail": without_links(case_detail(case))}
    if case.get("review") and case["Status"] in REVIEWED:
        product.update(reviewed_at=case["review"]["at"], reviewer=case["review"]["reviewer"])
    return product
