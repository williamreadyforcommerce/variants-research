"""Persistencia, decisiones por producto y reconstrucción determinista del CSV."""
import json
import logging
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from .brand import inspect_site
from .catalog import digest, output_row, write_csv
from .policy import FILE, load_rules
from .review import collect, validate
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


def evaluate(db, product, sources, browser, reviewer, stats, trace, rules, site):
    if not sources and browser.site.get("automatic"):
        return "review", "El índice oficial no contiene enlaces identificables para el modelo", []
    if not sources or sources[0].kind != "official" or sources[0].stage != "detail":
        return "review", "Sin ficha oficial configurada", []
    if len({s.url for s in sources}) != len(sources) or len(sources) > 6:
        return "review", "Plan de fuentes repetido o excesivo", []
    available = {f"s{i}": s for i, s in enumerate(sources)}
    if any(s.kind not in ("official", "secondary") or s.stage not in ("detail", "search")
           or (s.stage == "search" and s.kind != "official") for s in sources):
        return "review", "Tipo de fuente desconocido", []
    chosen = "s0"
    facts, consulted, seen = [], [], set()
    model_checked = False

    def visit(source_id, source):
        seen.add(source.url)
        if source.stage == "search":
            browser.register_search(source)
        request = {"url": source.url}
        if source.stage == "search":
            request.update(selector=source.selector, prefix=source.prefix)
        key, page = cached(db, "page", request, lambda: browser.read(source.url), stats)
        info = {"id": source_id, "kind": source.kind, "stage": source.stage, "status": page["status"]}
        consulted.append(info)
        trace.append({**info, "source_id": source_id, "page": key})
        facts.extend(collect(product, source_id, page))
        return page

    while available:
        source = available.pop(chosen)
        page = visit(chosen, source)
        if browser.site.get("automatic") and available and page["status"] == "ok":
            # Contrastar todas las fichas candidatas antes de cerrar el grupo.
            model_checked = True
            for key in list(available):
                sibling = visit(key, available.pop(key))
                if sibling["status"] != "ok":
                    return "review", "Fichas del modelo incompletas (" + sibling["status"] + ")", []
        if source.stage == "search" and page["status"] == "ok":
            # Una solicitud de investigación por modelo abarca los resultados autorizados.
            # Se revisa el conjunto antes de que una respuesta parcial pueda cerrar el grupo.
            model_checked = True
            for number, link in enumerate(page["links"]):
                if link in seen:
                    continue
                browser.permit_listing(source, link)
                result = visit(f"{chosen}.{number}", Source(link, stage="listing"))
                if result["status"] != "ok":
                    return "review", "Búsqueda de modelo incompleta (" + result["status"] + ")", []
        if page["status"] in {"blocked", "challenge", "denied"}:
            available = {k: v for k, v in available.items()
                         if urlsplit(v.url).hostname != urlsplit(source.url).hostname}
        official = [k for k, v in available.items() if v.kind == "official"]
        permitted = official or list(available)
        if page["status"] != "ok" and not facts:
            if not permitted:
                return "review", "Fuente sin acceso o sin adaptar (" + page["status"] + ")", []
            chosen = permitted[0]
            continue
        context = {"brand": product.brand, "model": product.model, "part": product.part,
                   "sources": consulted, "facts": facts, "available": permitted,
                   "actions": {k: available[k].stage for k in permitted},
                   "model_checked": model_checked, "rules": rules, "official_site": site}
        ai_key, reply = cached(db, "decision", context, lambda context=context: reviewer(context), stats)
        trace.append({"decision": ai_key})
        status, reason, rows = validate(context, reply)
        if status == "consult":
            chosen = reply["source_id"]
            continue
        if status == "confirmed":
            citations = [f for f in facts if f["id"] in reply["evidence_ids"]]
            method = citations[0]["method"]
            rows = [(ref, method, encode(opts), encode([f["id"] for f in citations if f["ref"] == ref]))
                    for ref, opts in rows]
        return status, reason, rows
    return "review", "Sin más fuentes autorizadas", []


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


def run(products, planner, browser, reviewer, root, revision, *, checkpoint=None, rules_path=FILE):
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
    target = folder / "variantes_de_prueba.csv"
    stats = {"page": 0, "decision": 0, "hits": 0, "resumed": 0}
    with closing(sqlite3.connect(folder / "estado.sqlite3")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT OR IGNORE INTO policy VALUES (?,?,?)",
                       (digest(rules), rules["version"], encode(rules)))
        previous = db.execute("SELECT report FROM brand_validation ORDER BY id DESC LIMIT 1").fetchone()
        report = json.loads(previous[0]) if previous else {}
        if report.get("status") != "approved":
            report, pages = inspect_site(browser, products[0].brand, plans)
            with db:
                db.execute("INSERT INTO brand_validation(status,report) VALUES (?,?)",
                           (report["status"], encode(report)))
                for url, page in pages.items():
                    request = {"url": url}
                    db.execute("INSERT OR IGNORE INTO cache(key,kind,request,response) VALUES (?,?,?,?)",
                               (digest(["page", request]), "page", encode(request), encode(page)))
            if report["status"] != "approved":
                raise ValueError(f"Marca en revisión. {report['reason']} Registro en {folder / 'estado.sqlite3'}")
        site = {key: report[key] for key in ("brand", "status", "methods", "options")}
        site["formats"] = sorted({layout["format"] for p in report["samples"] for layout in p["layouts"]})
        if browser.site.get("automatic"):
            from .discovery import product_plan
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
            if checkpoint:
                checkpoint("evaluated", product.sku)
            store_product(db, product, trace, result)
            logger.info("%s %s", product.sku, result[0])
            if checkpoint:
                checkpoint("committed", product.sku)
        records = db.execute("""
            SELECT p.sku,p.model,v.ref,v.options FROM products p JOIN variants v USING(sku)
            WHERE p.status='confirmed' ORDER BY p.sku,v.ref
        """).fetchall()
        groups = {key: [] for key in ("confirmed", "single", "review")}
        for sku, status in db.execute("SELECT sku,status FROM products ORDER BY sku"):
            groups[status].append(sku)
        if sum(map(len, groups.values())) != len(products):
            raise RuntimeError("El total de resultados no cuadra. Se omite la exportación.")
        write_csv(target, [output_row(sku, model, ref, json.loads(opts))
                           for sku, model, ref, opts in records])
        return {"groups": groups, "rows": len(records), "stats": stats, "csv": target, "site": report,
                "db": folder / "estado.sqlite3"}
