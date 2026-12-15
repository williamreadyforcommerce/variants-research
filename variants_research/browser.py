"""Navegación con Playwright. El plan de fuentes lo construye Python."""
from playwright.sync_api import Error, sync_playwright

from .catalog import DEMO
from .pacing import MIN_GAP, paced
from .sources import Source, allowed, extract, listing_url, plan_for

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


class Browser:
    def __init__(self, urls, *, fixtures=None, pause=2.0, retries=1, parser=extract, site=None):
        self.urls = set(urls)
        self.site = DEMO_SITE if fixtures is FIXTURES and site is None else site
        self.catalog_parser = None
        self.searches = {}
        self.fixtures = fixtures
        self.pause = max(0 if fixtures is not None else MIN_GAP, pause)
        self.retries = max(0, min(2, retries))
        self.parser = parser
        self.calls = 0
        self.browser = None

    def register_search(self, source):
        if source.stage != "search" or source.kind != "official" or source.url not in self.urls:
            raise ValueError("Búsqueda fuera del plan.")
        self.searches[source.url] = source

    def permit_listing(self, search, url):
        if self.searches.get(search.url) != search or listing_url(search, url) != url:
            raise ValueError("Ficha no autorizada.")
        self.urls.add(url)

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
        if self.site and self.site.get("automatic"):
            from .discovery import public_url
            if not public_url(target):
                return route.abort()
        # La navegación no puede salir del destino autorizado por una redirección.
        response = route.fetch(max_redirects=0, timeout=15000)
        if 300 <= response.status < 400:
            self.redirect = {"status": "redirect", "http": response.status,
                             "location": response.headers.get("location", "")}
            return route.fulfill(status=200, content_type="text/html", body="<html></html>")
        return route.fulfill(response=response)

    def _visit(self, url):
        self.redirect = None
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
            if self.redirect:
                return self.redirect
            if not response or page.url != url:
                return {"status": "denied"}
            status = response.status
            if status in (401, 403, 407, 429) or response.headers.get("cf-mitigated") == "challenge":
                return {"status": "blocked", "http": status, "retry_after": response.headers.get("retry-after")}
            if "text/html" not in response.headers.get("content-type", ""):
                return {"status": "unsupported", "http": status}
            text = (page.title() + " " + page.locator("body").inner_text()[:3000]).casefold()
            if any(x in text for x in ("verify you are human", "just a moment...", "captcha",
                                       "access denied", "verifica que eres humano", "cloudflare ray id")):
                return {"status": "challenge", "http": status}
            if status >= 400:
                return {"status": "temporary" if status in (502, 503, 504) else "unavailable",
                        "http": status}
            if self.catalog_parser and url == self.site["catalog"]:
                return {**self.catalog_parser(page), "http": status}
            if url in self.searches:
                search = self.searches[url]
                links = page.locator(search.selector).evaluate_all(
                    "nodes => nodes.map(node => node.getAttribute('href'))"
                )
                found = dict.fromkeys(approved for link in links if link
                                       and (approved := listing_url(search, link)))
                if len(found) > 40:
                    return {"status": "oversized", "http": status}
                return {"status": "ok", "links": list(found), "http": status}
            return {**self.parser(page), "http": status}
        finally:
            context.close()

    def _attempt(self, url):
        from .telemetry import count, event
        self.calls += 1
        try:
            with event("page_visit"):
                result = self._visit(url)
            if result["status"] in {"blocked", "challenge"}:
                count("blocks")
            if result.get("http") == 429:
                count("rate_limits")
            return result
        except Error:
            return {"status": "temporary"}

    def read(self, url):
        if not allowed(url, self.urls):
            return {"status": "denied"}
        for attempt in range(self.retries + 1):
            if self.fixtures is None:
                result = paced(url, self.pause * (1 + attempt), lambda: self._attempt(url))
            else:
                result = self._attempt(url)
            if result["status"] != "temporary":
                break
        if result["status"] == "cooldown":
            from .telemetry import count
            count("cooldowns")
        return {**result, "attempts": attempt + 1}
