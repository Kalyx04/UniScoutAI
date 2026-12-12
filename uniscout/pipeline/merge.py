"""Merge evidence from all pages of a task into one programme record."""
import json

from uniscout.agents.prompts import SCALAR_FIELDS
from uniscout.core.agentic_db import connect_agentic
from uniscout.validation.evidence import CORE_FIELDS, STATE_RANK


def merge_task(task_id, job_id=None, country=None):
    con = connect_agentic()
    rows = con.execute(
        "SELECT * FROM research_evidence WHERE task_id=? ORDER BY id", (task_id,)
    ).fetchall()
    task = con.execute("SELECT target_url,target_country FROM agent_tasks WHERE id=?",
                       (task_id,)).fetchone()
    best = {}
    for r in rows:
        key = (STATE_RANK.get(r["verification_status"], 1), r["confidence"] or 0)
        cur = best.get(r["field_name"])
        if cur is None or key > cur[0]:
            best[r["field_name"]] = (key, r)
    fields = {}
    for name in SCALAR_FIELDS:
        if name in best:
            r = best[name][1]
            fields[name] = {
                "value": r["field_value"], "state": r["verification_status"],
                "confidence": r["confidence"], "quote": r["evidence_quote"],
                "source_url": r["source_url"],
            }
        else:
            fields[name] = {"value": None, "state": "not_found"}
    found = [f["state"] for f in fields.values() if f["state"] != "not_found"]
    core_ok = all(fields[c]["state"] == "verified" for c in CORE_FIELDS)
    status = "verified" if core_ok and found and all(s == "verified" for s in found) \
        else "needs_review"
    record = {
        "fields": fields,
        "sources": sorted({r["source_url"] for r in rows}),
        "missing_fields": [n for n, f in fields.items() if f["state"] == "not_found"],
        "overall_status": status,
    }
    con.execute(
        """INSERT INTO programme_records(task_id,job_id,source_url,country,record_json,overall_status)
           VALUES(?,?,?,?,?,?)
           ON CONFLICT(task_id) DO UPDATE SET record_json=excluded.record_json,
             overall_status=excluded.overall_status, updated_at=CURRENT_TIMESTAMP""",
        (task_id, job_id, task["target_url"] if task else None,
         country or (task["target_country"] if task else None),
         json.dumps(record, ensure_ascii=False), status),
    )
    con.commit()
    con.close()
    return record
