
import time
import requests
import xml.etree.ElementTree as ET

from urllib.parse import (
    urljoin,
    urlparse,
    urldefrag
)

from urllib.robotparser import RobotFileParser
from bs4 import BeautifulSoup

from .extract import domain_of, score_page

from .discovery import (
    discover_external_universities
)

from .storage import (
    save_page,
    save_candidate,
    save_university
)


USER_AGENT = (
    "UniScoutAIResearchBot/0.2 "
    "(educational research crawler)"
)


_PRIORITY_TERMS = {
    "master": 3, "msc": 3, "m.sc": 3, "postgraduate": 3, "programme": 2,
    "program": 2, "course": 2, "computer": 3, "artificial": 3, "intelligence": 3,
    "data-science": 3, "data science": 3, "machine": 3, "software": 2,
    "cyber": 3, "robot": 3, "informatic": 3, "admission": 1, "tuition": 1,
    "english": 1,
}
_PRIORITY_BAD = ("news", "event", "blog", "bachelor", "undergraduate", "phd",
                 "login", "alumni", "press", "career", "staff", "library")


def _link_priority(url, text):
    hay = f"{url} {text}".lower()
    score = sum(w for k, w in _PRIORITY_TERMS.items() if k in hay)
    score -= 3 * sum(b in hay for b in _PRIORITY_BAD)
    return score


class PoliteCrawler:

    def __init__(
        self,
        con,
        profile,
        delay=2.0,
        timeout=20
    ):

        self.con = con
        self.profile = profile

        self.delay = delay
        self.timeout = timeout

        self.session = requests.Session()

        self.session.headers.update({
            "User-Agent": USER_AGENT
        })

        self.robots_cache = {}
        self.visited = set()

        self.pages_saved = 0
        self.universities_found = 0
        self.candidates_found = 0

    def robots_status(self, url):

        parsed = urlparse(url)

        base = (
            f"{parsed.scheme}://{parsed.netloc}"
        )

        if base not in self.robots_cache:

            robots_url = urljoin(
                base,
                "/robots.txt"
            )

            rp = RobotFileParser()
            rp.set_url(robots_url)

            try:

                response = self.session.get(
                    robots_url,
                    timeout=self.timeout
                )

                if response.status_code == 200:

                    rp.parse(
                        response.text.splitlines()
                    )

                    self.robots_cache[base] = rp

                else:
                    self.robots_cache[base] = None

            except requests.RequestException:

                self.robots_cache[base] = None

        rp = self.robots_cache[base]

        if rp is None:
            return "unknown"

        return (
            "allowed"
            if rp.can_fetch(USER_AGENT, url)
            else "disallowed"
        )

    def fetch(self, url):

        permission = self.robots_status(url)

        if permission == "disallowed":

            print(
                f"SKIP robots.txt ({permission}): {url}"
            )

            return None

        time.sleep(self.delay)

        try:

            response = self.session.get(
                url,
                timeout=self.timeout
            )

            content_type = response.headers.get(
                "content-type", ""
            ).lower()

            if (
                response.status_code != 200
                or "text/html" not in content_type
            ):
                return None

            return response

        except requests.RequestException as error:

            print(f"ERROR {url}: {error}")

            return None

    def parse_and_store(
        self,
        response,
        country,
        source_type,
        source_url
    ):

        current = response.url

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        title = (
            soup.title.get_text(" ", strip=True)
            if soup.title else ""
        )

        meta = soup.find(
            "meta",
            attrs={"name": "description"}
        )

        description = (
            meta.get("content", "")
            if meta else ""
        )

        # Discover outbound university links
        universities = discover_external_universities(
            soup,
            current,
            country
        )

        for name, homepage, host, anchor in universities:

            save_university(
                self.con,
                country,
                name,
                homepage,
                host,
                source_url,
                anchor
            )

            self.universities_found += 1

        for tag in soup([
            "script",
            "style",
            "noscript",
            "svg"
        ]):

            tag.decompose()

        body = soup.get_text(
            " ",
            strip=True
        )

        record = {
            "url": current,
            "domain": domain_of(current),
            "country": country,
            "source_type": source_type,
            "title": title,
            "description": description,
            "text_content": body[:50000],
            "status_code": response.status_code
        }

        save_page(
            self.con,
            record
        )

        self.pages_saved += 1

        score, terms = score_page(
            current,
            title,
            body,
            self.profile
        )

        minimum = int(
            self.profile.get(
                "discovery", {}
            ).get(
                "minimum_candidate_score",
                3
            )
        )

        if score > 0:

            save_candidate(
                self.con,
                current,
                country,
                domain_of(current),
                title,
                terms,
                score,
                minimum
            )

            self.candidates_found += 1

            if score >= minimum:

                print(
                    f"RELEVANT [{score}] "
                    f"[{country}] {title[:85]} | {current}"
                )

        return soup

    def crawl_domain(
        self,
        url,
        country,
        source_type,
        max_pages=25,
        source_url=None
    ):

        host = domain_of(url)

        queue = [url]
        prio = {}
        count = 0

        while queue and count < max_pages:

            # Best-first: follow links that look like Master's programme pages.
            queue.sort(key=lambda u: -prio.get(u, 0))

            current = urldefrag(
                queue.pop(0)
            )[0]

            if current in self.visited:
                continue

            if domain_of(current) != host:
                continue

            self.visited.add(current)

            response = self.fetch(current)

            if not response:
                continue

            soup = self.parse_and_store(
                response,
                country,
                source_type,
                source_url or url
            )

            count += 1

            for anchor in soup.find_all(
                "a",
                href=True
            ):

                target = urldefrag(
                    urljoin(
                        current,
                        anchor["href"]
                    )
                )[0]

                parsed = urlparse(target)

                if (
                    parsed.scheme in ("http", "https")
                    and domain_of(target) == host
                ):

                    if (
                        target not in self.visited
                        and target not in queue
                    ):

                        queue.append(target)
                        prio[target] = _link_priority(
                            target, anchor.get_text(" ", strip=True)
                        )

        print(
            f"Finished {url}: fetched {count} HTML pages"
        )

        return count
