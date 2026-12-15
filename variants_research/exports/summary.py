"""Resumen en lenguaje llano de una propuesta, reconstruido desde los archivos guardados."""
from pathlib import Path

from ..policy import normalize
from ..storage import read_json
from .options import VAGUE
from .workflow import AWAITING

# Motivo técnico -> (explicación, si Codex puede resolverlo).
REASONS = {
    "Sin combinaciones estructuradas verificables": (
        "Su ficha oficial no muestra opciones para elegir. Puede ser un producto único, "
        "pero la web no lo confirma.", False),
    "Falta un nombre o valor individual de opción": (
        "Su ficha sí tiene variantes, pero alguna opción trae un valor compuesto (como A/B) "
        "que las reglas actuales no aceptan.", False),
    "Resultados ausentes o ambiguos para la referencia": (
        "El buscador de la web oficial no dio un resultado claro para su referencia.", False),
    "Una sola referencia no prueba una configuración única": (
        "La web solo muestra esta referencia y no dice si existen otras variantes.", False),
    "Las fichas separadas por modelo requieren interpretación": (
        "Las variantes están en páginas separadas y hay que interpretar si son del mismo producto.", True),
    "Codex debe localizar primero el sitio oficial de la marca": (
        "Todavía no se ha localizado la web oficial de la marca.", True),
    "Falta evidencia confirmada": ("Todavía no se ha investigado.", False),
}


def summary_lines(plan):
    """Líneas listas para la terminal. Solo lee; no recalcula la propuesta."""
    folder = Path(plan["csv"]).parent
    products = read_json(folder / "status.json")["products"]
    cases = read_json(folder / "cases.json")
    awaiting = {item["slug"]: item["reason"] for item in read_json(folder / AWAITING, {}).values()}
    scope = plan.get("requested_slugs") or ([plan["requested_slug"]] if plan.get("requested_slug") else [])
    selected = scope or [slug for slug, product in products.items() if product["Status"] != "pending"]
    solved = [slug for slug in selected if cases[products[slug]["case_id"]]["can_validate"]]
    unsolved = [slug for slug in selected if slug not in solved]
    solved_cases = list({products[slug]["case_id"]: cases[products[slug]["case_id"]] for slug in solved}.values())
    unsolved_reasons = {slug: explain(awaiting.get(slug) or products[slug]["reason"]) for slug in unsolved}
    names = plan.get("option_names", {"pending": 0, "changed": []})
    return [
        *_header(plan, scope, solved, unsolved),
        *_solved(solved_cases),
        *_renamed(names["changed"]),
        *_unsolved(unsolved_reasons, products),
        *_changes(solved_cases),
        *_next_step(solved_cases, unsolved_reasons, names["pending"]),
        "", "  ARCHIVO PARA REVISAR", f"  {plan['xlsx']}",
    ]


def explain(reason):
    """Explicación llana y si Codex ayudaría; un motivo desconocido se muestra tal cual."""
    return next((text for technical, text in REASONS.items() if technical in reason),
                (reason or "Sin motivo registrado.", False))


def _header(plan, scope, solved, unsolved):
    lines = ["", "  RESUMEN", "  " + "─" * 60]
    metrics = plan.get("metrics")
    if metrics and "elapsed_seconds" in metrics:
        minutes, seconds = divmod(round(metrics["elapsed_seconds"]), 60)
        counts = metrics["counts"]
        requests = counts.get("ai_request_started", 0)
        lines.append(f"  Duró {minutes} min {seconds} s · {counts.get('page_visit_started', 0)} páginas visitadas · "
                     + (f"{requests} consultas a Codex" if requests else "no usó cuota de Codex"))
    total = len(solved) + len(unsolved)
    lines += [f"  Productos {'analizados' if scope else 'con avances'}: {total}",
              f"    ✔ {len(solved)} con variantes demostradas en la web oficial",
              f"    ○ {len(unsolved)} sin resolver"]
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


def _unsolved(reasons, products):
    if not reasons:
        return []
    lines = ["", "  SIN RESOLVER (no se cambia nada en ellos)"]
    grouped = {}
    for slug, (text, _) in reasons.items():
        grouped.setdefault(text, []).append(slug)
    for text, slugs in grouped.items():
        lines.append(f"  {text}")
        lines += [f"    - {_short(products[slug]['title'])}" for slug in slugs]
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


def _next_step(cases, reasons, names):
    lines = ["", "  QUÉ HACER AHORA"]
    if names:
        lines.append(f"    Pulsa 2 para que Codex revise los nombres de opción de {names} "
                     + ("grupos" if names > 1 else "grupo") + " antes de aprobar (usa cuota).")
    if any(case["Status"] == "researched" for case in cases):
        lines.append("    Pulsa 3 en el portal para revisar y aprobar o rechazar cada grupo.")
    helped = sum(helps for _, helps in reasons.values())
    if helped:
        lines.append(f"    Pulsa 2 para que Codex intente resolver {helped} (usa cuota).")
    if len(reasons) > helped:
        lines.append(f"    {len(reasons) - helped} sin resolver necesitan revisión tuya o una mejora del programa; "
                     "Codex no los resolvería.")
    return lines if len(lines) > 2 else [*lines, "    No queda nada pendiente en este alcance."]


def _short(title, size=74):
    return title if len(title) <= size else title[:size - 1] + "…"
