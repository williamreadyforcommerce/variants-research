"""Investigación local de variantes y preparación de CSV de ensayo."""
import argparse
import csv
import json
import logging
import sqlite3
import sys
from functools import partial
from pathlib import Path

from .catalog import digest, local_sample, sample
from .codex import Codex, CodexUnavailable
from .exports.assistance import resume as resume_assistance
from .exports.audit import clarify_export, decide, review_case
from .exports.families import export_family
from .exports.pilot import prepare_pilot, run_pilot
from .exports.summary import summary_lines
from .exports.workflow import prepare, workflow
from .frame import Notices, show
from .paths import DEMO, PACKAGE, PROJECT
from .research.brand import inspect_brand
from .research.browser import Browser
from .research.demo import FIXTURES, demo_sources
from .research.discovery import discover
from .research.local import LocalReviewer
from .research.pipeline import run
from .research.sources import Source, extract, plan_for
from .research.trial import trial
from .review import simulated
from .storage import read_json
from .telemetry import latest

ROOT = PROJECT
PROFILE = ROOT / "local" / "profile.json"
DECISIONS = {"validate": "validated", "reject": "rejected", "pending": "pending"}

logger = logging.getLogger(__name__)


def revision(profile, files=()):
    """Huella del código y la configuración: un cambio abre un lote nuevo."""
    inputs = [*((path.name, path) for path in files),
              *((path.relative_to(PACKAGE).as_posix(), path) for path in sorted(PACKAGE.rglob("*.py")))]
    return digest([profile, [(name, path.read_text(encoding="utf-8")) for name, path in inputs]])


def demo_revision():
    return revision("simulated", [DEMO / name for name in sorted(FIXTURES.values())])


def pilot(path, brand, limit, *, profile_path=PROFILE, output=ROOT / "runs"):
    if not profile_path.is_file():
        raise ValueError("Piloto sin configurar. Se requiere el perfil local aprobado para esta marca.")
    profile = read_json(profile_path)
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


def parse_args(argv=None):
    cli = argparse.ArgumentParser(description="Variantes de Apollo · CSV de prueba")
    cli.add_argument("--input", type=Path, help="CSV local o XLSX de un producto.")
    cli.add_argument("--brand", help="Marca seleccionada. Opcional para XLSX.")
    cli.add_argument("--limit", type=int, help="Entre 10 y 20 productos")
    cli.add_argument("--refresh", action="store_true", help="Revalidar las páginas del ensayo XLSX")
    cli.add_argument("--gap", type=int, default=10, choices=range(10, 121), metavar="10-120",
                     help="Segundos de pausa entre visitas al mismo host en XLSX")
    cli.add_argument("--report", type=Path, help="Aplicar evidencia confirmada a un XLSX sin navegar")
    cli.add_argument("--fields", type=Path, help="JSON de columnas adicionales con rol parent o retail")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--run-export-batch", action="store_true", help="Recorrer pendientes por lote")
    cli.add_argument("--batch-size", type=int, default=20, help="Productos del lote")
    cli.add_argument("--all-pending", action="store_true", help="Recorrer todos los pendientes")
    mode.add_argument("--inspect-export", action="store_true", help="Inventariar CSV/XLSX mixto sin IA")
    mode.add_argument("--reconcile-export", action="store_true",
                      help="Reconstruir propuesta completa con informes locales")
    mode.add_argument("--investigate-export", action="store_true",
                      help="Investigar un producto/familia del export por Slug")
    mode.add_argument("--prepare-mixed-pilot", action="store_true",
                      help="Preparar muestra técnica fija de 10–20 productos sin consultas externas")
    mode.add_argument("--run-mixed-pilot", action="store_true",
                      help="Ejecutar o reanudar la muestra técnica fija del export mixto")
    mode.add_argument("--review-export", action="store_true", help="Consultar y revisar propuestas locales sin IA")
    mode.add_argument("--clarify-options", action="store_true",
                      help="Revisar con Codex los grupos sin opciones en la web y los nombres de opción poco claros")
    mode.add_argument("--metrics", action="store_true", help="Consultar mediciones de corridas locales")
    cli.add_argument("--decision", choices=tuple(DECISIONS), help="Decisión explícita de revisión")
    cli.add_argument("--fingerprint", help="Huella de la propuesta que se acaba de revisar")
    cli.add_argument("--note", default="", help="Observación de revisión; obligatoria al rechazar")
    cli.add_argument("--reviewer", help="Responsable de la revisión local")
    cli.add_argument("--pilot-size", type=int, help="Cantidad de productos de la muestra (por defecto 12)")
    cli.add_argument("--pilot-manifest", type=Path, help="Manifiesto local de la muestra fija")
    cli.add_argument("--slug", help="Slug exacto del producto del ensayo mixto (hasta 20 referencias)")
    cli.add_argument("--product-number", type=int,
                     help="Posición exacta del producto en el inventario (1 es el primero)")
    cli.add_argument("--local", action="store_true",
                     help="Investigar sin IA ni cuota; lo que no se demuestre queda pendiente para Codex")
    cli.add_argument("--json", action="store_true", help="Mostrar el resultado técnico completo en JSON")
    cli.add_argument("--retry-review", action="store_true",
                     help="Reintentar explícitamente el producto en revisión")
    return cli.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.WARNING, handlers=[Notices()])
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # un símbolo no debe detener una corrida
    try:
        return _mode(args)(args)
    except KeyboardInterrupt:
        logger.warning("Detenido. Tu avance está guardado.")
        return 130
    except CodexUnavailable as exc:
        logger.error("%s Tu avance está guardado; repite la operación cuando la IA esté disponible.", exc)
        return 3
    except (OSError, ValueError, RuntimeError, sqlite3.Error, csv.Error) as exc:
        logger.error("%s", exc)
        return 2


def _mode(args):
    """Elige el modo y rechaza opciones que pertenecen a otro."""
    if args.run_export_batch:
        return _export_batch
    if args.all_pending or args.batch_size != 20:
        raise ValueError("Las opciones de lote requieren --run-export-batch")
    if args.local and not (args.investigate_export or args.run_mixed_pilot):
        raise ValueError("--local requiere --investigate-export o --run-mixed-pilot")
    if args.metrics:
        return _metrics
    if args.review_export:
        return _review_export
    if args.decision or args.fingerprint or args.note or args.reviewer:
        raise ValueError("Las opciones de revisión requieren --review-export")
    if args.prepare_mixed_pilot or args.run_mixed_pilot:
        return _mixed_pilot
    if args.pilot_size is not None or args.pilot_manifest is not None:
        raise ValueError("Las opciones de muestra requieren --prepare-mixed-pilot o --run-mixed-pilot")
    if args.clarify_options:
        return _clarify_options
    if args.inspect_export or args.reconcile_export or args.investigate_export:
        return _mixed_export
    if args.slug is not None or args.product_number is not None or args.retry_review:
        raise ValueError("La selección por producto requiere un modo de export mixto.")
    if args.input and args.input.suffix.lower() == ".xlsx":
        return _apply_report if args.report else _single_trial
    if args.report or args.fields:
        raise ValueError("--report y --fields requieren un XLSX.")
    if not args.brand:
        raise ValueError("Se requiere --brand.")
    return _brand if args.input is None else _batch


def _print(data, *, omit=()):
    if omit:
        data = {k: v for k, v in data.items() if k not in omit}
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _report(args, result, *, omit):
    """Resumen legible por defecto; el detalle técnico sigue disponible con --json."""
    if args.json:
        _print(result, omit=omit)
    else:
        show("RESULTADO", summary_lines(result))


def _brief(args, data, title, lines, *, omit=()):
    if args.json:
        _print(data, omit=omit)
    else:
        show(title, lines)


def _engine(args):
    return LocalReviewer()


def _export_batch(args):
    from .exports.batch import run_batch

    if not args.input or args.slug or args.product_number or args.refresh or args.retry_review or args.report:
        raise ValueError("El lote requiere --input y tamaño opcional")
    result = run_batch(args.input, ROOT / "runs", size=None if args.all_pending else args.batch_size,
                       assist=not args.local, mapping=args.fields)
    _report(args, result, omit={"operations", "scope_results"})
    return _exit_code(result)


def _exit_code(result):
    if result.get("needs_ai") or result.get("pilot", {}).get("needs_ai"):
        return 4
    return 2 if result["status"] == "needs_review" else 0


def _takes_other_options(args):
    """Opciones que ningún modo de export mixto admite, además de exigir el archivo."""
    return not args.input or args.report or args.brand or args.limit is not None


def _metrics(args):
    _print(latest(ROOT / "runs", file=args.input))
    return 0


def _review_export(args):
    if (_takes_other_options(args) or args.refresh or args.retry_review
            or args.pilot_size is not None or args.pilot_manifest is not None
            or (args.slug is not None and args.product_number is not None)):
        raise ValueError("Revisión requiere --input y selección opcional por --slug o --product-number")
    selection = {"slug": args.slug, "product_number": args.product_number, "mapping": args.fields}
    if args.decision:
        if not args.fingerprint or (args.slug is None and args.product_number is None):
            raise ValueError("Una decisión requiere producto y --fingerprint de la propuesta leída")
        _print(decide(args.input, ROOT / "runs", decision=DECISIONS[args.decision], fingerprint=args.fingerprint,
                      note=args.note, reviewer=args.reviewer, **selection))
    else:
        _print(review_case(args.input, ROOT / "runs", **selection))
    return 0


def _clarify_options(args):
    if (_takes_other_options(args) or args.slug is not None or args.product_number is not None
            or args.refresh or args.retry_review):
        raise ValueError("--clarify-options solo requiere --input y --fields opcional")
    result = clarify_export(args.input, ROOT / "runs", mapping=args.fields)
    _report(args, result, omit={"operations", "scope_results"})
    return 0


def _mixed_pilot(args):
    if (_takes_other_options(args) or args.slug is not None or args.product_number is not None
            or args.refresh or args.retry_review
            or (args.prepare_mixed_pilot and args.pilot_manifest is not None)
            or (args.run_mixed_pilot and (args.pilot_manifest is None or args.pilot_size is not None))):
        raise ValueError("Preparar usa --input y --pilot-size opcional; "
                         "ejecutar requiere --input y --pilot-manifest")
    if args.prepare_mixed_pilot:
        size = 12 if args.pilot_size is None else args.pilot_size
        sample = prepare_pilot(args.input, ROOT / "runs", size=size, mapping=args.fields)
        _brief(args, sample, "MUESTRA PREPARADA", [f"✓ {sample['size']} productos listos para investigar."])
        return 0
    if not args.local:
        resume_assistance(ROOT / "runs")
    result = run_pilot(args.input, ROOT / "runs", args.pilot_manifest, mapping=args.fields, engine=_engine(args),
                       assist=not args.local)
    _report(args, result, omit={"operations", "scope_results"})
    return _exit_code(result)


def _mixed_export(args):
    selected = args.slug is not None or args.product_number is not None
    if (_takes_other_options(args) or (args.slug is not None and args.product_number is not None)
            or ((args.refresh or args.retry_review) and not args.investigate_export)
            or (args.inspect_export and selected) or (args.investigate_export and not selected)):
        raise ValueError("Investigar requiere --slug o --product-number; "
                         "revalidar usa --refresh y reintentar --retry-review.")
    if args.inspect_export:
        _, info, _ = prepare(args.input, ROOT / "runs", args.fields)
        _brief(args, info, args.input.name, [
            f"{info['products']} productos", "",
            f"Sin variantes   {info['singles']}", f"Con variantes   {info['parents']}"], omit={"groups", "rules"})
        return 0
    if args.investigate_export and not args.local:
        resume_assistance(ROOT / "runs")
    result = workflow(args.input, ROOT / "runs", slug=args.slug, product_number=args.product_number,
                      investigate=args.investigate_export, mapping=args.fields,
                      retry=args.retry_review, refresh=args.refresh, engine=_engine(args),
                      assist=args.investigate_export and not args.local)
    _report(args, result, omit={"operations"})
    return _exit_code(result)


def _apply_report(args):
    report = read_json(args.report)
    if (not isinstance(report, dict) or report.get("status") != "confirmed"
            or args.refresh or args.limit or args.brand):
        raise ValueError("Use solo el XLSX, un informe confirmado y el mapa opcional.")
    target = ROOT / "runs" / "exports" / ("report-" + digest([args.input.read_bytes().hex(), report])[:16])
    target.mkdir(parents=True, exist_ok=True)
    try:
        rows = export_family(args.input, report, target / "prueba.csv", args.fields)
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError("Informe incompleto.") from exc
    print(f"CSV de prueba con {rows} filas. Sin importación al PIM.")
    print(target / "prueba.csv")
    return 0


def _single_trial(args):
    if args.limit not in (None, 1):
        raise ValueError("El ensayo XLSX solo admite un producto.")
    report = trial(args.input, args.brand, ROOT / "runs", LocalReviewer(), refresh=args.refresh, gap=args.gap,
                   export=lambda report, target: export_family(args.input, report, target, args.fields))
    _print(report)
    return 2 if report["status"] == "review" else 0


def _brand(args):
    if args.limit is not None:
        raise ValueError("El límite requiere un archivo de entrada.")
    report = inspect_brand(args.brand, Codex(), ROOT / "runs")
    approved = report["status"] == "approved"
    _brief(args, report, args.brand, ["✓ Sitio oficial comprobado." if approved else
                                     "! No se pudo comprobar el sitio oficial. " + report.get("reason", "")])
    return 0 if approved else 2


def _batch(args):
    demo = args.input.resolve() == (DEMO / "products.csv").resolve()
    if demo:
        products = sample(args.input, args.brand, args.limit)
        with Browser(FIXTURES, fixtures=FIXTURES, pause=0) as browser:
            result = run(products, demo_sources, browser, simulated, ROOT / "runs", demo_revision())
    else:
        result = pilot(args.input, args.brand, args.limit)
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
