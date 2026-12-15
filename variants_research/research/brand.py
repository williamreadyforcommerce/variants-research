"""Verificación del catálogo oficial antes de procesar los productos del lote."""
import json
import sqlite3
from contextlib import closing
from functools import partial
from urllib.parse import urlsplit

from ..paths import cache_dir
from ..policy import literal, normalize
from .browser import Browser
from .discovery import discover
from .sources import Source, allowed, listing_url, public_url

REQUIRED = ("catalog", "brand_selector", "product_selector", "product_prefix")


class Unverified(ValueError):
    """El catálogo o una ficha de muestra no acredita la marca; el mensaje es el motivo."""


def inspect_brand(brand, engine, root):
    """Descubre y comprueba una marca por nombre, dejando constancia del resultado."""
    site = discover(brand, engine, root)
    with Browser([site["catalog"]], site=site) as browser:
        report, _ = inspect_site(browser, brand, [])
    report.pop("index", None)
    with closing(sqlite3.connect(cache_dir(root) / "discovery.sqlite3")) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS inspections(
            brand TEXT, report TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        db.execute("INSERT INTO inspections(brand,report) VALUES (?,?)", (brand, json.dumps(report)))
    return report


def inspect_site(browser, brand, plans):
    """Informe de la marca y sus fichas de muestra; sin aprobar no se devuelven páginas."""
    report = {"brand": brand, "status": "review", "samples": []}
    try:
        return report, _inspect(browser, brand, plans, report)
    except Unverified as reason:
        report["reason"] = str(reason)
        return report, {}


def _inspect(browser, brand, plans, report):
    site = browser.site
    if not isinstance(site, dict) or not all(isinstance(site.get(k), str) and site[k].strip() for k in REQUIRED):
        raise Unverified("Falta configurar el catálogo oficial o los selectores de marca y producto.")
    url = report["catalog"] = site["catalog"]
    if not allowed(url, {url}) or any(
        not allowed(s.url, {s.url}) or urlsplit(s.url).netloc != urlsplit(url).netloc
        for plan in plans for s in plan if s.kind == "official"
    ):
        raise Unverified("El catálogo y las fuentes oficiales deben compartir un origen HTTPS autorizado.")
    if site.get("automatic") and not public_url(url):
        raise Unverified("El dominio no resuelve a direcciones públicas.")
    browser.urls.add(url)
    browser.catalog_parser = partial(_parse_catalog, site=site, brand=brand)
    try:
        catalog = browser.read(url)
    finally:
        browser.catalog_parser = None
    report.update(catalog_status=catalog["status"], http=catalog.get("http"))
    if catalog["status"] != "ok":
        raise Unverified("No se pudo validar la marca en el catálogo (" + catalog["status"] + ").")
    report["links_found"] = catalog["count"]
    if site.get("automatic"):
        report["index"] = catalog["index"]
    if not catalog["links"]:
        raise Unverified("El catálogo no ofrece enlaces de producto permitidos.")
    pages = {}
    for link in catalog["links"]:
        browser.urls.add(link)
        page = browser.read(link)
        sample = {"url": link, "status": page["status"], "layouts": []}
        report["samples"].append(sample)
        _inspect_sample(page, sample, brand, automatic=site.get("automatic"))
        pages[link] = page
    layouts = [layout for sample in report["samples"] for layout in sample["layouts"]]
    report.update(status="approved", methods=sorted({layout["method"] for layout in layouts}),
                  options=sorted({name for layout in layouts for name in layout["options"]}))
    return pages


def _parse_catalog(page, *, site, brand):
    """Se ejecuta con la página abierta: identidad de marca y enlaces de producto."""
    url = site["catalog"]
    if not _identifies(page, site, brand):
        return {"status": "brand_mismatch"}
    source = Source(url, stage="search", selector=site["product_selector"], prefix=site["product_prefix"])
    anchors = page.locator(source.selector).evaluate_all(
        """nodes => nodes.map(n => [n.getAttribute('href'),
            [n.textContent, n.title, n.getAttribute('aria-label')].filter(Boolean).join(' ').trim().slice(0,240)])"""
    )
    links = {}
    for href, label in anchors:
        link = listing_url(source, href) if href else None
        if link and link != url:
            links[link] = links.get(link) or label
    if site.get("automatic"):
        example = site["example"]
        if example not in links:
            return {"status": "example_not_linked"}
        products = page.locator('meta[itemprop="url"]').evaluate_all("nodes => nodes.map(n => n.content)")
        if example in products:
            links = {k: links[k] for k in products if k in links}
        links = {example: links[example], **links}
    return {"status": "ok", "links": list(links)[:3], "count": len(links),
            "index": dict(list(links.items())[:500])}


def _identifies(page, site, brand):
    name = normalize(brand)
    labels = page.locator(site["brand_selector"]).all_inner_texts()
    if not site.get("automatic"):
        return bool(labels) and all(normalize(label) == name for label in labels)
    labels.extend(page.locator('meta[property="og:site_name"],meta[name="application-name"]').evaluate_all(
        "nodes => nodes.map(n => n.content)"))
    labels.extend(page.locator("header img[alt]").evaluate_all("nodes => nodes.map(n => n.alt)"))
    if any(normalize(label) == name for label in labels):
        return True
    logos = page.locator("img[alt]").evaluate_all("nodes => nodes.map(n => n.alt)")
    return (name in urlsplit(site["catalog"]).hostname.split(".") and name in normalize(page.title()).split()
            and any(normalize(logo) == name + " logo" for logo in logos))


def _inspect_sample(page, sample, brand, *, automatic):
    """Una ficha acredita la marca si contiene un modelo y una referencia reconocibles."""
    if page["status"] != "ok":
        raise Unverified("Ficha de muestra inaccesible o no compatible (" + page["status"] + ").")
    for row in page["rows"]:
        if automatic and row.get("title") and row.get("ref") and not row.get("model"):
            sample["observed"] = {"format": "JSON-LD", "fields": ["name", "sku_or_mpn"]}
            continue
        if "brand" in row and normalize(row["brand"]) != normalize(brand):
            raise Unverified("Una ficha de muestra no acredita la marca del catálogo.")
        if not literal(row["model"]) or not literal(row["ref"]):
            continue
        names = [name for name, value in row["options"] if literal(name) and literal(value)]
        if row["method"] == "direct" and not names:
            continue
        layout = {"method": row["method"], "format": row.get("format", "JSON-LD"), "options": names}
        if layout not in sample["layouts"]:
            sample["layouts"].append(layout)
    if not sample["layouts"]:
        raise Unverified("Sitio y catálogo identificados. La ficha contiene título y referencia, sin modelo explícito."
                         if sample.get("observed") else
                         "Ficha sin modelo, referencia o estructura de producto reconocible.")
