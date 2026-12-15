"""Stage D: crawl the web for one country, store pages locally, pick URLs.

1. The polite crawler walks the country's portals and university sites and
   saves pages / candidates in the local SQLite database (legacy tables).
2. Pages from that database are pre-filtered and triaged by the LLM; the
   programme pages worth researching are written to `url_queue`.
"""
import json
import re
from urllib.parse import urlparse

from uniscout.core.agentic_db import connect_agentic
from uniscout.core.config import load_profile, load_sources
from uniscout.crawler import PoliteCrawler
from uniscout.extract import domain_of
from uniscout.llm.nvidia_client import NvidiaClient
from uniscout.pipeline.links import clean_url, spread_by_university
from uniscout.storage import connect as legacy_connect, save_university

HINTS = ("master", "msc", "m.sc", "postgraduate", "programme", "program",
         "course", "degree", "computer", "data", "artificial", "machine",
         "software", "cyber", "robot", "vision", "informatic", "intelligence",
         "engineering", "study")
BAD = re.compile(r"(facebook|instagram|linkedin|youtube|twitter|x\.com|wikipedia|"
                 r"/news|/events?/|/blog|famous|scholarship-program|\.pdf$)", re.I)

TRIAGE_SYSTEM = """You screen web pages for an Indian applicant seeking an English-taught
Master's programme (Computer Science, AI, Data Science, Machine Learning,
Software Engineering, Computer Vision, Cybersecurity, Robotics) for Fall 2027.
For each page decide whether it is the page of ONE specific Master's
programme (or its admissions/fees page) at a university. Directories,
news, scholarships programmes, bachelor's/PhD pages and generic portal
pages are not. Reply as JSON:
{"results":[{"id":<int>,"score":<0-10>,"reason":"<short>"}]}
score 7-10 = specific relevant Master's programme page; 4-6 = possibly
useful (programme list, relevant faculty page); 0-3 = not useful."""


def crawl_country(country, opts, log, check):
    sources, profile = load_sources(), load_profile()
    cfg = sources.get("crawler", {})
    delay = float(opts.get("delay", cfg.get("delay_seconds", 2)))
    con = legacy_connect()
    crawler = PoliteCrawler(con, profile, delay=delay)
    run = con.execute("INSERT INTO crawl_runs DEFAULT VALUES").lastrowid
    con.commit()

    portals = [p for p in sources.get("discovery_portals", []) if p["country"] == country]
    for p in portals:
        check()
        before = crawler.pages_saved
        log(f"Portal: {p['name']} ({p['url']})")
        crawler.crawl_domain(p["url"], country, "discovery_portal",
                             int(opts.get("portal_pages", 30)))
        log(f"  saved {crawler.pages_saved - before} pages")
    for seed in sources.get("university_seeds", []):
        if seed["country"] == country:
            save_university(con, country, seed["name"], seed["url"],
                            domain_of(seed["url"]), "manual seed", seed["name"])

    rows = con.execute("""
        SELECT u.name, u.homepage, u.discovered_from,
               (SELECT COUNT(*) FROM pages p WHERE p.domain = u.domain) AS saved
        FROM universities u WHERE u.country = ?
        ORDER BY (u.discovered_from = 'manual seed') DESC, saved ASC, u.name LIMIT ?""",
        (country, int(opts.get("max_universities", 6)))).fetchall()
    log(f"{len(rows)} universities selected for crawling in {country}.")
    for n, row in enumerate(rows, 1):
        check()
        before = crawler.pages_saved
        log(f"[{n}/{len(rows)}] {row['name']} ({row['homepage']})")
        try:
            crawler.crawl_domain(row["homepage"], country, "university_site",
                                 int(opts.get("pages_per_university", 25)),
                                 row["discovered_from"])
        except Exception as exc:
            log(f"  crawl error: {exc}", "warn")
        log(f"  saved {crawler.pages_saved - before} pages")
    con.execute("UPDATE crawl_runs SET finished_at=CURRENT_TIMESTAMP, pages_saved=?, "
                "universities_crawled=?, candidates_found=? WHERE id=?",
                (crawler.pages_saved, len(rows), crawler.candidates_found, run))
    con.commit()
    con.close()
    return crawler.pages_saved


def _candidate_pool(country, limit=150):
    con = connect_agentic()
    rows = con.execute("""
        SELECT p.url, p.title, p.description, substr(p.text_content,1,350) AS snip,
               COALESCE(c.relevance_score,0) AS rel
        FROM pages p LEFT JOIN course_candidates c ON c.page_url = p.url
        WHERE p.country = ? AND (p.status_code IS NULL OR p.status_code = 200)
          AND p.url NOT IN (SELECT url FROM url_queue)""", (country,)).fetchall()
    con.close()
    pool = []
    for r in rows:
        hay = f"{r['url']} {r['title']}".lower()
        if BAD.search(hay):
            continue
        hits = sum(h in hay for h in HINTS)
        if hits or r["rel"] >= 3:
            pool.append((hits + r["rel"], dict(r)))
    pool.sort(key=lambda x: -x[0])
    by_url = {}
    for _, r in pool:
        r["url"] = clean_url(r["url"])
        by_url.setdefault(r["url"], r)
    # Share the triage budget between universities.
    return [by_url[u] for u in spread_by_university(list(by_url), limit)]


def select_urls(country, opts, settings, log, check):
    """LLM-triage stored pages and fill url_queue. Returns selected count."""
    pool = _candidate_pool(country, int(opts.get("triage_pool", 150)))
    log(f"{len(pool)} stored pages passed the pre-filter for triage.")
    llm = settings.get("llm", {})
    model = NvidiaClient(llm.get("base_url"), llm.get("model"),
                         int(llm.get("timeout_seconds", 180)), 0.0, 4096)
    min_score = float(opts.get("min_score", 5))
    con = connect_agentic()
    selected = 0
    for start in range(0, len(pool), 25):
        check()
        batch = pool[start:start + 25]
        payload = [{"id": i, "url": r["url"], "title": r["title"],
                    "snippet": (r["snip"] or r["description"] or "")[:250]}
                   for i, r in enumerate(batch)]
        scores = {}
        try:
            raw = model.chat(TRIAGE_SYSTEM, json.dumps(payload, ensure_ascii=False))
            data = json.loads(re.sub(r"^```(?:json)?|```$", "", raw.strip()).strip())
            for item in data.get("results", []):
                scores[int(item["id"])] = (float(item.get("score", 0)),
                                           str(item.get("reason", ""))[:200])
        except Exception as exc:
            log(f"Triage batch failed ({exc}); using keyword fallback.", "warn")
        for i, r in enumerate(batch):
            score, reason = scores.get(i, (min(r.get("rel", 0), 10), "keyword fallback"))
            status = "selected" if score >= min_score else "rejected"
            selected += status == "selected"
            con.execute(
                "INSERT OR IGNORE INTO url_queue(url,country,title,status,score,reason) "
                "VALUES(?,?,?,?,?,?)",
                (r["url"], country, r["title"], status, score, reason))
        con.commit()
        log(f"Triaged {min(start + 25, len(pool))}/{len(pool)} pages; {selected} selected so far.")
    con.close()
    return selected


def pick_urls(country, limit, job_id):
    """Take the best selected URLs for this country from the local queue."""
    con = connect_agentic()
    rows = con.execute(
        "SELECT url FROM url_queue WHERE country=? AND status='selected' "
        "ORDER BY score DESC, id", (country,)).fetchall()
    taken = con.execute(
        "SELECT url FROM url_queue WHERE country=? AND status IN ('done','processing')",
        (country,)).fetchall()
    urls = spread_by_university([r["url"] for r in rows], limit,
                                [r["url"] for r in taken])
    con.executemany(
        "UPDATE url_queue SET status='processing', job_id=?, updated_at=CURRENT_TIMESTAMP WHERE url=?",
        [(job_id, u) for u in urls])
    con.commit()
    con.close()
    return urls


def mark_url(url, status, task_id=None):
    con = connect_agentic()
    con.execute("UPDATE url_queue SET status=?, task_id=COALESCE(?,task_id), "
                "updated_at=CURRENT_TIMESTAMP WHERE url=?", (status, task_id, url))
    con.commit()
    con.close()
