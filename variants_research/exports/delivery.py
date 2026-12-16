"""Dos entregas por casos indivisibles: resultados completos y revisión pendiente."""
import hashlib

from .information import links
from .outcomes import GROUPED
from .status import _link_products
from .tables import write_verified_csv


def prepare_deliveries(table, lineage, info, ledger, cases, folder, *, blocked=()):
    """Prepara y verifica ambos CSV antes de publicar ninguno."""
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
        grouping_pending = case["outcome"] == GROUPED and case["Status"] != "validated"
        complete = (case["can_validate"] and case["Status"] in {"validated", "researched", "no_variants"}
                    and (case["outcome"] != GROUPED or case["Status"] == "validated")
                    and not case.get("previous_review_stale")
                    and not names_pending and has_urls)
        partitions["complete" if complete else "review"].extend(positions)
        details = [text for needed, text in (
            (not has_urls, "Falta un enlace de evidencia para alguna fila del caso."),
            (names_pending, "Pendiente revisar los nombres de opción."),
            (grouping_pending, "La agrupación propuesta por IA requiere tu aprobación."),
            (case.get("previous_review_stale"), "La propuesta cambió desde su aprobación anterior.")) if needed]
        notes.update(dict.fromkeys(positions, " ".join(details)))
    prepared, summary = [], {"unresearched_rows_excluded": len(omitted)}
    for kind, name in (("complete", "resultados_completos.csv"), ("review", "requieren_revision.csv")):
        selected = table.iloc[sorted(partitions[kind])].copy()
        if kind == "complete":
            selected = selected.drop(columns=["Status", "Status Detail"], errors="ignore")
        else:
            for index in selected.index:
                detail = " ".join(filter(None, [selected.at[index, "Status Detail"], notes[index]]))
                selected.at[index, "Status Detail"] = detail or "Revisar evidencia, agrupación o nombres de opción."
        target = folder / name
        temporary = target.with_suffix(".csv.tmp")
        write_verified_csv(selected, temporary)
        prepared.append((temporary, target))
        summary[kind] = {"path": str(target), "rows": len(selected),
                         "sha256": hashlib.sha256(temporary.read_bytes()).hexdigest()}
    return prepared, summary
