
"""Connect to Obscura through Playwright CDP.

Robots policy is checked independently and fails closed.
No stealth, CAPTCHA solving, proxy rotation or access-control bypass.
"""

from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests
from playwright.sync_api import (
    sync_playwright,
    TimeoutError as PlaywrightTimeoutError,
)


class BrowserPolicyError(RuntimeError):
    pass


class BrowserFetchError(RuntimeError):
    pass


class ObscuraClient:

    def __init__(
        self,
        cdp_url,
        timeout_ms=30000,
        user_agent="UniScoutAIResearchBot/0.3"
    ):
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

            if response.status_code != 200:
                return False

            parser = RobotFileParser()
            parser.set_url(robots_url)
            parser.parse(response.text.splitlines())

            return parser.can_fetch(self.user_agent, url)

        except requests.RequestException:
            return False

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
                "Robots permission is unavailable or disallows "
                "this URL; skipped."
            )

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

                return {
                    "requested_url": url,
                    "url": final_url,
                    "title": title,
                    "text": text,
                    "status_code": status,
                }

            except PlaywrightTimeoutError as exc:
                raise BrowserFetchError(
                    f"Page loading or extraction timed out: {exc}"
                ) from exc

            finally:
                page.close()

                # Do not close the shared Obscura browser process.
