
import re

from urllib.parse import (
    urljoin,
    urlparse,
    urldefrag
)

from .extract import domain_of


INSTITUTION_WORDS = (
    "university",
    "universiteit",
    "université",
    "universita",
    "universidad",
    "hochschule",
    "polytechnic",
    "institute of technology",
    "college",
    "school of",
    "faculty of"
)


IGNORE_DOMAINS = {
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "youtube.com",
    "x.com",
    "twitter.com",
    "wikipedia.org",
    "google.com",
    "apple.com"
}


def clean_name(anchor_text, host):

    text = re.sub(
        r"\s+",
        " ",
        anchor_text or ""
    ).strip()

    text = re.sub(
        r"\s*\|\s*.*$",
        "",
        text
    )

    if len(text) < 3:
        text = host.split(".")[0].replace(
            "-", " "
        ).title()

    return text[:180]


def discover_external_universities(
    soup,
    page_url,
    country
):

    found = []

    source_domain = domain_of(page_url)

    for anchor in soup.find_all("a", href=True):

        raw = anchor.get("href", "").strip()

        target = urldefrag(
            urljoin(page_url, raw)
        )[0]

        parsed = urlparse(target)

        if parsed.scheme not in ("http", "https"):
            continue

        if not parsed.netloc:
            continue

        host = domain_of(target)

        if host == source_domain:
            continue

        if any(
            host == domain or host.endswith("." + domain)
            for domain in IGNORE_DOMAINS
        ):
            continue

        label = anchor.get_text(" ", strip=True)

        combined = (
            label + " " +
            host + " " +
            parsed.path
        ).lower()

        if not any(
            word in combined
            for word in INSTITUTION_WORDS
        ):
            continue

        homepage = (
            f"{parsed.scheme}://{parsed.netloc}/"
        )

        name = clean_name(label, host)

        found.append((
            name,
            homepage,
            host,
            label
        ))

    unique = {}

    for item in found:
        unique.setdefault(item[2], item)

    return list(unique.values())
