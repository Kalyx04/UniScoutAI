"""Research Pipeline page: launch Stage A/B/C jobs and watch them live."""
import json
import os

import pandas as pd
import streamlit as st

from uniscout.core.agentic_db import connect_agentic
from uniscout.core.settings import load_agentic_settings
from uniscout.llm.nvidia_client import NvidiaClient
from uniscout.pipeline import directory, jobs
from uniscout.pipeline.jobs import STAGE_NAMES
from uniscout.integrations.notion import setup as notion_setup
from uniscout.pipeline.notion_stage import push_ready

ICONS = {"pending": "⚪", "running": "🔵", "done": "✅", "skipped": "➖",
         "failed": "❌"}
DEFAULT_INSTRUCTIONS = (
    "Extract every detail about this Master's programme for Fall 2027: "
    "fees, duration, language, eligibility, deadlines, required documents, "
    "scholarships, contacts and the application URL."
)


@st.cache_data(ttl=60)
def _llm_health():
    cfg = load_agentic_settings().get("llm", {})
    return NvidiaClient(cfg.get("base_url"), cfg.get("model")).health()


def _notion_status():
    return notion_setup.check(load_agentic_settings())


def render():
    st.title("Research Pipeline")
    st.caption("Pick a country: **D** crawls the web into the local database and "
               "queues programme URLs → **A** extracts them → **B** enriches "
               "(admissions, fees, deadlines) → **C** saves to Notion. "
               "Jobs run in the background.")
    health = _llm_health()
    c1, c2 = st.columns(2)
    c1.metric("NVIDIA Nemotron", "Online" if health.get("ok") else "Offline")
    nstat = _notion_status()
    c2.metric("Notion", "Ready" if nstat["database_ok"] else "Setup needed")
    if not health.get("ok"):
        st.warning("NVIDIA API unreachable: check NVIDIA_KEY in .env.")

    run_tab, live_tab, queue_tab, results_tab, notion_tab = st.tabs(
        ["▶ Run", "📡 Live monitor", "🔗 URL queue", "📋 Results", "🗂 Notion"])
    with run_tab:
        _run_tab()
    with live_tab:
        _live_tab()
    with queue_tab:
        _queue_tab()
    with results_tab:
        _results_tab()
    with notion_tab:
        _notion_tab()


def _directory_form(country):
    st.caption("Lists **every** university in the country (from the ROR registry), scans each "
               "website for computing courses and puts all of them in the Notion database "
               "*UniScout Universities*. A few hundred universities take roughly 20-60 minutes; rows appear in Notion as they finish.")
    known = directory.rows(country)
    m = st.columns(3)
    m[0].metric("Universities listed", len(known))
    m[1].metric("Scanned", sum(bool(u["status"]) for u in known))
    m[2].metric("Master's found", sum(u["status"] == directory.MASTER_FOUND for u in known))
    with st.form("directory_form"):
        o1, o2, o3 = st.columns(3)
        limit = o1.number_input("Limit universities (0 = all)", 0, 2000, 0)
        pages = o2.number_input("Pages per university", 3, 60, 20)
        parallel = o3.number_input("Universities at a time", 1, 30, 16)
        rescan = st.checkbox("Scan again universities that were already scanned", False)
        to_notion = st.checkbox("Save to Notion", True)
        go = st.form_submit_button(f"Find all universities in {country}", type="primary")
    if go:
        opts = {"mode": "directory", "max_universities": int(limit),
                "pages_per_university": int(pages), "parallel": int(parallel),
                "delay": 1.0, "rescan": rescan}
        job_id = jobs.create_job([], country, "", ["D", "A"] + (["C"] if to_notion else []), opts)
        jobs.start_worker(job_id)
        st.session_state["job_id"] = job_id
        st.success(f"Job #{job_id} started for {country}. Open the Live monitor tab.")
    if known:
        st.dataframe(pd.DataFrame([{
            "name": u["name"], "city": u["city"], "result": u["status"] or "not scanned",
            "programmes": len(u["programmes"]), "website": u["website"]} for u in known]),
            width="stretch", hide_index=True)


def _run_tab():
    country = st.selectbox("Country", ["Poland", "Netherlands", "France",
                                       "United Kingdom"], key="run_country")
    mode = st.radio("What to run", ["University directory", "Deep programme research"],
                    horizontal=True)
    if mode == "University directory":
        _directory_form(country)
        return
    con = connect_agentic()
    q = {r["status"]: r["n"] for r in con.execute(
        "SELECT status, COUNT(*) n FROM url_queue WHERE country=? GROUP BY status", (country,))}
    pages = con.execute("SELECT COUNT(*) FROM pages WHERE country=?", (country,)).fetchone()[0]
    unis = con.execute("SELECT COUNT(*) FROM universities WHERE country=?", (country,)).fetchone()[0]
    con.close()
    m = st.columns(4)
    m[0].metric("Stored pages", pages)
    m[1].metric("Universities known", unis)
    m[2].metric("Queued URLs", q.get("selected", 0))
    m[3].metric("Researched", q.get("done", 0))

    with st.form("pipeline_form"):
        st.markdown("**Stages**")
        do_d = st.checkbox("D · Discover: crawl the web, store in local DB, queue programme URLs", True)
        do_b = st.checkbox("B · Enrich: follow admissions / fees / deadline links", True)
        do_c = st.checkbox("C · Save to Notion", True)
        st.caption("Stage A (extract) always runs on URLs taken from the local queue.")
        o1, o2, o3 = st.columns(3)
        max_prog = o1.number_input("Programmes to research", 1, 100, 5)
        max_uni = o2.number_input("Universities to crawl", 1, 50, 6)
        pages_uni = o3.number_input("Pages per university", 5, 200, 25)
        o4, o5, o6 = st.columns(3)
        portal_pages = o4.number_input("Pages per portal", 5, 200, 30)
        min_score = o5.slider("Min. triage score (0-10)", 0, 10, 5)
        delay = o6.number_input("Crawl delay (s)", 0.5, 30.0, 2.0, 0.5)
        instructions = st.text_area("Instructions", DEFAULT_INSTRUCTIONS)
        extra = st.text_area("Extra URLs to include (optional, one per line)", height=80)
        go = st.form_submit_button(f"Start pipeline for {country}", type="primary")
    if go:
        urls = [u.strip() for u in extra.splitlines() if u.strip()]
        if any(not u.startswith(("http://", "https://")) for u in urls):
            st.error("Extra URLs must start with http:// or https://")
            return
        if not do_d and not q.get("selected", 0) and not urls:
            st.error("The queue for this country is empty. Enable Stage D or add URLs.")
            return
        stages = ["A"] + (["D"] if do_d else []) + (["B"] if do_b else []) + (["C"] if do_c else [])
        opts = {"max_programmes": int(max_prog), "max_universities": int(max_uni),
                "pages_per_university": int(pages_uni), "portal_pages": int(portal_pages),
                "min_score": min_score, "delay": delay}
        job_id = jobs.create_job(urls, country, instructions, stages, opts)
        jobs.start_worker(job_id)
        st.session_state["job_id"] = job_id
        st.success(f"Job #{job_id} started for {country}. Open the Live monitor tab.")


def _queue_tab():
    country = st.selectbox("Country", ["Poland", "Netherlands", "France",
                                       "United Kingdom"], key="queue_country")
    con = connect_agentic()
    rows = con.execute("SELECT id,status,score,title,url,reason,task_id FROM url_queue "
                       "WHERE country=? ORDER BY status, score DESC LIMIT 500", (country,)).fetchall()
    if not rows:
        st.info("Nothing queued yet. Run Stage D for this country.")
        con.close()
        return
    st.dataframe(pd.DataFrame([dict(r) for r in rows]), width="stretch", hide_index=True)
    ids = [r["id"] for r in rows if r["status"] in ("rejected", "failed", "done")]
    pick = st.multiselect("Re-queue URLs (ids)", ids)
    if pick and st.button("Re-queue selected"):
        con.executemany("UPDATE url_queue SET status='selected' WHERE id=?", [(i,) for i in pick])
        con.commit()
        st.rerun()
    con.close()


def _live_tab():
    recent = jobs.list_jobs()
    if not recent:
        st.info("No jobs yet. Start one in the Run tab.")
        return
    ids = [j["id"] for j in recent]
    default = st.session_state.get("job_id", ids[0])
    job_id = st.selectbox(
        "Job", ids, index=ids.index(default) if default in ids else 0,
        format_func=lambda i: next(
            f"#{j['id']} · {j['country']} · {j['status']} · {j['created_at']}"
            for j in recent if j["id"] == i))
    job = jobs.get_job(job_id)
    active = job["status"] in ("queued", "running")

    @st.fragment(run_every=2 if active else None)
    def monitor():
        job = jobs.get_job(job_id)
        cols = st.columns(len(STAGE_NAMES))
        for col, (key, name) in zip(cols, STAGE_NAMES.items()):
            state = job["stages"].get(key, "pending")
            if job["status"] == "cancelled" and state == "running":
                state = "failed"
            col.metric(f"Stage {key} · {name}", f"{ICONS.get(state, '')} {state}")
        total = max(job["items_total"] or 0, 1)
        st.progress(min((job["items_done"] or 0) / total, 1.0),
                    text=f"Stage {job['current_stage'] or '-'}: "
                         f"{job['items_done'] or 0}/{job['items_total'] or 0}")
        st.write(f"**Status:** {job['status']}  \n**Now:** {job['current_step'] or '-'}")
        if job["error"]:
            st.error(job["error"])
        if job["status"] in ("queued", "running") and st.button(
                "Cancel job", key=f"cancel_{job_id}"):
            jobs.request_cancel(job_id)
            st.info("Cancel requested; stops after the current page.")
        ev = jobs.events(job_id)
        if ev:
            st.dataframe(pd.DataFrame(ev), width="stretch", hide_index=True,
                         height=320)
        if active and job["status"] not in ("queued", "running"):
            st.rerun()

    monitor()


def _results_tab():
    con = connect_agentic()
    rows = con.execute(
        "SELECT task_id,job_id,country,source_url,overall_status,updated_at,record_json "
        "FROM programme_records ORDER BY updated_at DESC").fetchall()
    if not rows:
        st.info("No merged programme records yet.")
        con.close()
        return
    st.dataframe(pd.DataFrame([{
        "task": r["task_id"], "job": r["job_id"], "country": r["country"],
        "programme": json.loads(r["record_json"])["fields"]["programme_name"]["value"],
        "status": r["overall_status"], "url": r["source_url"]} for r in rows]),
        width="stretch", hide_index=True)
    pick = st.selectbox("Inspect record (task id)", [r["task_id"] for r in rows])
    rec = json.loads(next(r for r in rows if r["task_id"] == pick)["record_json"])
    st.write("**Sources:**", ", ".join(rec["sources"]))
    st.dataframe(pd.DataFrame([{
        "field": k, "value": v.get("value"), "state": v["state"],
        "confidence": v.get("confidence"), "source": v.get("source_url"),
        "quote": v.get("quote")} for k, v in rec["fields"].items()]),
        width="stretch", hide_index=True)
    con.close()


def _notion_tab():
    settings = load_agentic_settings()
    st.subheader("Connection")
    if st.button("Re-check Notion"):
        pass
    status = notion_setup.check(settings)
    (st.success if status["database_ok"] else st.warning)(status["message"])
    st.write({"integration": status["integration"], "database_set": status["database_set"],
              "title_property": status["title_property"],
              "properties": status["properties"]})
    if status["key_ok"] and not status["database_ok"]:
        st.markdown("**Create the database**: pick a page already shared with the "
                    "integration; a *UniScout Programmes* database is created inside it.")
        pages = notion_setup.list_pages(settings)
        choice = st.selectbox("Parent page", pages, format_func=lambda p: p["title"])
        if st.button("Create database in Notion", type="primary"):
            try:
                new_id = notion_setup.create_database(settings, choice["id"])
                st.success(f"Database created and saved to .env: {new_id}")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not create database: {exc}")
    st.divider()
    st.subheader("Sync queue")
    con = connect_agentic()
    rows = con.execute("SELECT id,record_key,status,notion_page_id,last_error,updated_at "
                       "FROM notion_sync_queue ORDER BY id DESC").fetchall()
    if not rows:
        st.info("The Notion queue is empty.")
        con.close()
        return
    st.dataframe(pd.DataFrame([dict(r) for r in rows]), width="stretch",
                 hide_index=True)
    pending = [r["id"] for r in rows if r["status"] in ("pending_approval", "failed")]
    chosen = st.multiselect("Approve records for sync", pending)
    if chosen and st.button("Approve selected"):
        con.executemany("UPDATE notion_sync_queue SET status='approved' WHERE id=?",
                        [(i,) for i in chosen])
        con.commit()
        st.rerun()
    if st.button("Re-create all synced pages in the new table format"):
        lines = []
        push_ready(load_agentic_settings(), lambda m, lvl="info": lines.append(f"{lvl}: {m}"),
                   resync=True)
        st.code("\n".join(lines) or "Nothing to push.")
    if st.button("Push ready / approved records to Notion now", type="primary"):
        lines = []
        push_ready(load_agentic_settings(), lambda m, lvl="info": lines.append(f"{lvl}: {m}"))
        st.code("\n".join(lines) or "Nothing to push.")
    con.close()
