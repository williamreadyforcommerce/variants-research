"""Cola durable de revisiones: el proceso de IA solo escribe en sus propios trabajos."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
import warnings
from contextlib import closing
from pathlib import Path

from ..catalog import digest
from ..codex import Codex, CodexUnavailable
from ..paths import sheets_dir
from ..storage import atomic_json, read_json
from ..telemetry import Run, count, event
from . import combine, grouping, options, titles

MAX_CALLS = 6  # por corrida; solo se renueva al iniciar otra o reanudar de forma explícita
GROUP = 20  # revisiones que justifican una consulta antes de terminar la corrida
LEASE = 900
FILES = ("status.json", "progreso.json", "pendientes_ia.json", "opciones.json", "agrupacion.json",
         "titulos.json", "combinaciones.json")
RESULT_FILES = {"merges": combine.FILE, "groups": "agrupacion.json", "options": "opciones.json", "titles": "titulos.json"}


def connect(root):
    folder = Path(root) / "state" / "assistance"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "queue.sqlite3", timeout=2)
    db.execute("CREATE TABLE IF NOT EXISTS jobs(id PRIMARY KEY, folder, state, tasks, error DEFAULT '')")
    db.execute("CREATE TABLE IF NOT EXISTS worker(id PRIMARY KEY, token, until REAL, paused INTEGER, "
               "calls INTEGER DEFAULT 0)")
    if "calls" not in {column[1] for column in db.execute("PRAGMA table_info(worker)")}:
        db.execute("ALTER TABLE worker ADD COLUMN calls INTEGER DEFAULT 0")
    db.execute("INSERT OR IGNORE INTO worker VALUES(1,'',0,0,0)")
    db.commit()
    return db


def tasks(frame, info, folder, reports):
    asked = grouping.questions(frame.to_dict("records"), info, folder, reports)
    products = read_json(folder / "status.json", {}).get("products", {})
    groups = grouping.pending_groups(asked, folder, products)
    combined = combine.apply(reports, folder)
    collected = {"merges": combine.pending(folder, reports, info),
                 "groups": {slug: asked[slug] for slug in groups},
                 "options": options.pending_names(info, folder, combined, products),
                 "titles": titles.questions(info, folder, combined)}
    return [{"kind": kind, "key": key, "facts": digest(data), "scope": str(folder.resolve())}
            for kind, values in collected.items() for key, data in values.items()]


def _snapshot(frame, info, folder, reports, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        if (folder / name).exists():
            shutil.copyfile(folder / name, destination / name)
    catalog = sheets_dir(folder) / "catalogo_propuesto.csv"
    if catalog.exists():
        shutil.copyfile(catalog, destination / catalog.name)
    paths = {}

    def proof(path):
        if not path or not Path(path).is_file():
            return path
        if path not in paths:
            target = destination / ("proof-" + digest(path)[:16] + ".json")
            shutil.copyfile(path, target)
            paths[path] = str(target)
        return paths[path]

    copied = [{**report, "report": proof(report["report"])} for report in reports]
    for name in ("progreso.json", "pendientes_ia.json"):
        journal = read_json(destination / name, {})
        for attempt in journal.values():
            if attempt.get("report"):
                attempt["report"] = proof(attempt["report"])
        atomic_json(destination / name, journal)
    atomic_json(destination / "snapshot.json", {"records": frame.to_dict("records"), "info": info, "reports": copied})


def enqueue(frame, info, folder, reports, root, *, resume=False, launch=True, minimum=1):
    """Con `minimum`, las revisiones sueltas esperan a formar un grupo."""
    try:
        return _enqueue(frame, info, folder, reports, root, resume=resume, launch=launch, minimum=minimum)
    except (OSError, sqlite3.Error, ValueError) as error:
        return {"state": "unavailable", "reason": str(error)[:300]}


def _enqueue(frame, info, folder, reports, root, *, resume, launch, minimum):
    """Agrupa tareas nuevas sin esperar al modelo ni repetir las que ya están en curso."""
    current = tasks(frame, info, folder, reports)
    with closing(connect(root)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if resume:
            _renew(db)
        known = {digest(task) for row in db.execute("SELECT tasks FROM jobs WHERE state IN ('queued','running','done','blocked')")
                 for task in json.loads(row[0])}
        fresh = [task for task in current if digest(task) not in known]
        if fresh and len(fresh) >= minimum:
            job_id = uuid.uuid4().hex
            destination = Path(root).resolve() / "state" / "assistance" / "jobs" / job_id
            _snapshot(frame, info, folder, reports, destination)
            atomic_json(destination / "request.json", {"source": str(folder.resolve()), "tasks": fresh})
            db.execute("INSERT INTO jobs(id,folder,state,tasks) VALUES(?,?,'queued',?)",
                       (job_id, str(destination), json.dumps(fresh)))
    if launch:
        kick(root)
    return summary(root)


def _renew(db):
    db.execute("UPDATE worker SET paused=0,calls=0 WHERE id=1")
    db.execute("UPDATE jobs SET state='queued' WHERE state='blocked'")


def kick(root):
    """Una sola instancia; recupera los trabajos que dejó a medias un proceso que ya no existe."""
    if os.environ.get("VARIANTS_ASSISTANCE_AUTOSTART") == "0":
        return
    token = uuid.uuid4().hex
    with closing(connect(root)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _, until, paused = db.execute("SELECT token,until,paused FROM worker WHERE id=1").fetchone()
        if paused or until > time.time() or not db.execute(
                "SELECT 1 FROM jobs WHERE state IN ('queued','running')").fetchone():
            return
        db.execute("UPDATE jobs SET state='queued' WHERE state='running'")
        db.execute("UPDATE worker SET token=?,until=? WHERE id=1", (token, time.time() + LEASE))
    try:
        # El hijo se desacopla intencionalmente: nunca esperar a su finalización aquí.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)
            process = subprocess.Popen(
                [sys.executable, "-m", "variants_research.exports.assistance", str(Path(root).resolve()), token],
                cwd=Path(__file__).resolve().parents[2], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            del process
    except OSError:
        with closing(connect(root)) as db, db:
            db.execute("UPDATE worker SET until=0,paused=1 WHERE token=?", (token,))


def summary(root):
    with closing(connect(root)) as db:
        counts = dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
        paused, calls = db.execute("SELECT paused,calls FROM worker WHERE id=1").fetchone()
    return {"jobs": counts, "paused": bool(paused), "calls": calls, "max_calls_per_run": MAX_CALLS,
            "tokens": None, "remaining_quota": None}


class Budget:
    """Cuenta las consultas de toda la corrida, aunque la atiendan varios procesos seguidos."""

    def __init__(self, engine=None, *, spent=0, spend=None):
        self.engine, self.spent, self.calls, self.kind, self.spend = engine, spent, 0, "review", spend

    def request(self, prompt, schema):
        if self.spent + self.calls >= MAX_CALLS:
            raise CodexUnavailable("Límite de consultas de la corrida; continúa en la siguiente")
        self.engine = self.engine or Codex()
        self.calls += 1
        if self.spend:
            self.spend()
        with event("assistance_" + self.kind):
            return self.engine.request(prompt, schema)


def _process(folder, engine):
    snapshot = read_json(folder / "snapshot.json")
    info, reports = snapshot["info"], snapshot["reports"]
    kinds = {task["kind"] for task in read_json(folder / "request.json")["tasks"]}
    selected = {kind: {task["key"] for task in read_json(folder / "request.json")["tasks"]
                      if task["kind"] == kind} for kind in kinds}
    if "merges" in kinds:
        engine.kind = "merges"
        combine.review(info, folder, reports, engine, selected=selected["merges"])
    combined = combine.apply(reports, folder)
    if "groups" in kinds:
        engine.kind = "groups"
        grouping.review_groups(snapshot["records"], info, folder, reports, engine, selected=selected["groups"])
    if "options" in kinds:
        engine.kind = "options"
        options.clarify(info, folder, combined, engine, selected=selected["options"])
    if "titles" in kinds:
        engine.kind = "titles"
        titles.review(info, folder, combined, engine, selected=selected["titles"])


def worker(root, token, engine=None):
    """Nunca escribe propuestas, evidencias originales ni el estado del investigador."""
    with Run(root, "background_assistance") as run:
        with closing(connect(root)) as db:
            def spend():
                # También renueva el plazo: un trabajo largo no debe parecer abandonado.
                with db:
                    db.execute("UPDATE worker SET calls=calls+1,until=? WHERE token=?", (time.time() + LEASE, token))

            budget = Budget(engine, spent=db.execute("SELECT calls FROM worker WHERE id=1").fetchone()[0], spend=spend)
            try:
                while True:
                    with db:
                        db.execute("BEGIN IMMEDIATE")
                        lease = db.execute("SELECT token FROM worker WHERE id=1").fetchone()[0]
                        if lease != token:
                            return
                        job = db.execute("SELECT id,folder FROM jobs WHERE state='queued' ORDER BY rowid LIMIT 1").fetchone()
                        if job is None:
                            db.execute("UPDATE worker SET until=0 WHERE token=?", (token,))
                            return
                        db.execute("UPDATE jobs SET state='running' WHERE id=?", (job[0],))
                    try:
                        _process(Path(job[1]), budget)
                    except (RuntimeError, ValueError, OSError, KeyError, TypeError) as error:
                        with db:
                            db.execute("UPDATE jobs SET state='blocked',error=? WHERE id=?", (str(error)[:300], job[0]))
                            db.execute("UPDATE worker SET paused=1 WHERE token=?", (token,))
                        count("assistance_paused")
                        return
                    with db:
                        db.execute("UPDATE jobs SET state='done' WHERE id=?", (job[0],))
                        db.execute("UPDATE worker SET until=? WHERE token=?", (time.time() + LEASE, token))
                    count("assistance_jobs_completed")
            finally:
                with db:
                    db.execute("UPDATE worker SET until=0 WHERE token=?", (token,))
                run.data["calls"] = budget.calls


def adopt(root, previous, folder):
    """Las revisiones ya pedidas para la carpeta anterior sirven en la nueva; no se vuelven a pagar."""
    if not (Path(root) / "state" / "assistance" / "queue.sqlite3").exists():
        return
    source, scope = str(previous.resolve()), str(folder.resolve())
    with closing(connect(root)) as db, db:
        for job_id, path, encoded in db.execute("SELECT id,folder,tasks FROM jobs WHERE state<>'collected'").fetchall():
            request = read_json(Path(path) / "request.json", {})
            if request.get("source") == source:
                moved = [{**task, "scope": scope} for task in json.loads(encoded)]
                atomic_json(Path(path) / "request.json", {**request, "source": scope, "tasks": moved})
                db.execute("UPDATE jobs SET tasks=? WHERE id=?", (json.dumps(moved), job_id))


def collect(frame, info, folder, reports, root):
    """Solo el investigador incorpora respuestas compatibles, en un punto seguro."""
    if not (Path(root) / "state" / "assistance" / "queue.sqlite3").exists():
        return
    current = {digest(task) for task in tasks(frame, info, folder, reports)}
    with closing(connect(root)) as db, db:
        for job_id, path, encoded in db.execute("SELECT id,folder,tasks FROM jobs WHERE state='done'").fetchall():
            job = Path(path)
            if read_json(job / "request.json")["source"] != str(folder.resolve()):
                continue
            incomplete = False
            for task in json.loads(encoded):
                if digest(task) not in current:
                    continue
                name = RESULT_FILES[task["kind"]]
                answers = read_json(job / name, {})
                answer = answers.get(task["key"])
                if answer is not None:
                    saved = read_json(folder / name, {})
                    saved[task["key"]] = answer
                    atomic_json(folder / name, saved)
                else:
                    incomplete = True
            db.execute("UPDATE jobs SET state=?,error=? WHERE id=?",
                       ("blocked" if incomplete else "collected",
                        "Respuesta incompleta; requiere reanudación explícita" if incomplete else "", job_id))


def resume(root):
    if not (Path(root) / "state" / "assistance" / "queue.sqlite3").exists():
        return
    with closing(connect(root)) as db, db:
        _renew(db)
    kick(root)


if __name__ == "__main__":
    worker(Path(sys.argv[1]), sys.argv[2])
