"""Enlaces por referencia, separados del texto destinado a la revisión."""
import re
from collections import defaultdict
from urllib.parse import urlsplit

from ..policy import normalize
from ..storage import read_json
from .outcomes import load_attempts

URL = re.compile(r"https?://[^\s<>\"']+")


def links(text):
    found = set()
    for value in URL.findall(text or ""):
        url = value.rstrip(".,;)]}")
        try:
            if urlsplit(url).hostname:
                found.add(url)
        except ValueError:
            continue
    return sorted(found)


def without_links(text):
    return " ".join(URL.sub("", text or "").split()).strip()


def _evidence_links(path):
    report = read_json(path, {})
    evidence = report.get("evidence", {})
    sources = {str(source.get("id", number)): source.get("url", "")
               for number, source in enumerate(evidence.get("sources", []))}
    found = defaultdict(set)
    for fact in evidence.get("facts", []):
        if fact.get("ref"):
            found[fact["ref"]].update(links(sources.get(str(fact.get("source", "")), "")))
    return found


def _attempt_links(attempt):
    urls = links(attempt.get("page", "")) or links(attempt.get("reason", ""))
    if urls or not attempt.get("report"):
        return urls
    report = read_json(attempt["report"], {})
    visits = report.get("visits", [])
    return links(report.get("page", "")) or (links(visits[-1].get("url", "")) if visits else [])


def annotate_sources(output, source, info, folder, reports):
    """Los enlaces no validan productos; solo señalan la evidencia o la consulta pendiente."""
    by_ref = defaultdict(set)
    for report in reports:
        for ref, urls in _evidence_links(report["report"]).items():
            by_ref[normalize(report["brand"]), ref].update(urls)
    groups = {index: group for group in info["groups"] for index in group["indexes"]}
    for index, attempt in load_attempts(folder).items():
        group = groups.get(int(index))
        if group is None:
            continue
        ref = source[int(index)]["Part Numbers"]
        if ref:
            urls = by_ref[normalize(group["brand"]), ref]
            if not urls:
                urls.update(_attempt_links(attempt))
    brands = {row["Slug"]: normalize(row["Brands"]) for row in output if row["Brands"]}
    for row in output:
        urls = by_ref[brands.get(row["Slug"], ""), row["Part Numbers"]]
        row["Information source"] = "\n".join(sorted(urls or links(row.get("Information source", ""))))
    for row in output:
        if row["Brands"] and not row["Part Numbers"]:
            row["Information source"] = "\n".join(sorted({url for child in output if child["Slug"] == row["Slug"]
                                                        for url in links(child["Information source"])}))
