"""Un turno de navegación por host, compartido entre ejecuciones locales."""
import sqlite3
import time
from contextlib import closing
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from ..catalog import DEMO, digest

MIN_GAP = 6


def retry_seconds(value):
    if not value:
        return 0
    try:
        return int(value) if value.isdigit() else max(0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError, OverflowError):
        return 0


def paced(url, gap, visit, folder=DEMO.parent / "runs" / "cache" / "pacing"):
    host = urlsplit(url).hostname.rstrip(".").lower()
    folder.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(folder / (digest(host) + ".db"), timeout=60)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS timing(last REAL, until REAL)")
        last, until = db.execute("SELECT last,until FROM timing").fetchone() or (0, 0)
        now = time.time()
        if until > now:
            return {"status": "cooldown", "until": until}
        time.sleep(max(0, last + max(MIN_GAP, gap) - now))
        start = time.time()
        result = visit()
        end = time.time()
        hold = retry_seconds(result.pop("retry_after", None))
        if result["status"] in ("blocked", "challenge"):
            hold = max(hold, 86400)
        if hold:
            result["until"] = end + hold
        db.execute("DELETE FROM timing")
        db.execute("INSERT INTO timing VALUES (?,?)", (end, end + hold))
        return dict(result, started=start, finished=end)
