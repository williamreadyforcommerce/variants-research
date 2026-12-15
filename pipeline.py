"""Persistencia, decisiones por producto y reconstrucción determinista del CSV."""
import json
import logging
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from catalog import digest, write_csv
from review import collect, validate

VERSION = "0.1.0"
SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
  key TEXT PRIMARY KEY, kind TEXT NOT NULL, request TEXT NOT NULL,
  response TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS products (
  sku TEXT PRIMARY KEY, model TEXT NOT NULL, status TEXT NOT NULL,
  reason TEXT NOT NULL, trace TEXT NOT NULL, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS variants (
  sku TEXT REFERENCES products(sku), ref TEXT, color TEXT, size TEXT,
  PRIMARY KEY(sku, ref), UNIQUE(sku,color,size)
);
"""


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


def evaluate(db, product, sources, browser, reviewer, stats, trace):
    if not sources or sources[0].kind != "official":
        return "review", "Sin fuente oficial configurada", []
    if len({s.url for s in sources}) != len(sources) or len(sources) > 6:
        return "review", "Plan de fuentes repetido o excesivo", []
    available = {f"s{i}": s for i, s in enumerate(sources)}
    if any(s.kind not in ("official", "secondary") for s in sources):
        return "review", "Tipo de fuente desconocido", []
    chosen = "s0"
    facts, consulted = [], []
    while available:
        source = available.pop(chosen)
        page_key, page = cached(db, "page", {"url": source.url}, lambda: browser.read(source.url), stats)
        trace.append({"source_id": chosen, "page": page_key, "status": page["status"]})
        consulted.append({"id": chosen, "kind": source.kind, "status": page["status"]})
        facts.extend(collect(product, chosen, page))
        official = [k for k, v in available.items() if v.kind == "official"]
        permitted = official or list(available)
        if page["status"] != "ok" and not facts:
            if not permitted:
                return "review", "Fuente sin acceso o sin adaptar (" + page["status"] + ")", []
            chosen = permitted[0]
            continue
        context = {"brand": product.brand, "model": product.model, "sources": consulted,
                   "facts": facts, "available": permitted}
        ai_key, reply = cached(db, "decision", context, lambda: reviewer(context), stats)
        trace.append({"decision": ai_key})
        result = validate(context, reply)
        if result[0] != "consult":
            return result
        chosen = reply["source_id"]
    return "review", "Sin más fuentes autorizadas", []


def store_product(db, product, trace, result):
    status, reason, rows = result
    with db:
        db.execute("INSERT INTO products(sku,model,status,reason,trace) VALUES (?,?,?,?,?)",
                   (product.sku, product.model, status, reason, encode(trace)))
        db.executemany("INSERT INTO variants VALUES (?,?,?,?)",
                       [(product.sku, *row) for row in rows])
        # Ante colisiones entre productos se conservan las pruebas pero se excluyen ambos.
        db.execute("""
            UPDATE products SET status='review', reason='Referencia común a varios productos'
            WHERE sku IN (SELECT sku FROM variants WHERE ref IN
                (SELECT ref FROM variants GROUP BY ref HAVING COUNT(DISTINCT sku)>1))
        """)


def run(products, planner, browser, reviewer, root, revision, *, checkpoint=None):
    plans = [planner(product) for product in products]
    scope = digest([VERSION, revision, [asdict(p) for p in products],
                    [[asdict(s) for s in plan] for plan in plans]])
    folder = Path(root) / scope
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "variantes_de_prueba.csv"
    stats = {"page": 0, "decision": 0, "hits": 0, "resumed": 0}
    with closing(sqlite3.connect(folder / "estado.sqlite3")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        for product, plan in zip(products, plans, strict=True):
            if db.execute("SELECT 1 FROM products WHERE sku=?", (product.sku,)).fetchone():
                stats["resumed"] += 1
                continue
            trace = []
            try:
                result = evaluate(db, product, plan, browser, reviewer, stats, trace)
            except Uncertain as exc:
                result = "review", str(exc), []
            if checkpoint:
                checkpoint("evaluated", product.sku)
            store_product(db, product, trace, result)
            logging.info("%s %s", product.sku, result[0])
            if checkpoint:
                checkpoint("committed", product.sku)
        records = db.execute("""
            SELECT p.sku,p.model,v.ref,v.color,v.size FROM products p JOIN variants v USING(sku)
            WHERE p.status='confirmed' ORDER BY p.sku,v.ref
        """).fetchall()
        groups = {key: [] for key in ("confirmed", "single", "review")}
        for sku, status in db.execute("SELECT sku,status FROM products ORDER BY sku"):
            groups[status].append(sku)
        if sum(map(len, groups.values())) != len(products):
            raise RuntimeError("El total de resultados no cuadra. Se omite la exportación.")
        write_csv(target, records)
        return {"groups": groups, "rows": len(records), "stats": stats, "csv": target,
                "db": folder / "estado.sqlite3"}
