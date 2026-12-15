"""Medición local de operaciones observadas, sin guardar prompts ni credenciales."""
import json
import time
import uuid
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

ACTIVE = ContextVar("variants_run_metrics", default=None)


def now():
    return datetime.now(timezone.utc).isoformat()


class Run:
    def __init__(self, root, kind, **metadata):
        self.folder = Path(root) / "telemetry"
        self.path = self.folder / (uuid.uuid4().hex + ".json")
        self.data = {"id": self.path.stem, "kind": kind, "started_at": now(), "state": "running",
                     "metadata": metadata, "counts": {}, "durations": {}, "children": [],
                     "tokens": None, "remaining_quota": None,
                     "measurement": "Solicitudes CLI y visitas observadas; no estima tokens ni reintentos internos de Codex"}
        self.counts, self.durations = Counter(), Counter()

    def save(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        self.data.update(counts=dict(self.counts), durations=dict(self.durations))
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.path)

    def __enter__(self):
        self.parent = ACTIVE.get()
        self.token = ACTIVE.set(self)
        self.start = time.monotonic()
        self.save()
        return self

    def __exit__(self, kind, error, trace):
        self.data.update(state="interrupted" if kind and issubclass(kind, KeyboardInterrupt) else "failed" if kind else "completed",
                         finished_at=now(), elapsed_seconds=round(time.monotonic() - self.start, 3))
        if kind:
            self.data["error_type"] = kind.__name__
        try:
            self.save()
        finally:
            ACTIVE.reset(self.token)
        if self.parent is not None:
            self.parent.counts.update(self.counts)
            self.parent.durations.update(self.durations)
            self.parent.data["children"].append(str(self.path))
            self.parent.save()


def count(name, amount=1):
    run = ACTIVE.get()
    if run is not None:
        run.counts[name] += amount
        run.save()


@contextmanager
def event(name, *, search=False):
    run = ACTIVE.get()
    if run is None:
        yield
        return
    run.counts[name + "_started"] += 1
    if name == "ai_request" and search:
        run.counts["ai_web_search_requests"] += 1
    run.save()
    start = time.monotonic()
    try:
        yield
    except BaseException:
        run.counts[name + "_failed"] += 1
        raise
    else:
        run.counts[name + "_completed"] += 1
    finally:
        run.durations[name + "_seconds"] += round(time.monotonic() - start, 3)
        run.save()


def latest(root, *, file=None, limit=20):
    result = []
    for path in (Path(root) / "telemetry").glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if file is None or data["metadata"].get("file") == Path(file).name:
                result.append({**data, "path": str(path)})
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(result, key=lambda item: item["started_at"], reverse=True)[:limit]
