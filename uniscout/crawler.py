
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

        if permission != "allowed":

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
        count = 0

        while queue and count < max_pages:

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

        print(
            f"Finished {url}: fetched {count} HTML pages"
        )

        return count
