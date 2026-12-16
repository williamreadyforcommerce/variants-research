"""Resumen en lenguaje llano de una propuesta, reconstruido desde los archivos guardados."""
from pathlib import Path

from ..frame import short
from ..policy import normalize
from ..research.local import NO_VARIANTS, NOT_FOUND
from ..storage import read_json
from .options import VAGUE
from .outcomes import AWAITING, GROUPED, access_failed, explain, needs_decision

GROUPS = {NO_VARIANTS: "SIN VARIANTES PUBLICADAS", GROUPED: "GRUPOS REVISADOS POR LA IA",
          NOT_FOUND: "NO ENCONTRADOS", "": "POR REVISAR"}
STOPS = {"access_restriction": "! La web limitó el acceso. El avance está guardado; continúa mañana.",
         "repeated_access_errors": "! La web falló varias veces seguidas. El avance está guardado; inténtalo más tarde."}


def _collect(plan):
    """Productos del alcance repartidos por resultado. Solo lee; no recalcula la propuesta."""
    folder = Path(plan["status_file"]).parent
    products = read_json(folder / "status.json")["products"]
    cases = read_json(folder / "cases.json")
    scope = plan.get("requested_slugs") or ([plan["requested_slug"]] if plan.get("requested_slug") else [])
    selected = [slug for slug in scope or products if products[slug]["Status"] != "pending"]
    # Lo que la IA acaba de revisar se muestra aunque sea de otra muestra.
    selected = list(dict.fromkeys([*selected, *plan.get("grouping", {}).get("reviewed", [])]))
    groups = {outcome: [slug for slug in selected if products[slug].get("outcome") == outcome]
              for outcome in (NO_VARIANTS, GROUPED, NOT_FOUND)}
    classified = {slug for slugs in groups.values() for slug in slugs}
    solved = [slug for slug in selected if cases[products[slug]["case_id"]]["can_validate"] and slug not in classified]
    groups[""] = [slug for slug in selected if slug not in {*solved, *classified}]
    return folder, products, cases, groups, solved


def summary_lines(plan):
    """Lo esencial: qué se resolvió, qué sigue y dónde está."""
    folder, products, cases, groups, solved = _collect(plan)
    awaiting = {item["slug"]: item for item in read_json(folder / AWAITING, {}).values()}
    silent = [slug for slug in groups[""] if access_failed(awaiting.get(slug, products[slug]))]
    splits = sum(needs_decision(GROUPED, products[slug]["Status"], cases[products[slug]["case_id"]]["action_counts"])
                 for slug in groups[GROUPED])
    unresolved = len(groups[""]) - len(silent)
    counts = (("✓  Con variantes", len(solved)), ("✓  Grupos revisados por la IA", len(groups[GROUPED])),
              ("=  Sin variantes publicadas", len(groups[NO_VARIANTS])), ("–  No encontrados", len(groups[NOT_FOUND])),
              ("↻  La web no respondió", len(silent)), ("!  Por revisar", unresolved))
    pending = sum(product["Status"] == "pending" for product in products.values())
    stop = STOPS.get(plan.get("batch", {}).get("stop_reason"))
    return [_duration(plan, len(solved) + sum(map(len, groups.values()))), "",
            *(f"{label:<34}{count:>6}" for label, count in counts if count),
            *(["", stop] if stop else []),
            "", "QUÉ SIGUE", *_next_step(plan, pending, splits, unresolved, len(silent)),
            *_files(plan), "", "· Escribe abrir para ver los archivos, o detalle para ver cada producto."]


def _duration(plan, total):
    text = f"{total} producto" + ("s" if total != 1 else "")
    metrics = plan.get("metrics", {})
    if "elapsed_seconds" not in metrics:
        return text + " con avances"
    minutes, seconds = divmod(round(metrics["elapsed_seconds"]), 60)
    return f"{text} en " + (f"{minutes} min {seconds} s" if minutes else f"{seconds} s")


def _next_step(plan, pending, splits, unresolved, silent):
    for_ai = plan.get("grouping", {}).get("pending", 0)
    names = sum(plan.get(kind, {}).get("pending", 0) for kind in ("option_names", "option_merges"))
    lines = []
    if pending:
        lines.append(f"Faltan {pending} productos: continúa con la opción 1 o 2.")
    if silent:
        lines.append("Los que no respondieron se reintentan solos al final.")
    if splits:
        lines.append(f"La IA propone separar {splits} " + ("grupos" if splits > 1 else "grupo") + ": escribe revisar.")
    if for_ai or names:
        lines.append(f"La opción 2 puede aclarar {for_ai + names} " + ("casos" if for_ai + names > 1 else "caso") + " con IA.")
    if unresolved - for_ai > 0:
        lines.append(f"Decide sobre {unresolved - for_ai} por revisar: el motivo está en requieren_revision.")
    if not pending:
        lines.append("Comprueba una muestra de resultados_completos antes de importarlo.")
    return lines


def _files(plan):
    deliveries = plan.get("deliveries")
    if not deliveries:
        return []
    return ["", "ARCHIVOS (CSV Y EXCEL)", *(f"{name:<34}{deliveries[kind]['rows']:>6} filas" for kind, name in (
        ("complete", "resultados_completos"), ("review", "requieren_revision")))]


def detail_lines(plan):
    """Cada producto con su resultado y, si quedó sin resolver, su motivo."""
    _, products, cases, groups, solved = _collect(plan)
    solved_cases = list({products[slug]["case_id"]: cases[products[slug]["case_id"]] for slug in solved}.values())
    lines = [*_solved(solved_cases), *_combined(plan.get("option_merges", {}).get("changed", [])),
             *_renamed(plan.get("option_names", {}).get("changed", [])),
             *_unsolved(groups, products), *_changes(solved_cases)]
    return lines[1:] or ["Todavía no hay productos revisados."]


def _solved(cases):
    if not cases:
        return []
    lines = ["", "CON VARIANTES"]
    for case in cases:
        facts = _facts(case)
        names = " + ".join(facts["options"])
        lines.append(f"✓ {short(facts['title'], 60)}")
        lines.append(f"  {facts['variants']} variantes por {names} · " + {0: "ninguna nueva", 1: "1 nueva"}.get(
                         facts["new"], f"{facts['new']} nuevas")
                     + (f" · reúne {len(case['slugs'])} productos en uno" if len(case["slugs"]) > 1 else ""))
        if case["Status"] in {"validated", "rejected"}:
            lines.append("  Tu decisión: " + ("aprobado" if case["Status"] == "validated" else "rechazado"))
        if facts["renamed"]:
            old, new = facts["renamed"][0]
            lines.append(f"  Se actualizan en su misma fila {len(facts['renamed'])} variantes que ya tenías "
                         f"({old} → {new})")
        if facts["old_title"]:
            lines.append(f"  Título nuevo; antes: {short(facts['old_title'], 60)}")
        vague = [name for name in facts["options"] if normalize(name) in VAGUE]
        if vague:
            lines.append(f"  Ojo: «{vague[0]}» no explica bien qué diferencia a las variantes")
    return lines


def _facts(case):
    """Cuenta las variantes vigentes y compara las que ya existían en el mismo producto."""
    active = [row for row in case["proposed"] if row["Action"] != "Delete" and row["Part Numbers"]]
    before = {row["Part Numbers"]: row for row in case["before"] if row["Part Numbers"]}
    parent = next((row for row in case["proposed"] if row["Action"] != "Delete" and not row["Part Numbers"]), None)
    renamed = []
    for row in active:
        old = before.get(row["Part Numbers"])
        if old and old["Slug"] == row["Slug"] and _options(old) and _options(old) != _options(row):
            renamed.append((_options(old), _options(row)))
    root = parent or active[0]
    old_title = next((row["Title"] for row in case["before"] if row["Slug"] == root["Slug"]), root["Title"])
    return {"title": root["Title"], "variants": len(active),
            "options": list(dict.fromkeys(row[f"Option {i} Name"] for row in active for i in (1, 2, 3)
                                          if row[f"Option {i} Name"])) or ["sin opciones"],
            "new": sum(row["Part Numbers"] not in before for row in active), "renamed": renamed,
            "old_title": old_title if old_title != root["Title"] else ""}


def _combined(changes):
    if not changes:
        return []
    return ["", "OPCIONES UNIDAS PARA QUEDAR EN TRES",
            *(f"  - {' + '.join(change['from'])} → {change['to']} · {short(change['model'], 30)}" for change in changes)]


def _renamed(changes):
    if not changes:
        return []
    return ["", "NOMBRES DE OPCIÓN ACLARADOS",
            *(f"  - {change['from']} → {change['to']} · {short(change['model'], 30)}" for change in changes)]


def _options(row):
    return ", ".join(f"{row[f'Option {i} Name']}: {row[f'Option {i} Value']}"
                     for i in (1, 2, 3) if row[f"Option {i} Name"])


def _unsolved(groups, products):
    lines = []
    for outcome, slugs in groups.items():
        if not slugs:
            continue
        lines += ["", GROUPS[outcome]]
        reasons = {}
        for slug in slugs:
            # El enlace de cada producto está en el archivo; aquí solo se agrupa por motivo.
            text = products[slug].get("detail", "").split(" https://")[0] or explain(products[slug]["reason"])[0]
            reasons.setdefault(text, []).append(slug)
        for text, members in reasons.items():
            lines.append(f"· {text}")
            lines += [f"  - {short(products[slug]['title'], 58)}" for slug in members]
    return lines


def _changes(cases):
    if not cases:
        return []
    active = [row for case in cases for row in case["proposed"]
              if row["Action"] != "Delete" and row["Part Numbers"]]
    existing = {row["Part Numbers"] for case in cases for row in case["before"]}
    new = sum(row["Part Numbers"] not in existing for row in active)
    without_sku = sum(not row["SKU"] for row in active)
    return ["", "QUÉ CAMBIARÍA EN TU CATÁLOGO",
            f"  {sum(len(case['slugs']) for case in cases)} productos actuales quedarían en {len(cases)}",
            f"  {len(active)} variantes: {len(active) - new} ya las tienes y {new} son nuevas"
            + (f" ({without_sku} sin SKU asignado)" if without_sku else "")]
