"""Agrupación por Slug y diagnóstico de singles, parents y sus referencias."""
from collections import Counter, defaultdict

from ..policy import literal, normalize
from .tables import IDS, OPTIONS, SETTLED_ACTIONS, pairs

MAX_REFERENCES = 20


def inventory(frame):
    records = frame.to_dict("records")
    members = {}
    for i, row in enumerate(records):
        members.setdefault(row["Slug"] or f"@row:{i + 2}", []).append(i)
    groups = [_describe(slug, indexes, [records[i] for i in indexes]) for slug, indexes in members.items()]
    _flag_shared_identifiers(groups, records)
    counts = Counter(g["kind"] for g in groups)
    eligible = sum(g["eligible"] for g in groups)
    return {"rows": len(frame), "products": len(groups), "singles": counts["single"],
            "parents": counts["parent"],
            "children": sum(len(g["indexes"]) - 1 for g in groups if g["kind"] == "parent"),
            "eligible": eligible, "blocked": len(groups) - eligible,
            "brands": dict(Counter(g["brand"] or "sin resolver" for g in groups)),
            "optimization": "Export declarado sin optimizar ni investigar; el seguimiento pertenece exclusivamente al Status del programa",
            "groups": groups}


def _describe(slug, indexes, rows):
    first = rows[0]
    brands = {normalize(r["Brands"]): r["Brands"] for r in rows if r["Brands"]}
    brand = next(iter(brands.values())) if len(brands) == 1 else ""
    kind = "single" if len(rows) == 1 else "parent"
    children = rows if kind == "single" else rows[1:]
    references = [r["Part Numbers"] for r in children]
    return {"slug": slug, "brand": brand, "kind": kind, "indexes": indexes, "title": first["Title"],
            "source_rows": [i + 2 for i in indexes], "references": references,
            "issues": _product_issues(first, brand, kind, references),
            "structural_notes": _structural_notes(children) if kind == "parent" else []}


def _product_issues(first, brand, kind, references):
    has_options = any(first[k] for k in OPTIONS)
    checks = (
        (not literal(first["Slug"]), "Slug ausente o inválido; no se infiere por proximidad"),
        (not brand or not first["Brands"], "Marca del producto ausente o contradictoria"),
        (not first["Title"].strip(), "Producto sin título"),
        (kind == "single" and has_options, "Fila aislada con opciones; verificar si es una variante huérfana"),
        (kind == "parent" and (has_options or any(first[k] for k in IDS)),
         "Primera fila con identificadores u opciones; parent sin delimitar"),
        (any(not literal(ref) for ref in references), "Referencia ausente o inválida"),
        (len(set(references)) != len(references), "Referencia repetida en el producto"),
    )
    return [message for failed, message in checks if failed]


def _structural_notes(children):
    notes, combinations, names = set(), set(), None
    for row in children:
        try:
            options = pairs(row)
        except ValueError:
            notes.add("Opciones existentes incompletas o discontinuas")
        else:
            fields = tuple(normalize(k) for k, _ in options)
            combination = tuple((normalize(k), normalize(v)) for k, v in options)
            if not options or (names is not None and names != fields) or combination in combinations:
                notes.add("Opciones existentes incompletas, repetidas o incompatibles")
            names = fields if names is None else names
            combinations.add(combination)
            if row["Brands"]:
                notes.add("Marca en una hija; se conservará y quedará registrada")
    return sorted(notes)


def _flag_shared_identifiers(groups, records):
    """Un identificador repetido bloquea a todos los productos que lo comparten."""
    references, skus = defaultdict(set), Counter()
    for group in groups:
        for index in child_indexes(group):
            row = records[index]
            if row["Part Numbers"] and group["brand"]:
                references[(normalize(group["brand"]), row["Part Numbers"])].add(group["slug"])
            if row["SKU"]:
                skus[row["SKU"]] += 1
    for group in groups:
        if any(len(references[(normalize(group["brand"]), ref)]) > 1 for ref in group["references"]):
            group["issues"].append("Referencia repetida en distintos productos de la misma marca")
        if any(skus[records[i]["SKU"]] > 1 for i in group["indexes"]):
            group["issues"].append("SKU repetido en distintos productos")
        group["eligible"] = not group["issues"]


def child_indexes(group):
    """Filas con referencias propias: la del single o las hijas de un parent."""
    return group["indexes"] if group["kind"] == "single" else group["indexes"][1:]


def select_slug(info, *, slug=None, product_number=None):
    """Resuelve la selección por posición (1 es el primero) o por Slug exacto."""
    if product_number is None:
        return slug
    if slug is not None or not 1 <= product_number <= len(info["groups"]):
        raise ValueError("Seleccione un número de producto del inventario")
    return info["groups"][product_number - 1]["slug"]


def pilot_candidates(frame, info):
    """Productos aptos para la muestra fija, sin acciones PIM pendientes."""
    return [g for g in info["groups"] if g["eligible"] and len(g["references"]) <= MAX_REFERENCES
            and all(frame.iloc[i]["Action"] in SETTLED_ACTIONS for i in g["indexes"])]
