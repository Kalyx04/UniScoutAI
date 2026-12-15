"""Worker process: runs Stage A (extract), B (enrich), C (Notion) for a job.

Usage: python -m uniscout.pipeline.runner JOB_ID
"""
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from uniscout.core.settings import load_agentic_settings
from uniscout.integrations.notion.universities import UniversityTable
from uniscout.pipeline import directory, discover, jobs
from uniscout.pipeline.links import select_links
from uniscout.pipeline.merge import merge_task
from uniscout.pipeline.notion_stage import run_stage_c
from uniscout.services.agentic_service import AgenticResearchService
from uniscout.core.agentic_db import connect_agentic

ENRICH_INSTRUCTIONS = (
    "This is a supporting page (admissions, fees, deadlines, requirements, "
    "scholarships or application page) for the programme '{name}' at '{inst}'. "
    "Extract every detail you can find about that programme or about "
    "international Master's applicants at this university: tuition fees and "
    "currency, application deadlines and intakes, entry requirements, "
    "English-language test scores, required documents, scholarships, "
    "contact details and the application URL."
)


class Cancelled(Exception):
    pass


def _check(job_id):
    if jobs.cancel_requested(job_id):
        raise Cancelled()


def run_directory(job_id, job):
    """List every university in the country, scan each, send all to Notion."""
    country, opts, stages = job["country"], job["options"], job["stages"]
    jobs.update(job_id, status="running")
    stop = threading.Event()
    pool = None
    try:
        jobs.set_stage(job_id, "D", "running", f"Listing universities in {country}", 1, 0)
        listing = directory.fetch_directory(country, lambda m: jobs.log(job_id, "D", m))
        _check(job_id)
        directory.save_listing(listing)
        everything = directory.rows(country)
        limit = int(opts.get("max_universities", 0))
        if limit:
            everything = everything[:limit]
        jobs.log(job_id, "D", f"{len(listing)} universities listed for {country}; "
                              f"{len(everything)} in this run.")
        jobs.set_stage(job_id, "D", "done", done=1)

        table = None
        if stages.get("C") != "skipped":
            try:
                table = UniversityTable(load_agentic_settings())
                jobs.set_stage(job_id, "C", "running")
            except Exception as exc:
                jobs.set_stage(job_id, "C", "failed")
                jobs.log(job_id, "C", f"Notion unavailable, saving locally only: {exc}", "error")

        counts, sent, errors = {}, 0, 0

        def publish(uni):
            nonlocal sent, errors
            if not table:
                return
            try:
                directory.set_notion_page(uni["ror_id"], table.upsert(uni))
                sent += 1
            except Exception as exc:
                errors += 1
                detail = getattr(getattr(exc, "response", None), "text", "") or str(exc)
                jobs.log(job_id, "C", f"Notion push failed for {uni['name']}: {detail[:300]}",
                         "error")

        rescan = bool(opts.get("rescan"))
        todo = [u for u in everything if rescan or not u["status"]]
        kept = [u for u in everything if not (rescan or not u["status"])]
        jobs.set_stage(job_id, "A", "running", "Scanning university websites",
                       len(everything), len(kept))
        for uni in kept:  # scanned earlier: just make sure Notion has them
            _check(job_id)
            publish(uni)

        pool = ThreadPoolExecutor(max_workers=int(opts.get("parallel", 16)))
        futures = {pool.submit(
            directory.scan_university, u, int(opts.get("pages_per_university", 20)),
            float(opts.get("delay", 1.0)), stopped=stop.is_set): u for u in todo}
        for n, future in enumerate(as_completed(futures), len(kept) + 1):
            _check(job_id)
            uni = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                jobs.log(job_id, "A", f"{uni['name']}: {exc}", "warn")
                result = dict(uni, status=directory.UNREACHABLE, study_url="",
                              programmes=[], english=False, pages_scanned=0)
            directory.save_result(result)
            counts[result["status"]] = counts.get(result["status"], 0) + 1
            jobs.log(job_id, "A", f"[{n}/{len(everything)}] {result['name']}: "
                                  f"{result['status']}, {len(result['programmes'])} computing links, "
                                  f"{result['pages_scanned']} pages")
            publish(result)
            jobs.update(job_id, items_done=n)

        jobs.set_stage(job_id, "A", "done", done=len(everything))
        if table:
            jobs.set_stage(job_id, "C", "failed" if errors and not sent else "done")
            jobs.log(job_id, "C", f"{sent} universities in Notion, {errors} failed.")
        jobs.log(job_id, "done", "Results: " + ", ".join(f"{k}: {v}" for k, v in counts.items()))
        jobs.update(job_id, status="completed", current_step="Finished", finished_at=_now())
    except Cancelled:
        jobs.update(job_id, status="cancelled", current_step="Cancelled", finished_at=_now())
        jobs.log(job_id, "done", "Cancelled by user.", "warn")
    except Exception as exc:
        jobs.update(job_id, status="failed", error=str(exc)[:2000], finished_at=_now())
        jobs.log(job_id, "done", f"Job failed: {exc}", "error")
        traceback.print_exc()
    finally:
        stop.set()
        if pool:
            pool.shutdown(wait=False, cancel_futures=True)


def run(job_id):
    job = jobs.get_job(job_id)
    if job["options"].get("mode") == "directory":
        return run_directory(job_id, job)
    settings = load_agentic_settings()
    research = settings.get("research", {})
    delay = float(research.get("delay_seconds", 2))
    max_pages = int(research.get("max_pages_per_task", 5))
    country, instructions = job["country"], job["instructions"]
    stages = job["stages"]
    opts = job["options"]
    urls = list(job["urls"])
    jobs.update(job_id, status="running")
    service = AgenticResearchService(settings)
    results = {}  # task_id -> {"url","links","suggested","extraction"}

    try:
        # ---- Stage D: crawl the web, store locally, pick URLs ------------
        if stages.get("D") != "skipped":
            jobs.set_stage(job_id, "D", "running", f"Crawling {country}", 3, 0)
            dlog = lambda m, lvl="info": jobs.log(job_id, "D", m, lvl)
            discover.crawl_country(country, opts, dlog, lambda: _check(job_id))
            jobs.set_stage(job_id, "D", "running", "Selecting programme pages from the local database", done=1)
            n = discover.select_urls(country, opts, settings, dlog, lambda: _check(job_id))
            dlog(f"Selection finished: {n} new programme URLs queued for {country}.")
            jobs.set_stage(job_id, "D", "done", done=3)

        # ---- pick URLs from the local database ---------------------------
        queued = discover.pick_urls(country, int(opts.get("max_programmes", 5)), job_id)
        urls = list(dict.fromkeys(queued + urls))
        jobs.log(job_id, "A", f"{len(queued)} URLs taken from the local queue for {country}"
                              f" (+{len(urls) - len(queued)} manual).")
        if not urls:
            raise RuntimeError(f"No URLs available for {country}. Run Stage D first.")

        # ---- Stage A: extract -------------------------------------------
        jobs.set_stage(job_id, "A", "running", "Starting extraction", len(urls), 0)
        jobs.update(job_id, items_total=len(urls))
        for i, url in enumerate(urls, 1):
            _check(job_id)
            jobs.set_stage(job_id, "A", "running", f"Fetching and extracting {url}", done=i - 1)
            jobs.log(job_id, "A", f"[{i}/{len(urls)}] {url}")
            try:
                res = service.research_page(url, country, instructions, job_id=job_id)
                v = res["validation"]
                discover.mark_url(url, "done", res["task_id"])
                results[res["task_id"]] = {
                    "url": url, "links": res["links"],
                    "suggested": res["extraction"].get("related_links", []),
                    "extraction": res["extraction"],
                }
                found = len(v["field_evidence"])
                jobs.log(job_id, "A",
                         f"Extracted {found} evidence items "
                         f"({len(v['missing_fields'])} fields missing) via "
                         f"{res['page'].get('fetched_via')}; status {v['overall_status']}.")
                for w in v["warnings"][:5]:
                    jobs.log(job_id, "A", w, "warn")
            except Exception as exc:
                discover.mark_url(url, "failed")
                jobs.log(job_id, "A", f"Failed: {exc}", "error")
            jobs.update(job_id, items_done=i)
            time.sleep(min(delay, 1))
        state = "done" if results else "failed"
        jobs.set_stage(job_id, "A", state, done=len(urls))
        if not results:
            raise RuntimeError("Stage A produced no results.")

        # ---- Stage B: enrich --------------------------------------------
        if stages.get("B") != "skipped":
            plan = {}
            for tid, info in results.items():
                plan[tid] = select_links(info["links"], info["url"], [info["url"]],
                                         info["suggested"], max_pages)
            total = sum(len(v) for v in plan.values())
            jobs.set_stage(job_id, "B", "running", "Following admissions/fees links", total, 0)
            jobs.log(job_id, "B", f"Selected {total} follow-up pages.")
            done = 0
            for tid, link_list in plan.items():
                ex = results[tid]["extraction"]
                instr = ENRICH_INSTRUCTIONS.format(
                    name=ex.get("programme_name") or "the programme",
                    inst=ex.get("institution_name") or "the university")
                for link in link_list:
                    _check(job_id)
                    jobs.set_stage(job_id, "B", "running", f"Enriching from {link}", done=done)
                    jobs.log(job_id, "B", f"Task {tid}: {link}")
                    try:
                        time.sleep(delay)
                        page = service.fetch(link)
                        _, checked = service.extract(page, country, instr)
                        con = connect_agentic()
                        service.save_evidence(con, tid, page, checked, "B")
                        con.close()
                        jobs.log(job_id, "B", f"{len(checked['field_evidence'])} evidence items from {page['title'][:60]}")
                    except Exception as exc:
                        jobs.log(job_id, "B", f"Skipped {link}: {exc}", "warn")
                    done += 1
                    jobs.update(job_id, items_done=done)
            jobs.set_stage(job_id, "B", "done", done=done)

        for tid in results:
            rec = merge_task(tid, job_id, country)
            jobs.log(job_id, "merge",
                     f"Task {tid}: {rec['overall_status']}, "
                     f"{len(rec['missing_fields'])} fields still missing.")

        # ---- Stage C: Notion --------------------------------------------
        if stages.get("C") != "skipped":
            jobs.set_stage(job_id, "C", "running", "Queueing records for Notion",
                           len(results), 0)
            con = connect_agentic()
            import json
            for n, tid in enumerate(results, 1):
                _check(job_id)
                row = con.execute("SELECT record_json FROM programme_records WHERE task_id=?",
                                  (tid,)).fetchone()
                run_stage_c(tid, json.loads(row["record_json"]), country, settings,
                            lambda m, lvl="info": jobs.log(job_id, "C", m, lvl))
                jobs.update(job_id, items_done=n)
            con.close()
            jobs.set_stage(job_id, "C", "done", done=len(results))

        jobs.update(job_id, status="completed", current_step="Finished",
                    finished_at=_now())
        jobs.log(job_id, "done", "Job completed.")

    except Cancelled:
        jobs.update(job_id, status="cancelled", current_step="Cancelled",
                    finished_at=_now())
        jobs.log(job_id, "done", "Cancelled by user.", "warn")
    except Exception as exc:
        jobs.update(job_id, status="failed", error=str(exc)[:2000],
                    finished_at=_now())
        jobs.log(job_id, "done", f"Job failed: {exc}", "error")
        traceback.print_exc()


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


if __name__ == "__main__":
    run(int(sys.argv[1]))
