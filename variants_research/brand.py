"""Verificación del catálogo oficial antes de procesar los productos del lote."""
from urllib.parse import urlsplit

from .discovery import public_url
from .policy import literal, normalize
from .sources import Source, allowed, listing_url


def inspect_site(browser, brand, plans):
    site = browser.site
    report = {"brand": brand, "status": "review", "samples": []}
    pages = {}

    def stop(reason):
        report["reason"] = reason
        return report, {}

    required = ("catalog", "brand_selector", "product_selector", "product_prefix")
    if not isinstance(site, dict) or not all(isinstance(site.get(k), str) and site[k].strip() for k in required):
        return stop("Falta configurar el catálogo oficial o los selectores de marca y producto.")
    url = site["catalog"]
    report["catalog"] = url
    if not allowed(url, {url}) or any(
        not allowed(s.url, {s.url}) or urlsplit(s.url).netloc != urlsplit(url).netloc
        for plan in plans for s in plan if s.kind == "official"
    ):
        return stop("El catálogo y las fuentes oficiales deben compartir un origen HTTPS autorizado.")
    source = Source(url, stage="search", selector=site["product_selector"], prefix=site["product_prefix"])

    def parse_catalog(page):
        labels = page.locator(site["brand_selector"]).all_inner_texts()
        if site.get("automatic"):
            labels.extend(page.locator('meta[property="og:site_name"],meta[name="application-name"]').evaluate_all(
                "nodes => nodes.map(n => n.content)"))
            labels.extend(page.locator("header img[alt]").evaluate_all("nodes => nodes.map(n => n.alt)"))
            identity = any(normalize(label) == normalize(brand) for label in labels)
            logos = page.locator("img[alt]").evaluate_all("nodes => nodes.map(n => n.alt)")
            identity |= (normalize(brand) in urlsplit(url).hostname.split(".")
                         and normalize(brand) in normalize(page.title()).split()
                         and any(normalize(logo) == normalize(brand) + " logo" for logo in logos))
        else:
            identity = labels and all(normalize(label) == normalize(brand) for label in labels)
        if not identity:
            return {"status": "brand_mismatch"}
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

    if site.get("automatic") and not public_url(url):
        return stop("El dominio no resuelve a direcciones públicas.")
    browser.urls.add(url)
    browser.catalog_parser = parse_catalog
    try:
        catalog = browser.read(url)
    finally:
        browser.catalog_parser = None
    report["catalog_status"] = catalog["status"]
    report["http"] = catalog.get("http")
    if catalog["status"] != "ok":
        return stop("No se pudo validar la marca en el catálogo (" + catalog["status"] + ").")
    report["links_found"] = catalog["count"]
    if site.get("automatic"):
        report["index"] = catalog["index"]
    if not catalog["links"]:
        return stop("El catálogo no ofrece enlaces de producto permitidos.")
    methods, fields = set(), set()
    for link in catalog["links"]:
        browser.urls.add(link)
        page = browser.read(link)
        sample = {"url": link, "status": page["status"], "layouts": []}
        report["samples"].append(sample)
        if page["status"] != "ok":
            return stop("Ficha de muestra inaccesible o no compatible (" + page["status"] + ").")
        pages[link] = page
        for row in page["rows"]:
            if site.get("automatic") and row.get("title") and row.get("ref") and not row.get("model"):
                sample["observed"] = {"format": "JSON-LD", "fields": ["name", "sku_or_mpn"]}
                continue
            if "brand" in row and normalize(row["brand"]) != normalize(brand):
                return stop("Una ficha de muestra no acredita la marca del catálogo.")
            if not literal(row["model"]) or not literal(row["ref"]):
                continue
            names = [name for name, value in row["options"] if literal(name) and literal(value)]
            if row["method"] == "direct" and not names:
                continue
            layout = {"method": row["method"], "format": row.get("format", "JSON-LD"),
                      "options": names}
            if layout not in sample["layouts"]:
                sample["layouts"].append(layout)
            fields.update(names)
            methods.add(row["method"])
        if not sample["layouts"]:
            if sample.get("observed"):
                return stop("Sitio y catálogo identificados. La ficha contiene título y referencia, sin modelo explícito.")
            return stop("Ficha sin modelo, referencia o estructura de producto reconocible.")
    report.update(status="approved", methods=sorted(methods), options=sorted(fields))
    return report, pages
