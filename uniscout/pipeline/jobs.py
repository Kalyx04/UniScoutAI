"""Job bookkeeping shared by the runner (worker process) and the dashboard."""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from uniscout.core.agentic_db import connect_agentic

ROOT = Path(__file__).resolve().parents[2]
STAGE_NAMES = {
    "D": "Discover",
    "A": "Extract",
    "B": "Enrich",
    "C": "Notion uplink",
}
STALE_AFTER_SECONDS = 15 * 60


def _con():
    con = connect_agentic()
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA busy_timeout=30000")
    except Exception:
        pass
    return con


def create_job(urls, country, instructions, stages, options=None):
    stage_state = {s: ("pending" if s in stages else "skipped")
                   for s in STAGE_NAMES}
    con = _con()
    cur = con.execute(
        "INSERT INTO pipeline_jobs(country,instructions,urls_json,stages_json,"
        "items_total,options_json) VALUES(?,?,?,?,?,?)",
        (country, instructions, json.dumps(urls), json.dumps(stage_state), len(urls),
         json.dumps(options or {})),
    )
    con.commit()
    job_id = cur.lastrowid
    con.close()
    return job_id


def start_worker(job_id):
    """Launch the runner as a separate process so the dashboard never blocks."""
    log_dir = ROOT / "data" / "jobs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log = open(log_dir / f"job_{job_id}.log", "ab")
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(
        [sys.executable, "-m", "uniscout.pipeline.runner", str(job_id)],
        cwd=str(ROOT), env={**os.environ, "PYTHONIOENCODING": "utf-8"}, stdout=log, stderr=subprocess.STDOUT,
        creationflags=flags,
    )
    update(job_id, pid=proc.pid)
    return proc.pid


def update(job_id, **fields):
    """Set job fields; with none given it only refreshes the heartbeat."""
    cols = "".join(f"{k}=?, " for k in fields)
    con = _con()
    con.execute(
        f"UPDATE pipeline_jobs SET {cols}updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (*fields.values(), job_id),
    )
    con.commit()
    con.close()


def set_stage(job_id, stage, state, step=None, total=None, done=None):
    con = _con()
    row = con.execute("SELECT stages_json FROM pipeline_jobs WHERE id=?", (job_id,)).fetchone()
    stages = json.loads(row["stages_json"])
    stages[stage] = state
    con.close()
    fields = {"stages_json": json.dumps(stages)}
    if state == "running":
        fields["current_stage"] = stage
    if step is not None:
        fields["current_step"] = step
    if total is not None:
        fields["items_total"] = total
    if done is not None:
        fields["items_done"] = done
    update(job_id, **fields)


def log(job_id, stage, message, level="info"):
    con = _con()
    con.execute(
        "INSERT INTO job_events(job_id,stage,level,message) VALUES(?,?,?,?)",
        (job_id, stage, level, str(message)[:2000]),
    )
    con.commit()
    con.close()
    update(job_id)  # heartbeat


def cancel_requested(job_id):
    con = _con()
    row = con.execute("SELECT cancel_requested FROM pipeline_jobs WHERE id=?", (job_id,)).fetchone()
    con.close()
    return bool(row and row["cancel_requested"])


def request_cancel(job_id):
    update(job_id, cancel_requested=1)


def _age_seconds(ts):
    try:
        then = datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return 0
    return (datetime.now(timezone.utc) - then).total_seconds()


def get_job(job_id):
    con = _con()
    row = con.execute("SELECT * FROM pipeline_jobs WHERE id=?", (job_id,)).fetchone()
    con.close()
    if not row:
        return None
    job = dict(row)
    if job["status"] in ("queued", "running") and _age_seconds(job["updated_at"]) > STALE_AFTER_SECONDS:
        update(job_id, status="failed", error="Worker stopped responding.",
               finished_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))
        job["status"], job["error"] = "failed", "Worker stopped responding."
    job["stages"] = json.loads(job["stages_json"])
    job["urls"] = json.loads(job["urls_json"])
    job["options"] = json.loads(job.get("options_json") or "{}")
    return job


def list_jobs(limit=15):
    con = _con()
    rows = con.execute(
        "SELECT id,country,status,current_stage,created_at FROM pipeline_jobs "
        "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    con.close()
    return [dict(r) for r in rows]


def events(job_id, limit=200):
    con = _con()
    rows = con.execute(
        "SELECT ts,stage,level,message FROM job_events WHERE job_id=? "
        "ORDER BY id DESC LIMIT ?", (job_id, limit)).fetchall()
    con.close()
    return [dict(r) for r in rows]
