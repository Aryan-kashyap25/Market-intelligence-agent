import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

DATA_DIR = Path(os.getenv("SIGNAL_DATA_DIR") or Path(__file__).resolve().parents[1] / ".signal")
CACHE_SECONDS = 24 * 60 * 60


@contextmanager
def database():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DATA_DIR / "research.sqlite3", timeout=10)) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY, cache_key TEXT, created REAL NOT NULL, payload TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS report_cache ON reports (cache_key, created DESC);
            CREATE TABLE IF NOT EXISTS watches (
                id TEXT PRIMARY KEY, report_id TEXT NOT NULL, hours INTEGER NOT NULL,
                next_run REAL NOT NULL, last_run REAL, summary TEXT NOT NULL DEFAULT '',
                failure TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS pending_jobs (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
        """)
        yield db


def save_local_report(report, cache_key=None):
    with database() as db:
        db.execute(
            "INSERT OR REPLACE INTO reports VALUES (?, ?, ?, ?)",
            (report["id"], cache_key, time.time(), json.dumps(report)),
        )


def local_report(report_id):
    with database() as db:
        row = db.execute("SELECT payload FROM reports WHERE id = ?", (report_id,)).fetchone()
    return json.loads(row[0]) if row else None


def local_reports():
    with database() as db:
        rows = db.execute("SELECT payload FROM reports ORDER BY created DESC").fetchall()
    return [json.loads(row[0]) for row in rows]


def cached_report(key):
    with database() as db:
        row = db.execute(
            "SELECT payload FROM reports WHERE cache_key = ? AND created >= ? ORDER BY created DESC LIMIT 1",
            (key, time.time() - CACHE_SECONDS),
        ).fetchone()
    return json.loads(row[0]) if row else None


def save_pending(job_id, snapshot):
    with database() as db:
        db.execute("INSERT OR REPLACE INTO pending_jobs VALUES (?, ?)", (job_id, json.dumps(snapshot)))


def load_pending(job_id):
    with database() as db:
        row = db.execute("SELECT payload FROM pending_jobs WHERE id = ?", (job_id,)).fetchone()
    return json.loads(row[0]) if row else None


def clear_pending(job_id):
    with database() as db:
        db.execute("DELETE FROM pending_jobs WHERE id = ?", (job_id,))


def add_watch(watch_id, report_id, hours):
    with database() as db:
        db.execute("INSERT INTO watches (id, report_id, hours, next_run) VALUES (?, ?, ?, ?)",
                   (watch_id, report_id, hours, time.time() + hours * 3600))


def list_watches():
    with database() as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM watches ORDER BY next_run")]


def delete_watch(watch_id):
    with database() as db:
        return db.execute("DELETE FROM watches WHERE id = ?", (watch_id,)).rowcount > 0


def claim_watch():
    now = time.time()
    with database() as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            """UPDATE watches SET next_run = ?
               WHERE id = (SELECT id FROM watches WHERE next_run <= ? ORDER BY next_run LIMIT 1)
               RETURNING *""", (now + 900, now),
        ).fetchone()
    return dict(row) if row else None


def finish_watch(watch, report_id, summary, failure=""):
    now = time.time()
    with database() as db:
        db.execute(
            "UPDATE watches SET report_id=?, next_run=?, last_run=?, summary=?, failure=? WHERE id=?",
            (report_id, now + watch["hours"] * 3600, now, summary, failure, watch["id"]),
        )
