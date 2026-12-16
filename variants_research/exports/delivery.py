"""Dos entregas por casos indivisibles: resultados completos y revisión pendiente."""
from .information import links
from .outcomes import needs_decision
from .sheets import stage
from .status import _link_products


def prepare_deliveries(table, lineage, info, ledger, cases, folder, *, blocked=()):
    """Prepara y verifica ambas hojas antes de publicar ninguno."""
    rows = table.to_dict("records")
    owners, _ = _link_products(info, rows, lineage)
    indexes = {case_id: [] for case_id in cases}
    for index, owner in enumerate(owners):
        indexes[ledger["products"][owner]["case_id"]].append(index)
    partitions = {"complete": [], "review": []}
    omitted, notes = [], {}
    for case_id, positions in indexes.items():
        case = cases[case_id]
        if case["Status"] == "pending":
            omitted.extend(positions)
            continue
        has_urls = all(links(rows[index].get("Information source", "")) for index in positions)
        names_pending = bool(set(case["slugs"]) & set(blocked))
        grouping_pending = needs_decision(case["outcome"], case["Status"], [rows[index]["Action"] for index in positions])
        complete = (case["can_validate"] and case["Status"] in {"validated", "researched", "no_variants"}
                    and not grouping_pending and not case.get("previous_review_stale")
                    and not names_pending and has_urls)
        partitions["complete" if complete else "review"].extend(positions)
        details = [text for needed, text in (
            (not has_urls, "Falta un enlace de evidencia para alguna fila del caso."),
            (names_pending, "Pendiente revisar los nombres de opción."),
            (grouping_pending, "La IA propone separar este grupo: escribe revisar en el portal para aprobarlo o rechazarlo."),
            (case.get("previous_review_stale"), "La propuesta cambió desde su aprobación anterior.")) if needed]
        notes.update(dict.fromkeys(positions, " ".join(details)))
    prepared, summary = [], {"unresearched_rows_excluded": len(omitted)}
    for kind, name in (("complete", "resultados_completos"), ("review", "requieren_revision")):
        positions = sorted(partitions[kind])
        selected = table.iloc[positions].copy()
        if kind == "complete":
            selected = selected.drop(columns=["Status", "Status Detail"], errors="ignore")
        else:
            for index in selected.index:
                detail = " ".join(filter(None, [selected.at[index, "Status Detail"], notes[index]]))
                selected.at[index, "Status Detail"] = detail or "Revisar evidencia, agrupación o nombres de opción."
        staged, summary[kind] = stage(selected, [lineage[index] for index in positions], info, folder, name)
        prepared += staged
    return prepared, summary
