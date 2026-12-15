"""Deterministic selection of follow-up pages for Stage B."""
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

KEYWORDS = {
    "admission": 4, "admissions": 4, "apply": 4, "application": 4,
    "entry-requirement": 5, "entry requirement": 5, "requirements": 4,
    "eligibility": 4, "tuition": 5, "fee": 4, "fees": 4, "cost": 3,
    "deadline": 5, "dates": 2, "scholarship": 3, "funding": 3,
    "international": 3, "how to apply": 5, "documents": 3,
    "language": 2, "english": 2, "curriculum": 2, "programme": 1,
    "program": 1, "master": 1, "contact": 1, "visa": 1,
}
SKIP = re.compile(
    r"(/bachelor|undergraduate|/phd|doctora|/news|/events|facebook|twitter|x\.com|instagram|linkedin|youtube|tiktok|"
    r"mailto:|javascript:|/login|/signin|cookie|privacy|\.(jpg|jpeg|png|gif|svg|zip|docx?|xlsx?|pptx?)(\?|$))",
    re.I,
)
SECOND_LEVEL = {"ac", "co", "gov", "edu", "org", "com"}
# Polish city domains are shared by unrelated universities (p.lodz.pl, uni.lodz.pl).
REGIONAL = {f"{c}.pl" for c in (
    "bialystok", "bydgoszcz", "gda", "katowice", "kielce", "krakow", "lodz", "lublin",
    "olsztyn", "opole", "poznan", "rzeszow", "szczecin", "torun", "waw", "wroc")}


def site_key(host):
    parts = host.lower().split(".")
    if len(parts) >= 3 and (parts[-2] in SECOND_LEVEL or ".".join(parts[-2:]) in REGIONAL):
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


# Query parameters that change the address but not the page content.
NOISE_PARAMS = re.compile(r"^(utm_.*|addcourse|removecourse|contrast|fontsize|gclid|fbclid)$", re.I)


def clean_url(url):
    """Drop the fragment and noise parameters so one page has one address."""
    p = urlparse(url)
    query = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                       if not NOISE_PARAMS.match(k)])
    return urlunparse(p._replace(query=query, fragment=""))


def _norm(url):
    return clean_url(url).rstrip("/")


def spread_by_university(rows, limit, taken=()):
    """Pick up to `limit` URLs, taking turns between universities.

    `rows` are ordered best first; `taken` are URLs already researched.
    Repeats and sub-pages of an already chosen programme are left out.
    """
    used = [_norm(u) for u in taken]
    turns = {}
    for u in used:
        site = site_key(urlparse(u).netloc)
        turns[site] = turns.get(site, 0) + 1
    ranked = []
    # Shortest paths first so a programme page wins over its own sub-pages.
    for order, url in sorted(enumerate(rows), key=lambda x: len(_norm(x[1]))):
        key = _norm(url)
        if any(key == u or key.startswith(u + "/") for u in used):
            continue
        used.append(key)
        ranked.append((order, url))
    out = []
    for order, url in sorted(ranked):
        site = site_key(urlparse(url).netloc)
        out.append((turns.get(site, 0), order, url))
        turns[site] = turns.get(site, 0) + 1
    return [url for _, _, url in sorted(out)[:limit]]


def select_links(links, base_url, visited=(), suggested=(), limit=5):
    base = site_key(urlparse(base_url).netloc)
    seen = {_norm(u) for u in visited}
    suggested = {_norm(u) for u in suggested}
    scored = []
    for link in links:
        url = link.get("url", "")
        key = _norm(url)
        if not url or key in seen or SKIP.search(url):
            continue
        same_site = site_key(urlparse(url).netloc) == base
        haystack = f"{url} {link.get('text', '')}".lower()
        score = sum(w for k, w in KEYWORDS.items() if k in haystack)
        if key in suggested:
            score += 3
        if score <= 0 or (not same_site and key not in suggested):
            continue
        seen.add(key)
        scored.append((score + (1 if same_site else 0), url))
    scored.sort(key=lambda s: -s[0])
    return [url for _, url in scored[:limit]]
