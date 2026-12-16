"""Navegación con Chromium mediante Playwright. El plan de fuentes lo construye Python."""
import base64

from playwright.sync_api import Error, sync_playwright

from ..paths import DEMO
from ..telemetry import count, event
from .demo import DEMO_SITE, FIXTURES
from .pacing import MIN_GAP, paced
from .sources import allowed, extract, listing_url, public_url

# Un sitio lento se espera: abandonar la página obliga a pedirla otra vez.
TIMEOUT = 45000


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
        self.browser = self.context = None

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

    def _serve_fixture(self, route, target):
        request = route.request
        if (request.url != target or request.method != "GET"
                or request.resource_type != "document" or request.frame.parent_frame is not None):
            return route.abort()
        if target not in self.fixtures:
            return route.abort()
        return route.fulfill(path=DEMO / self.fixtures[target], content_type="text/html; charset=utf-8")

    def _guard(self, page, target):
        """Chromium hace la petición; aquí solo se autoriza el documento pedido y se frenan las redirecciones."""
        session = self.context.new_cdp_session(page)
        frame = session.send("Page.getFrameTree")["frameTree"]["frame"]["id"]
        permitted = not (self.site and self.site.get("automatic")) or public_url(target)

        def paused(event):
            request, key = event["request"], {"requestId": event["requestId"]}
            status = event.get("responseStatusCode")
            if status is not None and 300 <= status < 400:
                headers = {item["name"].lower(): item["value"] for item in event.get("responseHeaders", [])}
                self.redirect = {"status": "redirect", "http": status, "location": headers.get("location", "")}
                session.send("Fetch.fulfillRequest", {
                    **key, "responseCode": 200, "responseHeaders": [{"name": "Content-Type", "value": "text/html"}],
                    "body": base64.b64encode(b"<html></html>").decode()})
            elif (permitted and request["url"] == target and request["method"] == "GET"
                  and event["resourceType"] == "Document" and event["frameId"] == frame):
                session.send("Fetch.continueRequest", key)
            else:
                session.send("Fetch.failRequest", {**key, "errorReason": "BlockedByClient"})

        session.on("Fetch.requestPaused", paused)
        session.send("Fetch.enable", {"patterns": [{"urlPattern": "*", "requestStage": stage}
                                                   for stage in ("Request", "Response")]})

    def _visit(self, url):
        self.redirect = None
        if self.browser is None:
            self.pw = sync_playwright().start()
            try:
                self.browser = self.pw.chromium.launch()
            except Error as error:
                self.pw.stop()
                raise RuntimeError("Instale el navegador con python -m playwright install chromium.") from error
            # Una sola sesión por producto, como un visitante que pasa de una página a otra.
            self.context = self.browser.new_context(service_workers="block", accept_downloads=False,
                                                    java_script_enabled=False)
        page = self.context.new_page()
        try:
            if self.fixtures is not None:
                page.route("**/*", lambda route: self._serve_fixture(route, url))
            else:
                self._guard(page, url)
            page.set_default_timeout(TIMEOUT)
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
                return {"status": "temporary" if status >= 500 else "unavailable",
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
            page.close()

    def _attempt(self, url):
        self.calls += 1
        try:
            with event("page_visit"):
                result = self._visit(url)
            if result["status"] in {"blocked", "challenge"}:
                count("blocks")
            if result.get("http") == 429:
                count("rate_limits")
            if result.get("http", 0) >= 500:
                count("server_errors")
            return result
        except Error:
            count("page_timeouts")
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
            count("cooldowns")
        return {**result, "attempts": attempt + 1}
