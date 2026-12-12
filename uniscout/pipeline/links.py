"""Deterministic selection of follow-up pages for Stage B."""
import re
from urllib.parse import urlparse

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
    r"(/bachelor|undergraduate|/phd|/news|/events|facebook|twitter|x\.com|instagram|linkedin|youtube|tiktok|"
    r"mailto:|javascript:|/login|/signin|cookie|privacy|\.(jpg|jpeg|png|gif|svg|zip|docx?|xlsx?|pptx?)(\?|$))",
    re.I,
)
SECOND_LEVEL = {"ac", "co", "gov", "edu", "org", "com"}


def site_key(host):
    parts = host.lower().split(".")
    if len(parts) >= 3 and parts[-2] in SECOND_LEVEL:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _norm(url):
    return url.split("#")[0].rstrip("/")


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
