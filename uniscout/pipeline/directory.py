"""University directory: every university in a country, scanned for computing courses.

The list comes from ROR (https://ror.org), an open registry of organisations.
Each website is then scanned for study / course sections. No university is
dropped: one with nothing found is still recorded, with a status saying why.
"""
import json
import re
import time
import zipfile
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from uniscout.core.agentic_db import connect_agentic
from uniscout.crawler import USER_AGENT, PoliteCrawler
from uniscout.pipeline.links import clean_url

COUNTRY_CODES = {"Poland": "PL", "Netherlands": "NL", "France": "FR",
                 "United Kingdom": "GB"}
ROR_RECORDS = "https://zenodo.org/api/records"
CACHE = Path(__file__).resolve().parents[2] / "data" / "cache" / "ror.zip"

MASTER_FOUND = "Master's found"
LEVEL_UNCLEAR = "Level unclear"
BACHELOR_ONLY = "Bachelor's only seen"
NOTHING_FOUND = "Nothing found"
UNREACHABLE = "Could not scan"

COMPUTING = re.compile(
    r"computer[\s_-]*(science|engineering|vision)|computing|informatyk|"
    r"informati(cs|que|ca)\b|information[\s_-]*(technology|systems)|"
    r"data[\s_-]*(science|analytics|engineering)|artificial[\s_-]*intelligence|"
    r"sztuczn\w+[\s_-]*inteligencj|intelligence[\s_-]*artificielle|"
    r"kunstmatige[\s_-]*intelligentie|machine[\s_-]*learning|"
    r"software[\s_-]*(engineering|development|technology)|cyber[\s_-]*security|"
    r"robotics|robotyk|cyberbezpiecz|in[zż]ynieri\w[\s_-]*(danych|oprogramowania)|"
    r"nauk\w[\s_-]*o[\s_-]*danych", re.I)
STUDY = re.compile(
    r"stud(y|ies|ia|ent-?recruitment|eren)|programm?es?\b|course|education|"
    r"admission|recruitment|rekrutacj|kierunk|kandydat|candidate|degree|master|"
    r"\bmsc\b|postgraduate|graduate|formation|opleiding|onderwijs|field-of|"
    r"\bapply\b|international|faculty|faculties|department|wydzial", re.I)
ENGLISH = re.compile(r"^(en|eng|english|english version)$", re.I)
MASTER = re.compile(r"master|\bm\.?sc\b|\bmeng\b|second[\s_-]*cycle|2nd[\s_-]*cycle|"
                    r"postgraduate|magist|(?<![a-z])ii[\s_-]*(st\b|stop)|second[\s_-]*degree", re.I)
BACHELOR = re.compile(r"bachelor|\bb\.?sc\b|\bbeng\b|undergraduate|first[\s_-]*cycle|"
                      r"1st[\s_-]*cycle|licence\b|(?<![a-z])i[\s_-]*(st\b|stop)|in[zż]ynierskie|"
                      r"first[\s_-]*degree", re.I)
NOISE = re.compile(
    r"news|aktualnosci|actualite|nieuws|/events?\b|blog|/staff|/people|library|"
    r"press|alumni|login|signin|phd|doctora|publication|/jobs?\b|vacanc|tender|"
    r"conference|cookie|privacy|mailto:|javascript:|wydarzeni|pracowni[kc]|publikacj|"
    r"/domain/|researchers?/|"
    r"\.(pdf|jpe?g|png|gif|svg|zip|docx?|xlsx?|pptx?|mp4)(\?|$)", re.I)


# ---- the university list -------------------------------------------------

# The search API's paging repeats and skips entries, so use the full download.
def _registry(log):
    """The whole ROR registry, downloaded once and cached."""
    if not CACHE.exists():
        headers = {"User-Agent": USER_AGENT}
        found = requests.get(ROR_RECORDS, headers=headers, timeout=30, params={
            "communities": "ror-data", "sort": "mostrecent", "size": 1})
        found.raise_for_status()
        url = found.json()["hits"]["hits"][0]["files"][0]["links"]["self"]
        log("Downloading the ROR university registry (about 40 MB, first run only).")
        data = requests.get(url, headers=headers, timeout=180)
        data.raise_for_status()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        part = CACHE.with_suffix(".part")
        part.write_bytes(data.content)
        part.replace(CACHE)
    with zipfile.ZipFile(CACHE) as z:
        name = next(n for n in z.namelist() if n.endswith(".json"))
        return json.loads(z.read(name))


def fetch_directory(country, log=lambda m: None):
    """All active education organisations ROR knows in this country."""
    code = COUNTRY_CODES[country]
    return [_entry(item, country) for item in _registry(log)
            if item.get("status") == "active" and "education" in item.get("types", [])
            and any(loc["geonames_details"]["country_code"] == code
                    for loc in item.get("locations", []))]


def _entry(item, country):
    names = item.get("names", [])
    display = next((n["value"] for n in names if "ror_display" in n["types"]), "")
    english = next((n["value"] for n in names
                    if n.get("lang") == "en" and "label" in n["types"]), "")
    place = (item.get("locations") or [{}])[0].get("geonames_details", {})
    website = next((x["value"] for x in item.get("links", []) if x["type"] == "website"), "")
    return {"ror_id": item["id"], "country": country, "name": english or display,
            "city": place.get("name", ""), "website": website}


# Link labels that are page furniture, never a course name.
JUNK_NAME = re.compile(r"(skip|przejd[zź])\b|a ?\+*$|(polski|english)$", re.I)
# Listing names that describe an organisation unit, not a course.
UNIT = re.compile(r"wydzia|faculty|department|council|\brada\b|institute|instytut|school of",
                  re.I)


# ---- scanning one website ------------------------------------------------

def site_root(url):
    """'https://en.uj.edu.pl/' -> 'uj.edu.pl', so sibling subdomains count."""
    host = urlparse(url).netloc.lower().split(":")[0]
    return re.sub(r"^(www\d?|en|eng|english)\.", "", host)


def _in_site(url, roots):
    host = urlparse(url).netloc.lower().split(":")[0]
    return any(host == r or host.endswith("." + r) for r in roots)


def _words(url):
    p = urlparse(url)
    return f"{p.netloc.split('.')[0]} {p.path} {p.query}"


def _is_english(url):
    p = urlparse(url)
    return bool(re.search(r"(^|/)(en|eng|english)(/|$)", p.path, re.I)
                or re.match(r"(www\.)?(en|eng|english)\.", p.netloc))


def _priority(url, text):
    hay = f"{_words(url)} {text}"
    score = 0
    if COMPUTING.search(hay):
        score += 6
    if STUDY.search(hay):
        score += 4
    if MASTER.search(hay):
        score += 3
    elif BACHELOR.search(hay):
        score -= 8
    if ENGLISH.match(text.strip()) or _is_english(url):
        score += 8
    if NOISE.search(url):
        score -= 10
    return score


def _programme(name, url, context):
    """A computing course hit, or None. `context` describes the listing page."""
    if JUNK_NAME.match(name.strip()):
        return None
    own = f"{name} {_words(url)}"
    if not COMPUTING.search(own) or NOISE.search(url):
        return None
    if not STUDY.search(f"{own} {context}"):
        return None
    if MASTER.search(own):
        level = "master"
    elif BACHELOR.search(own):
        level = "bachelor"
    elif MASTER.search(context) and not BACHELOR.search(context) and not UNIT.search(name):
        level = "master"
    else:
        level = "unclear"
    return {"name": " ".join(name.split())[:120], "url": url, "level": level}


def parse_page(html, url):
    """Return (title, links, programmes) from the whole page, menus included."""
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    context = f"{title} {_words(url)}"
    links, programmes = [], []
    for a in soup.find_all("a", href=True):
        target = clean_url(urljoin(url, a["href"].strip()))
        if not target.startswith(("http://", "https://")):
            continue
        text = a.get_text(" ", strip=True)[:200]
        links.append((target, text))
        if 3 < len(text) <= 120:
            hit = _programme(text, target, context)
            if hit:
                programmes.append(hit)
    heading = soup.find("h1")
    own = heading.get_text(" ", strip=True) if heading else title
    if 3 < len(own) <= 120:
        hit = _programme(own, url, context)
        if hit:
            programmes.append(hit)
    return title, links, programmes


def scan_university(uni, max_pages=20, delay=1.0, time_limit=120,
                    stopped=lambda: False, crawler=None):
    """Follow the study / course links of one university, best first."""
    result = dict(uni, status=UNREACHABLE, study_url="", programmes=[],
                  english=False, pages_scanned=0)
    home = uni.get("website")
    if not home:
        return result
    crawler = crawler or PoliteCrawler(None, {}, delay=delay, timeout=15)
    roots = {site_root(home)}
    queue = {clean_url(home): 100}
    # Tried only if the homepage refuses: other official hosts have their own rules.
    spare = [f"https://{h}.{site_root(home)}/" for h in ("en", "study", "apply")]
    seen, found, failures, best_study = set(), {}, 0, 0
    deadline = time.monotonic() + time_limit

    while (queue and result["pages_scanned"] < max_pages and failures < 5
           and time.monotonic() < deadline and not stopped()):
        url = max(queue, key=queue.get)
        score = queue.pop(url)
        seen.add(url.rstrip("/"))
        try:
            response = crawler.fetch(url)
        except Exception:  # one bad page must not end the scan
            response = None
        if response is None:
            if not result["pages_scanned"] and not queue and spare:
                queue[spare.pop(0)] = 100
            failures += 1
            continue
        failures = 0
        final = clean_url(response.url)
        if not result["pages_scanned"]:
            roots.add(site_root(final))  # the homepage may redirect elsewhere
        elif not _in_site(final, roots):
            continue
        seen.add(final.rstrip("/"))
        result["pages_scanned"] += 1
        try:
            title, links, programmes = parse_page(response.content, final)
        except Exception:
            continue

        if _is_english(final) or re.match(r"(study|international)\.", urlparse(final).netloc):
            result["english"] = True
        if result["pages_scanned"] > 1 and score > best_study \
                and STUDY.search(f"{_words(final)} {title}"):
            best_study, result["study_url"] = score, final

        for hit in programmes:
            if not _in_site(hit["url"], roots):
                continue
            key = (" ".join(hit["name"].lower().split()), hit["level"])
            found.setdefault(key, hit)
        for target, text in links:
            if target.rstrip("/") in seen or not _in_site(target, roots):
                continue
            priority = _priority(target, text)
            if priority > 0:
                queue[target] = max(priority, queue.get(target, 0))

    order = {"master": 0, "unclear": 1, "bachelor": 2}
    by_url = {}
    for hit in sorted(found.values(), key=lambda p: order[p["level"]]):
        by_url.setdefault(hit["url"].rstrip("/"), hit)
    result["programmes"] = list(by_url.values())[:25]
    if result["pages_scanned"]:
        levels = {p["level"] for p in result["programmes"]}
        result["status"] = (MASTER_FOUND if "master" in levels else
                            LEVEL_UNCLEAR if "unclear" in levels else
                            BACHELOR_ONLY if levels else NOTHING_FOUND)
    return result


# ---- local storage -------------------------------------------------------

def _con():
    con = connect_agentic()
    con.execute("""CREATE TABLE IF NOT EXISTS university_directory (
        ror_id TEXT PRIMARY KEY, country TEXT, name TEXT, city TEXT, website TEXT,
        status TEXT, study_url TEXT, programmes_json TEXT, english INTEGER,
        pages_scanned INTEGER, notion_page_id TEXT,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    return con


def save_listing(entries):
    """Record every university up front, keeping earlier scan results."""
    con = _con()
    con.executemany(
        "INSERT INTO university_directory(ror_id,country,name,city,website) "
        "VALUES(:ror_id,:country,:name,:city,:website) ON CONFLICT(ror_id) DO UPDATE "
        "SET name=excluded.name, city=excluded.city, website=excluded.website", entries)
    con.commit()
    con.close()


def rows(country):
    con = _con()
    out = [dict(r) for r in con.execute(
        "SELECT * FROM university_directory WHERE country=? ORDER BY name", (country,))]
    con.close()
    for r in out:
        r["programmes"] = json.loads(r.pop("programmes_json") or "[]")
    return out


def save_result(result):
    """Store a scan and queue its Master's pages for optional deep research."""
    con = _con()
    con.execute(
        "UPDATE university_directory SET status=?, study_url=?, programmes_json=?, "
        "english=?, pages_scanned=?, updated_at=CURRENT_TIMESTAMP WHERE ror_id=?",
        (result["status"], result["study_url"],
         json.dumps(result["programmes"], ensure_ascii=False),
         int(result["english"]), result["pages_scanned"], result["ror_id"]))
    for p in result["programmes"]:
        if p["level"] == "master":
            con.execute(
                "INSERT OR IGNORE INTO url_queue(url,country,title,status,score,reason) "
                "VALUES(?,?,?,'selected',7,'directory scan')",
                (p["url"], result["country"], p["name"]))
    con.commit()
    con.close()


def set_notion_page(ror_id, page_id):
    con = _con()
    con.execute("UPDATE university_directory SET notion_page_id=? WHERE ror_id=?",
                (page_id, ror_id))
    con.commit()
    con.close()
