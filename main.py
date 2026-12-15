"""Investigación local de variantes y preparación de CSV de ensayo."""
import argparse
import csv
import json
import logging
import sqlite3
from functools import partial
from pathlib import Path

from browser import Browser, FIXTURES, demo_sources
from catalog import DEMO, digest, local_sample, sample
from pipeline import run
from review import Codex, simulated
from sources import Source, extract, plan_for
from discovery import discover, inspect_brand

ROOT = DEMO.parent
PROFILE = ROOT / "local" / "profile.json"


def revision(profile, files=()):
    inputs = [*files, *sorted(ROOT.glob("*.py"))]
    return digest([profile, [(path.name, path.read_text(encoding="utf-8")) for path in inputs]])


def demo_revision():
    return revision("simulated", [DEMO / name for name in sorted(FIXTURES.values())])


def pilot(path, brand, limit, *, profile_path=PROFILE, output=ROOT / "runs"):
    if not profile_path.is_file():
        raise ValueError("Piloto sin configurar. Se requiere el perfil local aprobado para esta marca.")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if not isinstance(profile, dict) or profile.get("reviewer") != "codex-chatgpt":
        raise ValueError("Antes de consultar la IA, habilite el perfil con sesión de ChatGPT.")
    products = local_sample(path, brand, limit, profile)
    engine = Codex()
    if not profile.get("official_site"):
        site = discover(brand, engine, output)
        with Browser([site["catalog"]], site=site) as browser:
            return run(products, lambda p: [Source(site["catalog"])], browser, engine,
                       output, revision(profile))
    config = profile.get("sources")
    if not isinstance(config, dict):
        raise ValueError("Faltan las fuentes autorizadas.")
    attributes = config.get("attributes", [])
    if not isinstance(attributes, list) or not all(isinstance(x, str) and x.strip() for x in attributes):
        raise ValueError("Atributos de ficha inválidos.")
    identifiers = config.get("table_keys", ["Modelo", "Referencia"])
    if (not isinstance(identifiers, list) or len(identifiers) != 2
            or not all(isinstance(v, str) and v.strip() for v in identifiers)
            or identifiers[0] == identifiers[1]):
        raise ValueError("Faltan los encabezados de modelo y referencia.")
    planner = partial(plan_for, config=config)
    urls = {source.url for product in products for source in planner(product)}
    parser = partial(extract, attributes=attributes, selector=config.get("table", "table"),
                     identifiers=identifiers)
    with Browser(urls, parser=parser, site=profile.get("official_site"), pause=float(config.get("pause", 2)),
                 retries=int(config.get("retries", 1))) as browser:
        return run(products, planner, browser, engine, output, revision(profile))


def main(argv=None):
    cli = argparse.ArgumentParser(description="Variantes de Apollo · CSV de prueba")
    cli.add_argument("--input", type=Path, help="CSV local o XLSX de un producto.")
    cli.add_argument("--brand", help="Marca seleccionada. Opcional para XLSX.")
    cli.add_argument("--limit", type=int, help="Entre 10 y 20 productos")
    cli.add_argument("--refresh", action="store_true", help="Revalidar las páginas del ensayo XLSX")
    cli.add_argument("--gap", type=int, default=6, choices=range(6, 121), metavar="6-120",
                     help="Segundos de pausa entre visitas al mismo host en XLSX")
    cli.add_argument("--report", type=Path, help="Aplicar evidencia confirmada a un XLSX sin navegar")
    cli.add_argument("--fields", type=Path, help="JSON de columnas adicionales con rol parent o retail")
    args = cli.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        if args.input and args.input.suffix.lower() == ".xlsx":
            from trial import trial
            if args.report:
                from families import export_family
                report = json.loads(args.report.read_text(encoding="utf-8"))
                if (not isinstance(report, dict) or report.get("status") != "confirmed"
                        or args.refresh or args.limit or args.brand):
                    raise ValueError("Use solo el XLSX, un informe confirmado y el mapa opcional.")
                target = ROOT / "runs" / digest([args.input.read_bytes().hex(), report])[:16]
                target.mkdir(parents=True, exist_ok=True)
                try:
                    count = export_family(args.input, report, target / "prueba.csv", args.fields)
                except (KeyError, TypeError, AttributeError, IndexError) as exc:
                    raise ValueError("Informe incompleto.") from exc
                print(f"CSV de prueba con {count} filas. Sin importación al PIM.")
                print(target / "prueba.csv")
                return 0
            if args.limit not in (None, 1):
                raise ValueError("El ensayo XLSX solo admite un producto.")
            report = trial(args.input, args.brand, ROOT / "runs", Codex(), refresh=args.refresh,
                           gap=args.gap, mapping=args.fields)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 2 if report["status"] == "review" else 0
        if args.report or args.fields:
            raise ValueError("--report y --fields requieren un XLSX.")
        if not args.brand:
            raise ValueError("Se requiere --brand.")
        if args.input is None:
            if args.limit is not None:
                raise ValueError("El límite requiere un archivo de entrada.")
            report = inspect_brand(args.brand, Codex(), ROOT / "runs")
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["status"] == "approved" else 2
        demo = args.input.resolve() == (DEMO / "products.csv").resolve()
        if demo:
            products = sample(args.input, args.brand, args.limit)
            with Browser(FIXTURES, fixtures=FIXTURES, pause=0) as browser:
                result = run(products, demo_sources, browser, simulated, ROOT / "runs", demo_revision())
        else:
            result = pilot(args.input, args.brand, args.limit)
    except KeyboardInterrupt:
        logging.warning("Proceso interrumpido. Repita el mismo comando para reanudar.")
        return 130
    except (OSError, ValueError, RuntimeError, sqlite3.Error, csv.Error) as exc:
        logging.error("%s", exc)
        return 2
    mode = "PRUEBA FICTICIA" if demo else "PILOTO LOCAL"
    print(f"{mode} | Sin importación al PIM | {sum(map(len, result['groups'].values()))} productos")
    for key, label in (("confirmed", "Con variantes"), ("single", "Configuración única"),
                       ("review", "Por revisar")):
        ids = result["groups"][key]
        print(f"{label} ({len(ids)})  {', '.join(ids)}")
    stats = result["stats"]
    print(f"Sitio oficial validado con {len(result['site']['samples'])} fichas de muestra.")
    print(f"{result['rows']} filas de prueba · {stats['page']} páginas nuevas de investigación · "
          f"{stats['decision']} decisiones nuevas · {stats['resumed']} recuperados")
    print(result["csv"])
    print(result["db"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
