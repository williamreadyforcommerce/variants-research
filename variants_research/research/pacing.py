"""Un turno de navegación por host, compartido entre ejecuciones locales."""
import logging
import sqlite3
import time
from contextlib import closing
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from ..catalog import DEMO, digest

MIN_GAP = 10
REST = (30, 120, 300)  # espera tras uno, dos y tres o más fallos seguidos del sitio

logger = logging.getLogger(__name__)


def retry_seconds(value):
    if not value:
        return 0
    try:
        return int(value) if value.isdigit() else max(0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError, OverflowError):
        return 0


def _rest(status, failures, seconds):
    """Descanso que necesita el sitio: más largo si falla y proporcional si responde despacio."""
    if status == "temporary":
        return REST[min(failures, len(REST)) - 1]
    return 2 * seconds


def paced(url, gap, visit, folder=DEMO.parent / "runs" / "cache" / "pacing"):
    host = urlsplit(url).hostname.rstrip(".").lower()
    folder.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(folder / (digest(host) + ".db"), timeout=900)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS timing(last REAL, until REAL)")
        if len(db.execute("PRAGMA table_info(timing)").fetchall()) == 2:
            db.execute("ALTER TABLE timing ADD COLUMN rest REAL DEFAULT 0")
            db.execute("ALTER TABLE timing ADD COLUMN failures INTEGER DEFAULT 0")
        last, until, rest, failures = db.execute("SELECT last,until,rest,failures FROM timing").fetchone() or (0, 0, 0, 0)
        now = time.time()
        if until > now:
            return {"status": "cooldown", "until": until}
        wait = max(0, last + max(MIN_GAP, gap, rest) - now)
        if failures and wait:
            logger.warning("La web no respondió. Se espera %d s antes de continuar.", round(wait))
        time.sleep(wait)
        start = time.time()
        result = visit()
        end = time.time()
        hold = retry_seconds(result.pop("retry_after", None))
        if result["status"] in ("blocked", "challenge"):
            hold = max(hold, 86400)
        if hold:
            result["until"] = end + hold
        db.execute("DELETE FROM timing")
        failures = failures + 1 if result["status"] == "temporary" else 0
        db.execute("INSERT INTO timing VALUES (?,?,?,?)",
                   (end, end + hold, _rest(result["status"], failures, end - start), failures))
        return dict(result, started=start, finished=end)
