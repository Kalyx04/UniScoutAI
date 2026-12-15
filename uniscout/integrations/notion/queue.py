"""Queue research records for automatic or approval-based Notion sync."""
import json
from uniscout.core.agentic_db import connect_agentic


def enqueue_result(task_id, record_key, payload, verified, auto_sync_verified=True):
    status = "ready" if verified and auto_sync_verified else "pending_approval"
    con = connect_agentic()
    old = con.execute(
        "SELECT payload_json,status FROM notion_sync_queue "
        "WHERE record_type='programme' AND record_key=?", (record_key,)).fetchone()
    if old:
        def missing(p):
            return len(p.get("record", {}).get("missing_fields", []))
        # Keep the more complete record, and never re-push a synced page.
        if old["status"] == "synced" or missing(payload) > missing(json.loads(old["payload_json"])):
            con.close()
            return old["status"]
    con.execute("""
        INSERT INTO notion_sync_queue(task_id,record_type,record_key,payload_json,status)
        VALUES(?, 'programme', ?, ?, ?)
        ON CONFLICT(record_type,record_key) DO UPDATE SET
          task_id=excluded.task_id,
          payload_json=excluded.payload_json,status=excluded.status,
          updated_at=CURRENT_TIMESTAMP
    """, (task_id, record_key, json.dumps(payload, ensure_ascii=False), status))
    con.commit()
    con.close()
    return status
