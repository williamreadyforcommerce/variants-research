"""Persistencia, decisiones por producto y reconstrucción determinista del CSV."""
import json
import logging
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from ..catalog import digest, output_row, write_csv
from ..paths import RULES
from ..policy import load_rules
from ..review import collect, validate
from .brand import inspect_site
from .discovery import product_plan
from .sources import Source

VERSION = "0.2.2"
SCHEMA = """
CREATE TABLE IF NOT EXISTS brand_validation (
  id INTEGER PRIMARY KEY, status TEXT NOT NULL, report TEXT NOT NULL,
  checked_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS policy (
  fingerprint TEXT PRIMARY KEY, version TEXT NOT NULL, snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cache (
  key TEXT PRIMARY KEY, kind TEXT NOT NULL, request TEXT NOT NULL,
  response TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS products (
  sku TEXT PRIMARY KEY, model TEXT NOT NULL, status TEXT NOT NULL,
  reason TEXT NOT NULL, trace TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS variants (
  sku TEXT REFERENCES products(sku), ref TEXT NOT NULL,
  method TEXT NOT NULL CHECK(method IN ('direct','model')),
  options TEXT NOT NULL CHECK(json_type(options)='array' AND json_array_length(options) BETWEEN 1 AND 3),
  evidence TEXT NOT NULL, PRIMARY KEY(sku, ref), UNIQUE(sku,options)
);
"""


logger = logging.getLogger(__name__)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


class Uncertain(Exception):
    """Solicitud iniciada sin respuesta persistida. No se repite automáticamente."""


def cached(db, kind, request, obtain, stats):
    key = digest([kind, request])
    row = db.execute("SELECT response FROM cache WHERE key=?", (key,)).fetchone()
    if row is not None:
        if row[0] is None:
            raise Uncertain(f"Consulta de {kind} interrumpida. Revisar antes de repetir. Clave {key}")
        stats["hits"] += 1
        return key, json.loads(row[0])
    with db:
        db.execute("INSERT INTO cache(key,kind,request) VALUES (?,?,?)", (key, kind, encode(request)))
    stats[kind] += 1
    response = obtain()
    with db:
        db.execute("UPDATE cache SET response=? WHERE key=?", (encode(response), key))
    return key, response


def plan_problem(sources, site):
    """Motivo por el que un plan de fuentes no puede ejecutarse, o cadena vacía."""
    if not sources and site.get("automatic"):
        return "El índice oficial no contiene enlaces identificables para el modelo"
    if not sources or sources[0].kind != "official" or sources[0].stage != "detail":
        return "Sin ficha oficial configurada"
    if len({s.url for s in sources}) != len(sources) or len(sources) > 6:
        return "Plan de fuentes repetido o excesivo"
    if any(s.kind not in ("official", "secondary") or s.stage not in ("detail", "search")
           or (s.stage == "search" and s.kind != "official") for s in sources):
        return "Tipo de fuente desconocido"
    return ""


class Incomplete(Exception):
    """Faltó una ficha obligatoria para contrastar el grupo completo."""


class Consultation:
    """Fuentes disponibles, visitadas y hechos reunidos para un producto."""

    def __init__(self, db, product, sources, browser, stats, trace):
        self.db, self.product, self.browser = db, product, browser
        self.stats, self.trace = stats, trace
        self.available = {f"s{i}": source for i, source in enumerate(sources)}
        self.facts, self.consulted, self.seen = [], [], set()
        self.model_checked = False

    def visit(self, source_id, source):
        self.seen.add(source.url)
        request = {"url": source.url}
        if source.stage == "search":
            self.browser.register_search(source)
            request.update(selector=source.selector, prefix=source.prefix)
        key, page = cached(self.db, "page", request, lambda: self.browser.read(source.url), self.stats)
        info = {"id": source_id, "kind": source.kind, "stage": source.stage, "status": page["status"]}
        self.consulted.append(info)
        self.trace.append({**info, "source_id": source_id, "page": key})
        self.facts.extend(collect(self.product, source_id, page))
        return page

    def open(self, chosen):
        """Visita la fuente elegida y todas las fichas que deben contrastarse con ella."""
        source = self.available.pop(chosen)
        page = self.visit(chosen, source)
        if page["status"] == "ok":
            if self.browser.site.get("automatic") and self.available:
                self._open_candidates()
            if source.stage == "search":
                self._open_results(chosen, source, page["links"])
        elif page["status"] in {"blocked", "challenge", "denied"}:
            host = urlsplit(source.url).hostname
            self.available = {k: v for k, v in self.available.items() if urlsplit(v.url).hostname != host}
        return page

    def _open_candidates(self):
        """Contrastar todas las fichas candidatas antes de cerrar el grupo."""
        self.model_checked = True
        for key in list(self.available):
            sibling = self.visit(key, self.available.pop(key))
            if sibling["status"] != "ok":
                raise Incomplete("Fichas del modelo incompletas (" + sibling["status"] + ")")

    def _open_results(self, chosen, source, links):
        """Revisar el conjunto antes de que una respuesta parcial pueda cerrar el grupo."""
        self.model_checked = True
        for number, link in enumerate(links):
            if link in self.seen:
                continue
            self.browser.permit_listing(source, link)
            result = self.visit(f"{chosen}.{number}", Source(link, stage="listing"))
            if result["status"] != "ok":
                raise Incomplete("Búsqueda de modelo incompleta (" + result["status"] + ")")

    def permitted(self):
        """Las fuentes secundarias solo se ofrecen cuando no quedan oficiales."""
        return [k for k, v in self.available.items() if v.kind == "official"] or list(self.available)


def evaluate(db, product, sources, browser, reviewer, stats, trace, rules, site):
    problem = plan_problem(sources, browser.site)
    if problem:
        return "review", problem, []
    work, chosen = Consultation(db, product, sources, browser, stats, trace), "s0"
    while work.available:
        try:
            page = work.open(chosen)
        except Incomplete as incomplete:
            return "review", str(incomplete), []
        permitted = work.permitted()
        if page["status"] != "ok" and not work.facts:
            if not permitted:
                return "review", "Fuente sin acceso o sin adaptar (" + page["status"] + ")", []
            chosen = permitted[0]
            continue
        context = {"brand": product.brand, "model": product.model, "part": product.part,
                   "sources": work.consulted, "facts": work.facts, "available": permitted,
                   "actions": {k: work.available[k].stage for k in permitted},
                   "model_checked": work.model_checked, "rules": rules, "official_site": site}
        ai_key, reply = cached(db, "decision", context, lambda context=context: reviewer(context), stats)
        trace.append({"decision": ai_key})
        status, reason, rows = validate(context, reply)
        if status == "consult":
            chosen = reply["source_id"]
            continue
        if status == "confirmed":
            rows = with_citations(rows, [f for f in work.facts if f["id"] in reply["evidence_ids"]])
        return status, reason, rows
    return "review", "Sin más fuentes autorizadas", []


def with_citations(rows, citations):
    method = citations[0]["method"]
    return [(ref, method, encode(options), encode([f["id"] for f in citations if f["ref"] == ref]))
            for ref, options in rows]


def store_product(db, product, trace, result):
    status, reason, rows = result
    with db:
        db.execute("INSERT INTO products(sku,model,status,reason,trace) VALUES (?,?,?,?,?)",
                   (product.sku, product.model, status, reason, encode(trace)))
        db.executemany("INSERT INTO variants VALUES (?,?,?,?,?)",
                       [(product.sku, *row) for row in rows])
        # Ante colisiones entre productos se conservan las pruebas pero se excluyen ambos.
        db.execute("""
            UPDATE products SET status='review', reason='Referencia común a varios productos'
            WHERE sku IN (SELECT sku FROM variants WHERE ref IN
                (SELECT ref FROM variants GROUP BY ref HAVING COUNT(DISTINCT sku)>1))
        """)


def approved_site(db, browser, brand, plans, state_path):
    """Recupera la validación de marca del lote o la obtiene una sola vez."""
    previous = db.execute("SELECT report FROM brand_validation ORDER BY id DESC LIMIT 1").fetchone()
    report = json.loads(previous[0]) if previous else {}
    if report.get("status") == "approved":
        return report
    report, pages = inspect_site(browser, brand, plans)
    with db:
        db.execute("INSERT INTO brand_validation(status,report) VALUES (?,?)", (report["status"], encode(report)))
        for url, page in pages.items():
            request = {"url": url}
            db.execute("INSERT OR IGNORE INTO cache(key,kind,request,response) VALUES (?,?,?,?)",
                       (digest(["page", request]), "page", encode(request), encode(page)))
    if report["status"] != "approved":
        raise ValueError(f"Marca en revisión. {report['reason']} Registro en {state_path}")
    return report


def export_results(db, target, expected):
    """Escribe solo los grupos confirmados, si el total de estados cuadra."""
    records = db.execute("""
        SELECT p.sku,p.model,v.ref,v.options FROM products p JOIN variants v USING(sku)
        WHERE p.status='confirmed' ORDER BY p.sku,v.ref
    """).fetchall()
    groups = {key: [] for key in ("confirmed", "single", "review")}
    for sku, status in db.execute("SELECT sku,status FROM products ORDER BY sku"):
        groups[status].append(sku)
    if sum(map(len, groups.values())) != expected:
        raise RuntimeError("El total de resultados no cuadra. Se omite la exportación.")
    write_csv(target, [output_row(sku, model, ref, json.loads(opts)) for sku, model, ref, opts in records])
    return groups, len(records)


def run(products, planner, browser, reviewer, root, revision, *, checkpoint=None, rules_path=RULES):
    rules = load_rules(rules_path)
    version = getattr(reviewer, "version", None)
    reviewer_key = version if isinstance(version, str) else "offline"
    plans = [planner(product) for product in products]
    if not products or len({p.brand for p in products}) != 1:
        raise ValueError("Se requiere una sola marca por investigación.")
    scope = digest([VERSION, revision, browser.site, reviewer_key, digest(rules), [asdict(p) for p in products],
                    [[asdict(s) for s in plan] for plan in plans]])
    folder = Path(root) / "batches" / scope
    folder.mkdir(parents=True, exist_ok=True)
    target, state_path = folder / "variantes_de_prueba.csv", folder / "estado.sqlite3"
    checkpoint = checkpoint or (lambda stage, sku: None)
    stats = {"page": 0, "decision": 0, "hits": 0, "resumed": 0}
    with closing(sqlite3.connect(state_path)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT OR IGNORE INTO policy VALUES (?,?,?)",
                       (digest(rules), rules["version"], encode(rules)))
        report = approved_site(db, browser, products[0].brand, plans, state_path)
        site = {key: report[key] for key in ("brand", "status", "methods", "options")}
        site["formats"] = sorted({layout["format"] for p in report["samples"] for layout in p["layouts"]})
        if browser.site.get("automatic"):
            plans = [product_plan(p, browser.site, report["index"]) for p in products]
            browser.urls.update(s.url for plan in plans for s in plan)
        logger.info("Catálogo verificado para %s. Métodos %s. Opciones %s",
                    site["brand"], site["methods"], site["options"])
        for product, plan in zip(products, plans, strict=True):
            if db.execute("SELECT 1 FROM products WHERE sku=?", (product.sku,)).fetchone():
                stats["resumed"] += 1
                continue
            trace = []
            try:
                result = evaluate(db, product, plan, browser, reviewer, stats, trace, rules, site)
            except Uncertain as exc:
                result = "review", str(exc), []
            checkpoint("evaluated", product.sku)
            store_product(db, product, trace, result)
            logger.info("%s %s", product.sku, result[0])
            checkpoint("committed", product.sku)
        groups, rows = export_results(db, target, len(products))
    return {"groups": groups, "rows": rows, "stats": stats, "csv": target, "site": report, "db": state_path}
