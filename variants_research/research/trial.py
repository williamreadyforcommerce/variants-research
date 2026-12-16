"""Ensayo de un producto. Las páginas se interpretan localmente."""
import json
import re
import sqlite3
from contextlib import closing
from urllib.parse import urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup
from openpyxl import load_workbook

from ..catalog import MAX_OFFICIAL, MAX_OPTIONS, digest, output_row
from ..codex import CodexUnavailable
from ..paths import cache_dir, evidence_dir
from ..policy import literal, load_rules, normalize
from ..review import validate
from ..storage import atomic_json
from ..telemetry import Run, count
from .browser import Browser
from .discovery import discover, saved_site
from .indexed import candidates, indexed
from .local import NO_VARIANTS, NOT_FOUND, LocalReviewer, NeedsAI, Unresolved
from .sources import allowed, structured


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
        if "Barcodes" in keys:
            if keys.count("Barcodes") != 1:
                raise ValueError("Columna duplicada Barcodes")
            cell = row[keys.index("Barcodes")]
            if cell.value is not None and (cell.data_type != "s" or not literal(cell.value)):
                raise ValueError("Se requiere texto literal en Barcodes")
            result["Barcodes"] = cell.value or ""
        if any(str(k).startswith("Option ") and c.value is not None for k, c in zip(keys, row, strict=False)):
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
    def __init__(self, browser, db, refresh=False):
        self.refresh = refresh
        self.seen = set()
        db.execute("CREATE TABLE IF NOT EXISTS redirects(url PRIMARY KEY, target, http, stamp DEFAULT CURRENT_TIMESTAMP)")
        self.browser, self.db = browser, db
        self.log = []
        db.execute("CREATE TABLE IF NOT EXISTS html(url PRIMARY KEY, body, stamp DEFAULT CURRENT_TIMESTAMP)")
        db.execute("CREATE TABLE IF NOT EXISTS stops(url PRIMARY KEY, status, stamp DEFAULT CURRENT_TIMESTAMP)")

    def get(self, url, trail=()):
        if url in trail or len(trail) > 3:
            raise ValueError("Redirección circular o excesiva.")
        self.final_url = url
        if not url or len(self.log) >= 7 or not same_site(self.browser.site["catalog"], url.split("?")[0]):
            raise ValueError("Destino ausente, externo o límite de páginas alcanzado.")
        prior = self.db.execute("SELECT body FROM html WHERE url=? AND stamp>=datetime('now','-1 day')",
                                (url,)).fetchone()
        stop = self.db.execute("SELECT status FROM stops WHERE url=? AND stamp>=datetime('now', "
                               "CASE WHEN status='temporary' THEN '-1 minute' ELSE '-1 day' END)",
                               (url,)).fetchone()
        if self.refresh and url not in self.seen:
            prior = stop = None
        elif not stop:
            redirect = self.db.execute("SELECT target,http FROM redirects WHERE url=? AND stamp>=datetime('now','-1 day')",
                                       (url,)).fetchone()
            if redirect:
                count("redirect_cache_hits")
                self.log.append(dict(url=url, cached=True, status="redirect", http=redirect[1]))
                return self.get(redirect[0], (*trail, url))
        self.seen.add(url)
        if stop:
            count("stop_cache_hits")
            self.log.append({"url": url, "cached": True, "status": stop[0]})
            raise ValueError(f"Visita detenida en {url} ({stop[0]}).")
        if prior:
            count("page_cache_hits")
            body = prior[0]
        else:
            self.browser.urls.add(url)
            result = self.browser.read(url)
            self.log.append({"url": url, "cached": False, **{k: v for k, v in result.items() if k != "html"}})
            if result["status"] == "redirect":
                href = result["location"].split("#")[0]
                target = same_site(url, href) if href else None
                if not target or not re.fullmatch(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*/?", urlsplit(target).path):
                    raise ValueError("Redirección no autorizada.")
                doc = self.get(target, (*trail, url))
                with self.db:
                    self.db.execute("DELETE FROM stops WHERE url=?", (url,))
                    self.db.execute("INSERT OR REPLACE INTO redirects(url,target,http) VALUES(?,?,?)",
                                    (url, target, result["http"]))
                    self.db.execute("DELETE FROM html WHERE url=?", (url,))
                return doc
            if result["status"] != "ok":
                with self.db:
                    self.db.execute("INSERT OR REPLACE INTO stops(url,status) VALUES(?,?)",
                                    (url, result["status"]))
                raise ValueError(f"Visita detenida en {url} ({result['status']}).")
            body = result["html"]
            with self.db:
                self.db.execute("DELETE FROM stops WHERE url=?", (url,))
                self.db.execute("DELETE FROM redirects WHERE url=?", (url,))
                self.db.execute("INSERT OR REPLACE INTO html(url,body) VALUES(?,?)", (url, body))
        if prior:
            self.log.append({"url": url, "cached": True})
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
    main = doc.main or doc.h1
    return {"title": doc.h1.get_text(" ", strip=True), "references": refs,
            "text": " ".join(main.get_text(" ", strip=True).split())[:800],
            "controls": options, "tables": len(doc.select("main table"))}


def configurable(doc, info, brand, host):
    """Magento vincula los atributos por ID interno, nunca por posición."""
    if not any(c.startswith("super_attribute[") for c in info["controls"]):
        return []
    configs = []
    for script in doc.select("script"):
        raw = script.get_text()
        for start in re.finditer(r'\{\s*"attributes"\s*:', raw):
            obj, _ = json.JSONDecoder().raw_decode(raw, start.start())
            if "index" in obj and "sku" in obj:
                configs.append(obj)
    if len(configs) != 1:
        raise ValueError("Configuración de variantes ausente o ambigua.")
    cfg = configs[0]
    try:
        attrs, index, refs = cfg["attributes"], cfg["index"], cfg["sku"]
        if len(attrs) > MAX_OFFICIAL:
            names = ", ".join(attribute["label"] for attribute in attrs.values())
            raise ValueError(f"La familia oficial tiene {len(attrs)} opciones ({names}); son demasiadas para leerlas con seguridad.")
        if (not attrs or set(index) != set(refs) or not 2 <= len(index) <= 50
                or set(info["controls"]) != {f"super_attribute[{k}]" for k in attrs}
                or normalize(cfg["salesChannelCode"]) != normalize(brand).replace(" ", "")
                or normalize(cfg["salesChannelCode"]) not in host.split(".")
                or len(set(refs.values())) != len(refs) or not literal(info["title"])):
            raise ValueError("Configuración incompleta o identidad contradictoria.")
        rows = []
        for pk, selection in index.items():
            if set(selection) != set(attrs):
                raise ValueError("Faltan opciones de una referencia.")
            pairs = []
            for key, field in attrs.items():
                choices = [v for v in field["options"] if pk in v["products"]]
                if len(choices) != 1 or choices[0]["id"] != selection[key] or field["id"] != key:
                    raise ValueError("El selector contradice el índice de variantes.")
                pairs.append([field["label"], choices[0]["label"]])
            rows.append(dict(brand=brand, model=info["title"], title=info["title"],
                             family=cfg["productId"], ref=refs[pk], method="direct",
                             options=pairs, format="Magento"))
        return rows
    except (KeyError, AttributeError, TypeError) as exc:
        raise ValueError("Estructura de variantes no reconocida.") from exc


def analyze(doc, brand="", host=""):
    info = layout(doc)
    records = []
    for element in doc.select('script[type="application/ld+json"]'):
        raw = element.get_text()
        if len(raw) > 500000:
            raise ValueError("Datos estructurados demasiado grandes.")
        records.extend(structured(json.loads(raw)))
    if brand and not records:
        records = configurable(doc, info, brand, host)
    info["structured_rows"] = len(records)
    info["methods"] = sorted({row["method"] for row in records})
    return info, records


def _barcode_matches(doc, barcode):
    """Acepta GTIN literal de un producto estructurado, nunca números sueltos en la página."""
    if not barcode:
        return False
    nodes = [json.loads(script.get_text()) for script in doc.select('script[type="application/ld+json"]')]
    while nodes:
        node = nodes.pop()
        if isinstance(node, list):
            nodes.extend(node)
        elif isinstance(node, dict):
            kind = node.get("@type", [])
            if "Product" in ([kind] if isinstance(kind, str) else kind):
                if any(str(node.get(key, "")) == barcode for key in ("gtin", "gtin8", "gtin12", "gtin13", "gtin14")):
                    return True
            nodes.extend(node[key] for key in ("@graph", "hasVariant") if key in node)
    return False


def _locate(reader, catalog, site, item, report):
    """Busca identificadores literales; ninguna coincidencia por título acredita un producto."""
    host, part = urlsplit(site["catalog"]).hostname, item["Part Numbers"]
    identifiers = list(dict.fromkeys(value for value in (part, item.get("Barcodes")) if value))
    for identifier in identifiers:
        url = search_url(catalog, site["catalog"], identifier)
        if not url:
            raise ValueError("No hay formulario de búsqueda compatible.")
        results = reader.get(url)
        direct = results.select_one('meta[property="og:type"][content="product"]')
        links = [reader.final_url] if direct else list(listings(results, url))
        report.setdefault("searches", []).append({"identifier": identifier, "url": url, "results": len(links)})
        if len(links) > 2:
            continue  # Búsqueda acotada: no recorrer coincidencias ambiguas ni adivinar sufijos.
        for link in links:
            doc = results if direct else reader.get(link)
            detail, rows = analyze(doc, item["Brands"], host)
            barcode_match = _barcode_matches(doc, item.get("Barcodes", ""))
            if part in detail["references"] or any(row["ref"] == part for row in rows) or barcode_match:
                return link, doc, barcode_match
    raise Unresolved("No encontrado por part number o barcode en la web oficial; "
                     "pendiente de otra validación futura.", NOT_FOUND, url)


def research(reader, site, item, engine, report):
    brand, part = item["Brands"], item["Part Numbers"]
    catalog, sample, product_links = inspect(reader, site, brand)
    host = urlsplit(site["catalog"]).hostname
    info, _ = analyze(sample, brand, host)
    if not (info["references"] or info["structured_rows"]):
        raise ValueError("La muestra carece de una referencia reconocible.")
    report.update(sample=info, product_links=product_links)
    link, product, barcode_match = _locate(reader, catalog, site, item, report)
    targets, facts = [link], []
    for i, link in enumerate(targets):
        detail, rows = analyze(product if not i else reader.get(link), brand, host)
        report.setdefault("details", []).append({k: v for k, v in detail.items() if k != "text"})
        if not rows and (part in detail["references"] or barcode_match) and not detail["controls"]:
            report["page_text"] = detail["text"]
            raise Unresolved("La ficha oficial de la referencia no publica opciones.", NO_VARIANTS, link)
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
    if cached:
        count("decision_cache_hits")
    reply = json.loads(cached[0]) if cached else engine(context)
    with db:
        db.execute("INSERT OR REPLACE INTO opinions VALUES(?,?)", (key, json.dumps(reply)))
    status, reason, rows = validate(context, reply)
    report.update(status=status, reason=reason, evidence=context, decision=reply)
    if any(len(options) > MAX_OPTIONS for _, options in rows):
        return []  # La evidencia queda completa; las opciones se unen al preparar el catálogo.
    return [output_row(item["SKU"], model, ref, options) for ref, options in rows]


def _accept_local(report):
    """Sin IA solo se guarda lo que la web oficial respondió por sí misma."""
    if report["status"] not in {"confirmed", NO_VARIANTS}:
        raise NeedsAI(report.get("reason") or report.get("error", "Sin evidencia suficiente"),
                      report.get("outcome", ""), report.get("page", ""))
    report["reviewer"] = LocalReviewer.version


def _trial(path, brand, root, engine, *, refresh=False, gap=10, item=None, export=None):
    item = read_one(path) if item is None else item
    if brand and normalize(brand) != normalize(item["Brands"]):
        raise ValueError("La marca solicitada difiere del Excel.")
    root.mkdir(parents=True, exist_ok=True)
    out = evidence_dir(root, digest(item)[:16])
    out.mkdir(parents=True, exist_ok=True)
    report = {"product": item, "status": "review", "candidates": [], "csv": str(out / "prueba.csv")}
    rows = []
    local = isinstance(engine, LocalReviewer)
    cache_dir(root).mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache_dir(root) / "pages.sqlite3")) as db:
        db.execute("CREATE TABLE IF NOT EXISTS trials(sku, report, stamp DEFAULT CURRENT_TIMESTAMP)")
        try:
            site = (saved_site(item["Brands"], root, flat=True) if local
                    else discover(item["Brands"], engine, root, flat=True))
            with Browser([], site=site, pause=gap, retries=0, parser=lambda p: dict(status="ok", html=p.content())) as browser:
                reader = Reader(browser, db, refresh)
                report["visits"] = reader.log
                try:
                    rows = research(reader, site, item, engine, report)
                except ValueError as exc:
                    report.update(reason=str(exc), outcome=getattr(exc, "outcome", ""), page=getattr(exc, "page", ""))
                    if report["outcome"] == NO_VARIANTS:
                        report["status"] = NO_VARIANTS  # La ficha ya respondió: la IA no aportaría nada.
                    elif report["outcome"] != NOT_FOUND and "sample" in report and not local:
                        data = indexed(engine, db, site["catalog"], item["Part Numbers"])
                        if data:
                            report["indexed_only"] = data
                            report["candidates"] = candidates(data, item["Part Numbers"])
                            prior = db.execute("SELECT status FROM stops WHERE url=? AND stamp>=datetime('now','-1 day')",
                                               (data["url"].split("#")[0],)).fetchone()
                            if prior:
                                report["document_status"] = prior[0]
        except CodexUnavailable:
            raise  # Sin respuesta de Codex no hay resultado que guardar para la referencia.
        except (RuntimeError, ValueError) as exc:
            report["error"] = str(exc)
        if local:
            _accept_local(report)
        report["rows"] = len(rows)
        if export:
            try:
                report["file_rows"] = export(report, out / "prueba.csv")
            except ValueError as exc:
                report.update(status="review", export_error=str(exc), csv=None)
        else:
            report["csv"] = None
        atomic_json(out / "informe.json", report)
        with db:
            db.execute("INSERT INTO trials(sku,report) VALUES(?,?)",
                       (item["SKU"], json.dumps(report, ensure_ascii=False, indent=2)))
    return report


def trial(path, brand, root, engine, **kwargs):
    """Investiga una referencia. `export(informe, destino)` escribe el CSV y devuelve sus filas."""
    with Run(root, "reference_trial", brand=brand) as run:
        report = _trial(path, brand, root, engine, **kwargs)
        run.data["result"] = report["status"]
    return report
