"""Informes confirmados reutilizables, vigentes por marca y referencia."""
from urllib.parse import urlsplit

from ..catalog import digest
from ..paths import evidence_files
from ..policy import literal, normalize
from ..review import validate
from ..storage import read_json


def evidence_reports(root):
    """El último informe por marca/referencia sustituye al anterior, incluso en revisión."""
    latest = {}
    for path in sorted(evidence_files(root), key=lambda p: (p.stat().st_mtime_ns, str(p))):
        try:
            report = read_json(path)
            evidence, product = report.get("evidence", {}), report.get("product", {})
            brand = evidence.get("brand") or product.get("Brands")
            part = evidence.get("part") or product.get("Part Numbers")
            if brand and part:
                latest[(normalize(brand), part)] = (path, report)
        except (ValueError, OSError, AttributeError, TypeError):
            continue
    accepted = []
    for path, report in latest.values():
        try:
            claim = _claim(path, report)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            continue
        if claim:
            accepted.append(claim)
    return accepted


def _claim(path, report):
    """Vuelve a validar el informe: su estado guardado no basta para reutilizarlo."""
    evidence = report["evidence"]
    status, _, variants = validate(evidence, report["decision"])
    if status not in {"confirmed", "single"} or report.get("status") != status:
        return None
    brand = normalize(evidence["brand"])
    claim = {"brand": evidence["brand"], "model": evidence["model"], "report": str(path)}
    if status == "single":
        part = evidence.get("part") or report.get("product", {}).get("Part Numbers")
        if not literal(part):
            return None
        return {**claim, "key": digest([brand, "single", part]), "variants": {part: []}, "kind": "single"}
    families = {f["family"] for f in evidence["facts"] if f.get("family")}
    identity = ["family", next(iter(families))] if len(families) == 1 else ["model", evidence["model"]]
    hosts = sorted({urlsplit(s["url"]).netloc for s in evidence.get("sources", []) if s.get("url")})
    return {**claim, "key": digest([brand, hosts, identity]), "variants": dict(variants)}
