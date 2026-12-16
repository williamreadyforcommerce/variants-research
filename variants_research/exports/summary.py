"""Resumen en lenguaje llano de una propuesta, reconstruido desde los archivos guardados."""
from pathlib import Path

from ..policy import normalize
from ..research.local import NO_VARIANTS, NOT_FOUND
from ..storage import read_json
from .options import VAGUE
from .outcomes import AWAITING, GROUPED, explain

# Resultado -> (línea del total, título de su lista).
GROUPS = {
    NO_VARIANTS: ("= {} con ficha oficial, sin variantes publicadas",
                  "CON FICHA OFICIAL, SIN VARIANTES PUBLICADAS (se conservan como están)"),
    GROUPED: ("⇄ {} con su agrupación revisada por la IA", "AGRUPACIÓN REVISADA POR LA IA (falta tu aprobación)"),
    NOT_FOUND: ("✖ {} no encontrados en la web oficial", "NO ENCONTRADOS EN LA WEB OFICIAL (quedan en No Change con la nota)"),
    "": ("○ {} por revisar", "POR REVISAR (no se cambia nada en ellos)"),
}


def summary_lines(plan):
    """Líneas listas para la terminal. Solo lee; no recalcula la propuesta."""
    folder = Path(plan["csv"]).parent
    products = read_json(folder / "status.json")["products"]
    cases = read_json(folder / "cases.json")
    awaiting = {item["slug"]: item["reason"] for item in read_json(folder / AWAITING, {}).values()}
    scope = plan.get("requested_slugs") or ([plan["requested_slug"]] if plan.get("requested_slug") else [])
    selected = scope or [slug for slug, product in products.items() if product["Status"] != "pending"]
    # Lo que la IA acaba de revisar se muestra aunque sea de otra muestra.
    selected = list(dict.fromkeys([*selected, *plan.get("grouping", {}).get("reviewed", [])]))
    groups = {outcome: [slug for slug in selected if products[slug].get("outcome") == outcome]
              for outcome in (NO_VARIANTS, GROUPED, NOT_FOUND)}
    classified = {slug for slugs in groups.values() for slug in slugs}
    solved = [slug for slug in selected if cases[products[slug]["case_id"]]["can_validate"] and slug not in classified]
    groups[""] = [slug for slug in selected if slug not in {*solved, *classified}]
    solved_cases = list({products[slug]["case_id"]: cases[products[slug]["case_id"]] for slug in solved}.values())
    helped = sum(explain(awaiting.get(slug) or products[slug]["reason"])[1] for slug in groups[""])
    doubtful = plan.get("grouping", {}).get("pending", 0)
    decidable = any(case["Status"] == "researched" for case in solved_cases) or any(
        products[slug]["Status"] == "researched" for slug in groups[GROUPED])
    waiting = sum(products[slug]["Status"] == NO_VARIANTS for slug in groups[NO_VARIANTS])
    names = plan.get("option_names", {"pending": 0, "changed": []})
    return [
        *_header(plan, scope, solved, groups),
        *_solved(solved_cases),
        *_renamed(names["changed"]),
        *_unsolved(groups, products),
        *_changes(solved_cases),
        *_next_step(decidable, groups, names["pending"], helped, waiting, doubtful),
        "", "  ARCHIVO PARA REVISAR", f"  {plan['xlsx']}",
        f"  Reúne los {len(plan.get('explored_slugs') or selected)} productos analizados hasta ahora. "
        "La columna Status Detail explica cada uno.",
        *_delivery_lines(plan),
        *_assistance_lines(plan),
        *_batch_lines(plan),
    ]


def _delivery_lines(plan):
    deliveries = plan.get("deliveries")
    if not deliveries:
        return []
    return ["", "  EXPORTS", "  Resultados completos: " + deliveries["complete"]["path"],
            "  Requieren revisión: " + deliveries["review"]["path"],
            "  Information source contiene los enlaces. Los productos sin investigar quedan fuera."]


def _assistance_lines(plan):
    state = plan.get("assistance")
    if not state:
        return []
    return ["", "  ASISTENCIA EN SEGUNDO PLANO",
            "  La investigación no espera a Codex. Las respuestas se incorporan en el siguiente paso seguro.",
            ("  Asistencia pausada; continuar con Codex permite reanudarla." if state.get("paused")
             else "  Estado de las revisiones: " + str(state.get("jobs", state.get("state", "pendiente"))))]


def _header(plan, scope, solved, groups):
    lines = ["", "  RESUMEN", "  " + "─" * 60]
    metrics = plan.get("metrics")
    if metrics and "elapsed_seconds" in metrics:
        minutes, seconds = divmod(round(metrics["elapsed_seconds"]), 60)
        counts = metrics["counts"]
        requests = counts.get("ai_request_started", 0)
        lines.append(f"  Duró {minutes} min {seconds} s · {counts.get('page_visit_started', 0)} páginas visitadas · "
                     + (f"{requests} consultas a Codex" if requests else "no usó cuota de Codex"))
    total = len(solved) + sum(map(len, groups.values()))
    lines += [f"  Productos {'analizados' if scope else 'con avances'}: {total}",
              f"    ✔ {len(solved)} con variantes demostradas en la web oficial",
              *("    " + GROUPS[outcome][0].format(len(slugs)) for outcome, slugs in groups.items() if slugs)]
    return lines


def _solved(cases):
    if not cases:
        return []
    lines = ["", "  CON VARIANTES DEMOSTRADAS"]
    for number, case in enumerate(cases, 1):
        facts = _facts(case)
        names = " + ".join(facts["options"])
        lines.append(f"  {number}. {_short(facts['title'])}")
        lines.append(f"     {facts['variants']} variantes por {names} · " + {0: "ninguna nueva", 1: "1 nueva"}.get(
                         facts["new"], f"{facts['new']} nuevas")
                     + (f" · reúne {len(case['slugs'])} productos en uno" if len(case["slugs"]) > 1 else ""))
        if case["Status"] in {"validated", "rejected"}:
            lines.append("     Tu decisión: " + ("aprobado" if case["Status"] == "validated" else "rechazado"))
        if facts["renamed"]:
            old, new = facts["renamed"][0]
            lines.append(f"     Se actualizan en su misma fila {len(facts['renamed'])} variantes que ya tenías "
                         f"({old} → {new})")
        if facts["old_title"]:
            lines.append(f"     Título nuevo; antes: {_short(facts['old_title'], 60)}")
        vague = [name for name in facts["options"] if normalize(name) in VAGUE]
        if vague:
            lines.append(f"     Ojo: «{vague[0]}» no explica bien qué diferencia a las variantes")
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


def _renamed(changes):
    if not changes:
        return []
    return ["", "  NOMBRES DE OPCIÓN ACLARADOS POR CODEX (los valores no cambian)",
            *(f"    - {change['from']} → {change['to']} · {_short(change['model'])}" for change in changes)]


def _options(row):
    return ", ".join(f"{row[f'Option {i} Name']}: {row[f'Option {i} Value']}"
                     for i in (1, 2, 3) if row[f"Option {i} Name"])


def _unsolved(groups, products):
    lines = []
    for outcome, slugs in groups.items():
        if not slugs:
            continue
        lines += ["", "  " + GROUPS[outcome][1]]
        reasons = {}
        for slug in slugs:
            # El enlace de cada producto está en el archivo; aquí solo se agrupa por motivo.
            text = products[slug].get("detail", "").split(" https://")[0] or explain(products[slug]["reason"])[0]
            reasons.setdefault(text, []).append(slug)
        for text, members in reasons.items():
            lines.append(f"  {text}")
            lines += [f"    - {_short(products[slug]['title'])}" for slug in members]
    return lines


def _changes(cases):
    if not cases:
        return []
    active = [row for case in cases for row in case["proposed"]
              if row["Action"] != "Delete" and row["Part Numbers"]]
    existing = {row["Part Numbers"] for case in cases for row in case["before"]}
    new = sum(row["Part Numbers"] not in existing for row in active)
    without_sku = sum(not row["SKU"] for row in active)
    return ["", "  QUÉ CAMBIARÍA EN TU CATÁLOGO (es una propuesta; no se ha aplicado nada)",
            f"    {sum(len(case['slugs']) for case in cases)} productos actuales quedarían en {len(cases)}",
            f"    {len(active)} variantes: {len(active) - new} ya las tienes y {new} son nuevas"
            + (f" ({without_sku} sin SKU asignado)" if without_sku else "")]


def _next_step(decidable, groups, names, helped, waiting, doubtful):
    lines = ["", "  QUÉ HACER AHORA"]
    if doubtful:
        lines.append(f"    Solicita que Codex revise si {doubtful} "
                     + ("productos están bien agrupados" if doubtful > 1 else "producto está bien agrupado")
                     + " o sus variantes deben pasar a single (usa cuota).")
    if names:
        lines.append(f"    Solicita que Codex revise los nombres de opción de {names} "
                     + ("grupos" if names > 1 else "grupo") + " antes de aprobar (usa cuota).")
    if decidable:
        lines.append("    Escribe qué grupo quieres revisar para aprobarlo o rechazarlo.")
    if waiting:
        lines.append(f"    Solicita revisar los productos sin variantes publicadas ({waiting}).")
    if groups[NOT_FOUND]:
        lines.append(f"    Comprueba la referencia de los no encontrados ({len(groups[NOT_FOUND])}): Codex no los resolvería.")
    if helped:
        lines.append(f"    Solicita que Codex intente resolver {helped} (usa cuota).")
    rest = len(groups[""]) - helped - doubtful
    if rest > 0:
        lines.append(f"    {rest} por revisar necesitan una decisión tuya o una mejora del programa.")
    return lines if len(lines) > 2 else [*lines, "    No queda nada pendiente en este alcance."]


def _short(title, size=74):
    return title if len(title) <= size else title[:size - 1] + "…"


def _batch_lines(plan):
    batch = plan.get("batch")
    if not batch:
        return []
    reasons = {"completed": "Tamaño del lote alcanzado", "no_unattempted_products": "Sin pendientes elegibles no intentados",
               "access_restriction": "Pausa por restricción de acceso", "repeated_access_errors": "Pausa por errores repetidos",
               "interrupted": "Lote interrumpido; avance guardado"}
    return ["", "  LOTE", f"  Productos procesados: {batch['processed']}",
            "  " + reasons.get(batch["stop_reason"], batch["stop_reason"]),
            f"  Sin investigar: {batch['remaining']}. Los casos de revisión se conservan separados."]
