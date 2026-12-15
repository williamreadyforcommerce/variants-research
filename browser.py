"""Navegación con Playwright. El plan de fuentes lo construye Python."""
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

from catalog import DEMO

CATALOG = "https://marca.invalid/catalogo"
BLOCKED = "https://marca.invalid/ficha/M-04"
SECONDARY = "https://distribuidor.invalid/catalogo"
FIXTURES = {CATALOG: "catalog.html", BLOCKED: "blocked.html", SECONDARY: "secondary.html"}


@dataclass(frozen=True)
class Source:
    url: str
    kind: str = "official"


def demo_sources(product):
    if product.model == "M-04":
        return [Source(BLOCKED)]
    plan = [Source(CATALOG)]
    if product.model == "M-09":
        plan.append(Source(SECONDARY, "secondary"))
    return plan


def allowed(url, urls):
    p = urlsplit(url)
    return (url in urls and p.scheme == "https" and bool(p.hostname)
            and p.username is None and p.password is None and p.port in (None, 443)
            and not p.fragment and not any(c.isspace() or c == "\\" for c in url))


def extract(page):
    """Adaptador del HTML ficticio. Nunca infiere el significado de una tabla nueva."""
    headers = page.locator("table thead th").all_inner_texts()
    if headers and headers != ["Modelo", "Referencia", "Color", "Talla"]:
        return {"status": "schema_changed"}
    rows = page.locator("table tbody tr").evaluate_all(
        "rows => rows.map(row => Array.from(row.cells, cell => cell.innerText.trim()))"
    )
    notes = page.locator("p").all_inner_texts()
    if any(len(r) != 4 for r in rows) or len(rows) + len(notes) > 500:
        return {"status": "schema_changed"}
    return {"status": "ok", "rows": rows, "notes": [n[:300] for n in notes]}


class Browser:
    def __init__(self, urls, *, fixtures=None, pause=2.0, retries=1, parser=extract):
        self.urls = frozenset(urls)
        self.fixtures = fixtures
        self.pause = max(0 if fixtures is not None else 1, pause)
        self.retries = max(0, min(2, retries))
        self.parser = parser
        self.calls = 0
        self.last = None
        self.browser = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.browser:
            self.browser.close()
            self.pw.stop()

    def _route(self, route, target):
        request = route.request
        if (request.url != target or request.method != "GET"
                or request.resource_type != "document" or request.frame.parent_frame is not None):
            return route.abort()
        if self.fixtures is not None:
            if target not in self.fixtures:
                return route.abort()
            return route.fulfill(path=DEMO / self.fixtures[target], content_type="text/html; charset=utf-8")
        # La navegación no puede salir del destino autorizado por una redirección.
        response = route.fetch(max_redirects=0, timeout=15000)
        if 300 <= response.status < 400:
            return route.fulfill(status=403, body="Redirección sin autorizar")
        return route.fulfill(response=response)

    def _visit(self, url):
        if self.browser is None:
            self.pw = sync_playwright().start()
            try:
                self.browser = self.pw.chromium.launch()
            except Error as error:
                self.pw.stop()
                raise RuntimeError("Instale el navegador con python -m playwright install chromium.") from error
        context = self.browser.new_context(service_workers="block", accept_downloads=False,
                                           java_script_enabled=False)
        try:
            context.route("**/*", lambda route: self._route(route, url))
            page = context.new_page()
            page.set_default_timeout(18000)
            response = page.goto(url, wait_until="domcontentloaded")
            if not response or page.url != url:
                return {"status": "denied"}
            status = response.status
            if status in (401, 403, 407, 429) or response.headers.get("cf-mitigated") == "challenge":
                return {"status": "blocked", "http": status}
            if "text/html" not in response.headers.get("content-type", ""):
                return {"status": "unsupported", "http": status}
            text = (page.title() + " " + page.locator("body").inner_text()[:3000]).casefold()
            if any(x in text for x in ("verify you are human", "just a moment...", "captcha",
                                       "access denied", "verifica que eres humano", "cloudflare ray id")):
                return {"status": "challenge", "http": status}
            if status >= 400:
                return {"status": "temporary" if status in (502, 503, 504) else "unavailable",
                        "http": status}
            return {**self.parser(page), "http": status}
        finally:
            context.close()

    def read(self, url):
        if not allowed(url, self.urls):
            return {"status": "denied"}
        for attempt in range(self.retries + 1):
            if self.last is not None:
                time.sleep(max(0, self.pause * (1 + attempt) - (time.monotonic() - self.last)))
            self.calls += 1
            try:
                result = self._visit(url)
            except Error:
                result = {"status": "temporary"}
            self.last = time.monotonic()
            if result["status"] != "temporary":
                break
        return {**result, "attempts": attempt + 1}
