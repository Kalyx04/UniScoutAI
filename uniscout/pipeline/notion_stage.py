"""Stage C: queue merged records and push them to Notion when configured."""
import json
import os

from uniscout.core.agentic_db import connect_agentic
from uniscout.integrations.notion import setup as notion_setup
from uniscout.integrations.notion.queue import enqueue_result
from uniscout.pipeline.links import clean_url


def _cell(text, color=None, link=None, bold=False):
    obj = {"type": "text", "text": {"content": (text or "")[:1900]}}
    if link:
        obj["text"]["link"] = {"url": link}
    ann = {}
    if color:
        ann["color"] = color
    if bold:
        ann["bold"] = True
    if ann:
        obj["annotations"] = ann
    return [obj]


STATE_COLOR = {"verified": "green_background", "needs_review": "yellow_background"}


def _table(headers, rows):
    def row(cells):
        return {"object": "block", "type": "table_row", "table_row": {"cells": cells}}
    return {"object": "block", "type": "table", "table": {
        "table_width": len(headers), "has_column_header": True, "has_row_header": True,
        "children": [row([_cell(h, bold=True) for h in headers])] + [row(r) for r in rows[:95]],
    }}


def _heading(text):
    return {"object": "block", "type": "heading_2", "heading_2": {"rich_text": _cell(text)}}


def build_page(record, country):
    f = record["fields"]
    name = (f["programme_name"]["value"] or "Untitled programme")
    inst = f["institution_name"]["value"] or ""
    title = f"{name} - {inst}".strip(" -")
    found = [(k, v) for k, v in f.items() if v["state"] != "not_found"]
    missing = [k for k, v in f.items() if v["state"] == "not_found"]
    rows = []
    for key, info in found:
        src = info.get("source_url") or ""
        rows.append([
            _cell(key.replace("_", " ").title(), bold=True),
            _cell(info["value"]),
            _cell(info["state"].replace("_", " "), STATE_COLOR.get(info["state"])),
            _cell(f"{round((info.get('confidence') or 0) * 100)}%"),
            _cell((info.get("quote") or "")[:300]),
            _cell("link" if src else "", link=src or None),
        ])
    blocks = [
        {"object": "block", "type": "callout", "callout": {
            "rich_text": _cell(
                f"{country or ''} · overall {record['overall_status'].replace('_', ' ')} · "
                f"{len(found)} fields found, {len(missing)} missing"),
            "icon": {"type": "emoji", "emoji": "🎓"}}},
        _heading("Programme details"),
        _table(["Field", "Value", "Status", "Confidence", "Evidence quote", "Source"], rows),
    ]
    if missing:
        blocks.append({"object": "block", "type": "paragraph", "paragraph": {
            "rich_text": _cell("Not found: " + ", ".join(m.replace("_", " ") for m in missing))}})
    blocks.append(_heading("Sources checked"))
    for s in record["sources"][:30]:
        blocks.append({"object": "block", "type": "bulleted_list_item",
                       "bulleted_list_item": {"rich_text": _cell(s, link=s)}})
    return title, blocks


def record_key(record, page_url):
    """One key per programme: name + university, else the programme page."""
    f = record["fields"]
    name, inst = (" ".join((f[k]["value"] or "").lower().split())
                  for k in ("programme_name", "institution_name"))
    if name and inst:
        return f"{inst}|{name}"
    return clean_url(page_url).rstrip("/")


def run_stage_c(task_id, record, country, settings, log):
    notion = settings.get("notion", {})
    con = connect_agentic()
    row = con.execute("SELECT source_url FROM programme_records WHERE task_id=?",
                      (task_id,)).fetchone()
    con.close()
    key = record_key(record, (row and row["source_url"]) or f"task-{task_id}")
    status = enqueue_result(
        task_id, key, {"record": record, "country": country},
        verified=record["overall_status"] == "verified",
        auto_sync_verified=bool(notion.get("auto_sync_verified", True)),
    )
    log(f"Queued task {task_id} for Notion as '{status}'.")
    if not notion.get("enabled"):
        log("Notion sync disabled in config/agentic.yaml; record stays queued.", "warn")
        return status
    return push_ready(settings, log)


def push_ready(settings, log=print, include_pending=False, resync=False):
    status = notion_setup.check(settings)
    if status["database_ok"]:
        status = notion_setup.ensure_schema(settings)  # adds table columns
    if not status["database_ok"]:
        log(status["message"], "warn")
        return "not_configured"
    client = notion_setup.get_client(settings)
    db_id = notion_setup.database_id(settings)
    schema = status["properties"]
    statuses = ("ready", "approved") + (("pending_approval",) if include_pending else ()) \
        + (("synced",) if resync else ())
    con = connect_agentic()
    rows = con.execute(
        f"SELECT * FROM notion_sync_queue WHERE status IN ({','.join('?' * len(statuses))})",
        statuses).fetchall()
    pushed = 0
    for row in rows:
        payload = json.loads(row["payload_json"])
        title, blocks = build_page(payload["record"], payload.get("country"))
        try:
            if resync and row["notion_page_id"]:
                try:
                    client.archive_page(row["notion_page_id"])
                except Exception:
                    pass
            props = notion_setup.build_properties(
                payload["record"], payload.get("country"), schema)
            page = client.create_page(db_id, props, children=blocks)
            con.execute("UPDATE notion_sync_queue SET status='synced',notion_page_id=?,"
                        "last_error=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                        (page.get("id"), row["id"]))
            pushed += 1
            log(f"Pushed to Notion: {title}")
        except Exception as exc:
            detail = getattr(getattr(exc, "response", None), "text", "") or str(exc)
            con.execute("UPDATE notion_sync_queue SET status='failed',last_error=?,"
                        "updated_at=CURRENT_TIMESTAMP WHERE id=?", (detail[:1000], row["id"]))
            log(f"Notion push failed for '{title}': {detail[:300]}", "error")
    con.commit()
    con.close()
    return f"pushed_{pushed}"
