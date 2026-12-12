
"""Connect to Obscura through Playwright CDP.

Robots.txt is checked: explicit Disallow rules are always honoured.
A missing (4xx) or unreachable robots.txt is treated as "no restrictions"
(the policy is configurable). If the CDP browser is not reachable the page
is fetched over plain HTTP instead. No stealth, CAPTCHA solving, proxy
rotation or access-control bypass.
"""

import re
from urllib.parse import urlparse, urljoin
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError,
)


def _links_from(soup, base):
    links, seen = [], set()
    for a in soup.find_all("a", href=True):
        href = urljoin(base, a["href"]).split("#")[0]
        if href.startswith(("http://", "https://")) and href not in seen:
            seen.add(href)
            links.append({"url": href, "text": a.get_text(" ", strip=True)[:150]})
    return links


class BrowserPolicyError(RuntimeError):
    pass


class BrowserFetchError(RuntimeError):
    pass


class ObscuraClient:

    def __init__(
        self,
        cdp_url,
        timeout_ms=30000,
        user_agent="UniScoutAIResearchBot/0.3",
        robots_unreachable_policy="allow",
    ):
        self.robots_unreachable_policy = robots_unreachable_policy
        self.cdp_url = cdp_url
        self.timeout_ms = timeout_ms
        self.user_agent = user_agent

    def robots_allowed(self, url):
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return False

        robots_url = (
            f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        )

        try:
            response = requests.get(
                robots_url,
                headers={"User-Agent": self.user_agent},
                timeout=12,
                allow_redirects=True,
            )

            if 400 <= response.status_code < 500:
                return True  # no robots.txt: no restrictions
            if response.status_code != 200:
                return self.robots_unreachable_policy == "allow"

            parser = RobotFileParser()
            parser.set_url(robots_url)
            parser.parse(response.text.splitlines())

            return parser.can_fetch(self.user_agent, url)

        except requests.RequestException:
            return self.robots_unreachable_policy == "allow"

    def _extract_page_text(self, page, max_text_chars):
        """Extract visible text from the main document and child frames."""

        collected = []
        seen = set()

        for frame in page.frames:
            try:
                text = frame.locator("body").first.inner_text(
                    timeout=min(self.timeout_ms, 10000)
                )

                text = text.strip()

                if text and text not in seen:
                    collected.append(text)
                    seen.add(text)

            except PlaywrightTimeoutError:
                continue

            except Exception:
                # A detached or inaccessible child frame should not
                # prevent extraction from the main document.
                continue

        combined = "\n\n".join(collected)

        if not combined:
            raise BrowserFetchError(
                "No readable page content could be extracted."
            )

        return combined[:max_text_chars]

    def fetch_page(
        self,
        url,
        max_text_chars=30000,
        require_robots=True
    ):
        if require_robots and not self.robots_allowed(url):
            raise BrowserPolicyError(
                "robots.txt disallows this URL; skipped."
            )
        try:
            return self._fetch_cdp(url, max_text_chars)
        except BrowserFetchError:
            raise
        except Exception:
            # CDP browser unreachable or crashed: plain HTTP fallback.
            return self._fetch_http(url, max_text_chars)

    def _fetch_http(self, url, max_text_chars):
        try:
            response = requests.get(
                url, headers={"User-Agent": self.user_agent}, timeout=30
            )
        except requests.RequestException as exc:
            raise BrowserFetchError(f"HTTP fetch failed: {exc}") from exc
        soup = BeautifulSoup(response.text, "html.parser")
        links = _links_from(soup, response.url)
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = re.sub(r"\n\s*\n+", "\n\n", soup.get_text("\n")).strip()
        if not text:
            raise BrowserFetchError("No readable page content could be extracted.")
        return {
            "requested_url": url,
            "url": response.url,
            "title": soup.title.get_text(strip=True) if soup.title else "",
            "text": text[:max_text_chars],
            "status_code": response.status_code,
            "links": links,
            "fetched_via": "http",
        }

    def _fetch_cdp(self, url, max_text_chars):
        with sync_playwright() as p:

            browser = p.chromium.connect_over_cdp(
                self.cdp_url
            )

            context = (
                browser.contexts[0]
                if browser.contexts
                else browser.new_context(
                    user_agent=self.user_agent
                )
            )

            page = context.new_page()
            page.set_default_timeout(self.timeout_ms)

            try:
                response = page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=self.timeout_ms,
                )

                page.wait_for_timeout(1200)

                title = page.title()
                final_url = page.url

                text = self._extract_page_text(
                    page,
                    max_text_chars
                )

                status = (
                    response.status
                    if response
                    else None
                )

                try:
                    raw_links = page.eval_on_selector_all(
                        "a[href]",
                        "els => els.map(e => ({href: e.href, "
                        "text: (e.innerText || '').trim()}))",
                    )
                except Exception:
                    raw_links = []
                links, seen = [], set()
                for item in raw_links:
                    href = (item.get("href") or "").split("#")[0]
                    if href.startswith(("http://", "https://")) and href not in seen:
                        seen.add(href)
                        links.append({"url": href, "text": item.get("text", "")[:150]})

                return {
                    "requested_url": url,
                    "url": final_url,
                    "title": title,
                    "text": text,
                    "status_code": status,
                    "links": links,
                    "fetched_via": "obscura_cdp",
                }

            except PlaywrightTimeoutError as exc:
                raise BrowserFetchError(
                    f"Page loading or extraction timed out: {exc}"
                ) from exc

            finally:
                page.close()

                # Do not close the shared Obscura browser process.
