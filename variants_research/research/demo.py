"""Fabricante ficticio de la demostración: páginas locales y plan de fuentes."""
from .sources import Source, plan_for

CATALOG = "https://marca.invalid/catalogo"
BLOCKED = "https://marca.invalid/ficha/M-04"
SECONDARY = "https://distribuidor.invalid/catalogo"
DETAIL = "https://marca.invalid/productos/serie-10-negro"
SEARCH = "https://marca.invalid/buscar?modelo=M-10"
SIBLING = "https://marca.invalid/productos/serie-10-blanco"
OTHER = "https://marca.invalid/productos/serie-100"
DEMO_SITE = {"catalog": "https://marca.invalid/", "brand_selector": "h1",
             "product_selector": "a.producto", "product_prefix": "/productos/"}
FIXTURES = {CATALOG: "catalog.html", BLOCKED: "blocked.html", SECONDARY: "secondary.html",
            DEMO_SITE["catalog"]: "inicio.html", "https://marca.invalid/productos/grupo": "grupo.html",
            DETAIL: "negro.html", SEARCH: "search.html", SIBLING: "blanco.html", OTHER: "otro.html"}


def demo_sources(product):
    if product.model == "M-04":
        return [Source(BLOCKED)]
    if product.model == "M-10":
        return plan_for(product, {"detail": DETAIL, "search": "https://marca.invalid/buscar?modelo={model}",
                                  "selector": "a.producto", "prefix": "/productos/"})
    plan = [Source(CATALOG)]
    if product.model == "M-09":
        plan.append(Source(SECONDARY, "secondary"))
    return plan
