import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import List, Optional

from blender_runner import BASE_DIR

DB_PATH = BASE_DIR / "data" / "storyverse.db"
_LOCK = threading.Lock()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    result_json TEXT,
                    stage TEXT DEFAULT 'queued',
                    job_type TEXT DEFAULT 'render_scene',
                    payload_json TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )
            # Safe schema migration for existing DBs
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}
            if "stage" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN stage TEXT DEFAULT 'queued'")
            if "job_type" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN job_type TEXT DEFAULT 'render_scene'")
            if "payload_json" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN payload_json TEXT")

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS characters (
                    character_id TEXT PRIMARY KEY,
                    profile_json TEXT NOT NULL,
                    updated_at REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS movies (
                    movie_filename TEXT PRIMARY KEY,
                    metadata_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.commit()
        finally:
            conn.close()


def upsert_job(job: dict):
    now = time.time()
    result_json = json.dumps(job.get("result")) if job.get("result") is not None else None
    payload_json = json.dumps(job.get("payload")) if job.get("payload") is not None else None
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO jobs (job_id, status, progress, message, result_json, stage, job_type, payload_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    status=excluded.status,
                    progress=excluded.progress,
                    message=excluded.message,
                    result_json=excluded.result_json,
                    stage=excluded.stage,
                    job_type=COALESCE(excluded.job_type, jobs.job_type),
                    payload_json=COALESCE(excluded.payload_json, jobs.payload_json),
                    updated_at=excluded.updated_at
                """,
                (
                    job["job_id"],
                    job["status"],
                    int(job["progress"]),
                    str(job["message"]),
                    result_json,
                    job.get("stage", job["status"]),
                    job.get("job_type", "render_scene"),
                    payload_json,
                    now,
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()


def _row_to_job(row) -> dict:
    return {
        "job_id": row["job_id"],
        "status": row["status"],
        "progress": row["progress"],
        "message": row["message"],
        "stage": row["stage"] or row["status"],
        "job_type": row["job_type"] or "render_scene",
        "result": json.loads(row["result_json"]) if row["result_json"] else None,
        "payload": json.loads(row["payload_json"]) if row["payload_json"] else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_job_record(job_id: str) -> Optional[dict]:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            return _row_to_job(row) if row else None
        finally:
            conn.close()


def list_jobs(limit: int = 40) -> List[dict]:
    with _LOCK:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [_row_to_job(r) for r in rows]
        finally:
            conn.close()


def is_job_cancelled(job_id: str) -> bool:
    rec = get_job_record(job_id)
    return bool(rec and rec.get("status") == "cancelled")


def cancel_job_record(job_id: str) -> Optional[dict]:
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            if row["status"] in ("completed", "failed", "cancelled"):
                return _row_to_job(row)
            conn.execute(
                "UPDATE jobs SET status='cancelled', stage='cancelled', message='Cancelled by user', updated_at=? WHERE job_id=?",
                (time.time(), job_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            return _row_to_job(updated)
        finally:
            conn.close()


def upsert_character_record(profile: dict):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO characters (character_id, profile_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(character_id) DO UPDATE SET
                    profile_json=excluded.profile_json,
                    updated_at=excluded.updated_at
                """,
                (profile["character_id"], json.dumps(profile), time.time()),
            )
            conn.commit()
        finally:
            conn.close()


def upsert_movie_record(meta: dict):
    with _LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO movies (movie_filename, metadata_json, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(movie_filename) DO UPDATE SET
                    metadata_json=excluded.metadata_json
                """,
                (meta["movie_filename"], json.dumps(meta), time.time()),
            )
            conn.commit()
        finally:
            conn.close()
