"""Ensayo de un producto. Las páginas se interpretan localmente."""
import json
import re
import sqlite3
from contextlib import closing
from urllib.parse import urljoin, urlsplit, urlencode

from bs4 import BeautifulSoup
from openpyxl import load_workbook

from browser import Browser
from catalog import digest, write_csv, output_row
from discovery import discover
from indexed import indexed, candidates
from review import validate
from policy import literal, normalize, load_rules
from sources import allowed, structured


def read_one(path):
    book = load_workbook(path, read_only=True)
    try:
        if len(book.worksheets) != 1:
            raise ValueError("Se requiere una hoja.")
        sheet = book.active
        sheet.reset_dimensions()
        rows = sheet.iter_rows()
        keys = [c.value for c in next(rows, ())]
        row = next(rows, ())
        if not row or any(any(c.value is not None for c in r) for r in rows):
            raise ValueError("El ensayo requiere exactamente un producto.")
        result = {}
        for name in ("Brands", "Part Numbers", "SKU", "Title"):
            if keys.count(name) != 1 or keys.index(name) >= len(row):
                raise ValueError("Columna ausente o duplicada " + name)
            cell = row[keys.index(name)]
            if cell.data_type != "s" or not literal(cell.value):
                raise ValueError("Se requiere texto literal en " + name)
            result[name] = cell.value
        if any(str(k).startswith("Option ") and c.value is not None for k, c in zip(keys, row)):
            raise ValueError("Ya existen opciones en el producto.")
        return result
    finally:
        book.close()


def same_site(base, href):
    url = urljoin(base, href)
    if (allowed(url, {url}) and urlsplit(url).netloc == urlsplit(base).netloc
            and not urlsplit(url).query):
        return url


def listings(doc, url):
    return {link: a.get_text(" ", strip=True) for a in doc.select(
        'a.product-item-link[href], .product-card a[href], a[itemprop=url][href]')
        if (link := same_site(url, a["href"])) and link != url}


def search_url(doc, url, part):
    for form in doc.select('form[role=search][action]'):
        field = form.select_one('input[type=search][name]')
        action = same_site(url, form["action"])
        if (action and form.get("method", "get").lower() == "get" and field
                and field["name"] in ("q", "s", "search", "query")):
            return action + "?" + urlencode({field["name"]: part})


class Reader:
    def __init__(self, browser, db):
        self.browser, self.db = browser, db
        self.log = []
        db.execute("CREATE TABLE IF NOT EXISTS html(url PRIMARY KEY, body, stamp DEFAULT CURRENT_TIMESTAMP)")
        db.execute("CREATE TABLE IF NOT EXISTS stops(url PRIMARY KEY, status, stamp DEFAULT CURRENT_TIMESTAMP)")

    def get(self, url):
        if not url or len(self.log) >= 7 or not same_site(self.browser.site["catalog"], url.split("?")[0]):
            raise ValueError("Destino ausente, externo o límite de páginas alcanzado.")
        prior = self.db.execute("SELECT body FROM html WHERE url=? AND stamp>=datetime('now','-1 day')",
                                (url,)).fetchone()
        stop = self.db.execute("SELECT status FROM stops WHERE url=? AND stamp>=datetime('now','-1 day')",
                               (url,)).fetchone()
        if stop:
            self.log.append({"url": url, "cached": True, "status": stop[0]})
            raise ValueError(f"Visita detenida en {url} ({stop[0]}).")
        if prior:
            body = prior[0]
        else:
            self.browser.urls.add(url)
            result = self.browser.read(url)
            if result["status"] != "ok":
                self.log.append({"url": url, "cached": False, "status": result["status"]})
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO stops(url,status) VALUES(?,?)",
                                    (url, result["status"]))
                raise ValueError(f"Visita detenida en {url} ({result['status']}).")
            body = result["html"]
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO html(url,body) VALUES(?,?)", (url, body))
        self.log.append({"url": url, "cached": bool(prior)})
        return BeautifulSoup(body, "html.parser")


def inspect(reader, site, brand):
    url = site["catalog"]
    doc = reader.get(url)
    name = normalize(brand)
    footer = " ".join(normalize(n.get_text(" ", strip=True)) for n in doc.select("footer,.logo-copyright"))
    if not (any(normalize(n.get("content", "")) == name for n in doc.select('meta[property="og:site_name"]'))
            or (name.replace(" ", "") in urlsplit(url).hostname.split(".")
                and re.search(r"\bcopyright\s+(?:\d{4}\s+)?" + re.escape(name) + r"\b", footer))):
        raise ValueError("Identidad del catálogo sin verificar.")
    products = listings(doc, url)
    if site["example"] not in products:
        raise ValueError("La ficha de muestra no está enlazada como producto.")
    sample = reader.get(site["example"])
    if not sample.h1 or normalize(sample.h1.get_text(" ", strip=True)) != normalize(products[site["example"]]):
        raise ValueError("El título de la muestra difiere del catálogo.")
    return doc, sample, len(products)


def layout(doc):
    if not doc.h1 or not doc.select_one('meta[property="og:type"][content="product"],[itemtype$="/Product"]'):
        raise ValueError("No se pudo reconocer la ficha de producto.")
    refs = [m.group(1) for el in doc.select('main [x-text=sku][x-data]')
            if (m := re.fullmatch(r"""\s*\{\s*sku:\s*['"]([\w.-]+)['"]\s*\}\s*""", el["x-data"]))]
    options = [node.get("data-option-label") or node.get("name", "") for node in doc.select(
        'main select[name^=super_attribute],main select[name^=options],main [data-option-label]')]
    return {"title": doc.h1.get_text(" ", strip=True), "references": refs,
            "controls": options, "tables": len(doc.select("main table"))}


def analyze(doc):
    info = layout(doc)
    records = []
    for element in doc.select('script[type="application/ld+json"]'):
        raw = element.get_text()
        if len(raw) > 500000:
            raise ValueError("Datos estructurados demasiado grandes.")
        records.extend(structured(json.loads(raw)))
    info["structured_rows"] = len(records)
    info["methods"] = sorted({row["method"] for row in records})
    return info, records


def research(reader, site, item, engine, report):
    brand, part = item["Brands"], item["Part Numbers"]
    catalog, sample, count = inspect(reader, site, brand)
    info, _ = analyze(sample)
    if not (info["references"] or info["structured_rows"]):
        raise ValueError("La muestra carece de una referencia reconocible.")
    report.update(sample=info, product_links=count)
    url = search_url(catalog, site["catalog"], part)
    if not url:
        raise ValueError("No hay formulario de búsqueda compatible.")
    links = listings(reader.get(url), url)
    if not 1 <= len(links) <= 2:
        raise ValueError("Resultados ausentes o ambiguos para la referencia.")
    facts = []
    targets = list(links)
    for i, link in enumerate(targets):
        detail, rows = analyze(reader.get(link))
        report.setdefault("details", []).append(detail)
        if not rows or len(rows) > 50:
            raise ValueError("Sin combinaciones estructuradas verificables.")
        for j, row in enumerate(rows):
            if (normalize(row["brand"]) != normalize(brand) or not literal(row["model"])
                    or (detail["references"] and row["ref"] not in detail["references"]
                        and row["method"] == "model")):
                raise ValueError("Identidad de producto incierta.")
            facts.append(dict(row, brand=brand, id=f"{i}-{j}", source=str(i), kind="variant"))
        if (len(targets) == 1 and len(rows) == 1 and rows[0]["method"] == "model"
                and rows[0]["ref"] == part and rows[0]["model"] != part):
            by_model = search_url(catalog, site["catalog"], rows[0]["model"])
            siblings = listings(reader.get(by_model), by_model)
            if link not in siblings or len(siblings) > 3:
                raise ValueError("Familia incompleta o demasiado amplia para el ensayo.")
            targets.extend(other for other in siblings if other != link)
    model = facts[0]["model"]
    if any(f["model"] != model for f in facts) or part not in {f["ref"] for f in facts}:
        raise ValueError("Modelo o referencia sin verificar.")
    if len(facts) < 2:
        raise ValueError("Una sola referencia no prueba una configuración única.")
    context = dict(brand=brand, part=part, model=model, facts=facts, available=[], actions=[],
                   model_checked=len(targets) > 1, sources=[{"status": "ok", "url": u} for u in targets],
                   official_site=info,
                   rules=load_rules())
    db = reader.db
    key = digest([context, engine.version])
    db.execute("CREATE TABLE IF NOT EXISTS opinions(id PRIMARY KEY, reply)")
    cached = db.execute("SELECT reply FROM opinions WHERE id=?", (key,)).fetchone()
    reply = json.loads(cached[0]) if cached else engine(context)
    with db:
        db.execute("INSERT OR REPLACE INTO opinions VALUES(?,?)", (key, json.dumps(reply)))
    status, reason, rows = validate(context, reply)
    report.update(status=status, reason=reason, evidence=context, decision=reply)
    return [output_row(item["SKU"], model, ref, options) for ref, options in rows]


def trial(path, brand, root, engine):
    item = read_one(path)
    if brand and normalize(brand) != normalize(item["Brands"]):
        raise ValueError("La marca solicitada difiere del Excel.")
    root.mkdir(parents=True, exist_ok=True)
    out = root / digest(item)[:16]
    out.mkdir(exist_ok=True)
    report = {"product": item, "status": "review", "candidates": [], "csv": str(out / "prueba.csv")}
    rows = []
    with closing(sqlite3.connect(root / "pages.sqlite3")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS trials(sku, report, stamp DEFAULT CURRENT_TIMESTAMP)")
        try:
            site = discover(item["Brands"], engine, root, flat=True)
            with Browser([], site=site, retries=0, parser=lambda p: dict(status="ok", html=p.content())) as browser:
                reader = Reader(browser, db)
                report["visits"] = reader.log
                try:
                    rows = research(reader, site, item, engine, report)
                except ValueError as exc:
                    report["reason"] = str(exc)
                    if "sample" in report:
                        data = indexed(engine, db, site["catalog"], item["Part Numbers"])
                        if data:
                            report["indexed_only"] = data
                            report["candidates"] = candidates(data, item["Part Numbers"])
                            prior = db.execute("SELECT status FROM stops WHERE url=? AND stamp>=datetime('now','-1 day')",
                                               (data["url"].split("#")[0],)).fetchone()
                            if prior:
                                report["document_status"] = prior[0]
        except (RuntimeError, ValueError) as exc:
            report["error"] = str(exc)
        report["rows"] = len(rows)
        write_csv(out / "prueba.csv", rows)
        data = json.dumps(report, ensure_ascii=False, indent=2)
        (out / "informe.json").write_text(data, encoding="utf-8")
        with db:
            db.execute("INSERT INTO trials(sku,report) VALUES(?,?)", (item["SKU"], data))
    return report
