"""Planes de navegación acotados y lectura de tablas y datos estructurados públicos."""
import json
import re
import socket
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import quote, unquote, urljoin, urlsplit


@dataclass(frozen=True)
class Source:
    url: str
    kind: str = "official"
    stage: str = "detail"
    selector: str = ""
    prefix: str = ""


def allowed(url, urls):
    try:
        p = urlsplit(url)
        return (url in urls and p.scheme == "https" and bool(p.hostname)
                and p.username is None and p.password is None and p.port in (None, 443)
                and not p.fragment and not any(c.isspace() or c == "\\" for c in url)
                and not any(c in unquote(p.path) for c in ("\\", "%", "\0"))
                and not any(part in (".", "..") for part in unquote(p.path).split("/")))
    except ValueError:
        return False


def public_url(url, resolve=True):
    if not isinstance(url, str) or not allowed(url, {url}) or len(url) > 1024:
        return False
    host = urlsplit(url).hostname
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", host):
        return False
    if not resolve:
        return True
    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(ip_address(a[4][0]).is_global for a in addresses)
    except (ValueError, OSError):
        return False


def listing_url(search, href):
    """Solo una ficha del mismo origen y directorio autorizado por el perfil."""
    if not (search.stage == "search" and search.kind == "official" and search.prefix.startswith("/")
            and search.prefix.endswith("/") and search.prefix != "/"):
        return None
    try:
        url = urljoin(search.url, href)
        p = urlsplit(url)
        if (allowed(url, {url}) and p.netloc == urlsplit(search.url).netloc
                and p.path.startswith(search.prefix) and len(p.path) > len(search.prefix)
                and not p.query):
            return url
    except ValueError:
        pass
    return None


def plan_for(product, config):
    def expand(template):
        if not isinstance(template, str):
            raise ValueError("Se requiere una URL autorizada para la marca.")
        if "{part}" in template and not product.part:
            raise ValueError("El plan requiere el número de parte.")
        result = template.replace("{model}", quote(product.model, safe="")).replace(
            "{part}", quote(product.part, safe=""))
        if (not allowed(result, {result}) or urlsplit(result).netloc != urlsplit(template).netloc
                or "{" in result or "}" in result):
            raise ValueError("Plantilla de fuente inválida.")
        return result

    sources = [Source(expand(config.get("detail")))]
    if config.get("search"):
        selector, prefix = config.get("selector"), config.get("prefix")
        if (not isinstance(selector, str) or not selector.strip() or not isinstance(prefix, str)
                or not prefix.startswith("/") or not prefix.endswith("/") or prefix == "/"
                or not isinstance(config["search"], str) or "{model}" not in config["search"]):
            raise ValueError("Configurar búsqueda por modelo, selector y directorio de fichas.")
        sources.append(Source(expand(config["search"]), "official", "search", selector, prefix))
    if config.get("secondary"):
        sources.append(Source(expand(config["secondary"]), "secondary"))
    return sources


def text(value):
    if isinstance(value, dict):
        value = value.get("name")
    return value.strip() if isinstance(value, str) else ""


def schema_name(key):
    return re.split(r"[/#:]", text(key))[-1]


def article(node, parent=None, attributes=None):
    parent = parent or {}
    relation = node.get("isVariantOf")
    group = relation if isinstance(relation, dict) else {}
    names = parent.get("variesBy") or group.get("variesBy") or attributes
    if not names:
        names = [key for key in ("color", "size", "material", "pattern") if key in node]
    if isinstance(names, str):
        names = [names]
    if not isinstance(names, list):
        names = []
    properties = node.get("additionalProperty", [])
    if isinstance(properties, dict):
        properties = [properties]
    options = []
    for field in names:
        key = schema_name(field)
        values = [text(node[key])] if key in node else []
        if isinstance(properties, list):
            values.extend(text(p.get("value")) for p in properties
                          if isinstance(p, dict) and text(p.get("name")).casefold() == key.casefold())
        options.append([key, values[0] if len(values) == 1 else ""])
    brand = text(node.get("brand") or parent.get("brand") or group.get("brand"))
    model = text(node.get("model") or parent.get("model") or group.get("model"))
    if any(text(group.get(key)) and text(group[key]).casefold() != value.casefold()
           for key, value in (("model", model), ("brand", brand))):
        raise ValueError("Identidad de familia ambigua")
    ref = node.get("mpn") or node.get("sku")
    return {"brand": brand, "model": model, "ref": str(ref) if type(ref) is int else text(ref),
            "title": text(node.get("name"))[:200],
            "family": text(parent.get("productGroupID") or group.get("productGroupID")),
            "options": options, "method": "direct" if parent else "model"}


def structured(document, attributes=None):
    nodes = document if isinstance(document, list) else [document]
    for node in nodes:
        if not isinstance(node, dict):
            continue
        if isinstance(node.get("@graph"), list):
            yield from structured(node["@graph"], attributes)
        kind = node.get("@type")
        if kind == "ProductGroup":
            children = node.get("hasVariant", [])
            if not isinstance(children, list) or not children:
                raise ValueError("Grupo incompleto")
            for item in children:
                if not isinstance(item, dict):
                    raise ValueError("Variante incompleta")
                row = article(item, node, attributes)
                for field in ("model", "brand"):
                    if text(node.get(field)) and text(node[field]).casefold() != row[field].casefold():
                        raise ValueError("Identidad contradictoria dentro del grupo")
                if not row["brand"] or not row["model"]:
                    raise ValueError("Grupo sin identidad")
                yield row
        elif kind == "Product":
            yield article(node, attributes=attributes)


def extract(page, *, attributes=None, selector="table", identifiers=("Modelo", "Referencia")):
    """Lee una combinación explícita por fila u objeto. Conserva incluso una cuarta opción."""
    records = []
    notes = page.locator("p").all_inner_texts()
    for table in page.locator(selector).all():
        headers = [h.strip() for h in table.locator("thead th").all_inner_texts()]
        if headers[:2] != list(identifiers):
            if selector != "table" or headers[:1] == [identifiers[0]]:
                return {"status": "schema_changed"}
            continue
        rows = table.locator("tbody tr").evaluate_all(
            "rows => rows.map(row => Array.from(row.cells, cell => cell.innerText.trim()))"
        )
        for row in rows:
            if len(row) != len(headers):
                return {"status": "schema_changed"}
            records.append({"model": row[0], "ref": row[1], "method": "direct", "format": "HTML",
                            "options": [list(pair) for pair in zip(headers[2:], row[2:], strict=True)]})
    try:
        for raw in page.locator('script[type="application/ld+json"]').all_text_contents():
            if len(raw) > 500_000:
                return {"status": "oversized"}
            records.extend(structured(json.loads(raw), attributes))
    except (ValueError, RecursionError):
        return {"status": "schema_changed"}
    if len(records) + len(notes) > 500:
        return {"status": "oversized"}
    return {"status": "ok", "rows": records, "notes": [n[:300] for n in notes if " | " in n]}
