from __future__ import annotations

import logging
import os
from hashlib import sha256
from pathlib import Path
from typing import Any


LOG = logging.getLogger(__name__)


class BrowserUnavailable(RuntimeError):
    pass


class BrowserRenderer:
    def __init__(self, *, headless: bool = True, timeout_ms: int = 30_000) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms
        self._playwright = None
        self._browser = None
        self._context = None

    def start(self) -> None:
        if self._browser:
            return
        if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
            local_browsers = Path(__file__).resolve().parents[2] / ".playwright-browsers"
            if local_browsers.exists():
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(local_browsers)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise BrowserUnavailable(
                "Playwright is not installed. Run: uv sync && uv run playwright install chromium"
            ) from exc
        try:
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=self.headless)
            self._context = self._browser.new_context(
                locale="zh-CN",
                user_agent="JobResearchHub/0.1",
            )
        except Exception as exc:
            self.close()
            raise BrowserUnavailable(
                "Chromium is unavailable. Run: uv run playwright install chromium"
            ) from exc

    def close(self) -> None:
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()
        self._context = None
        self._browser = None
        self._playwright = None

    def __enter__(self) -> "BrowserRenderer":
        self.start()
        return self

    def __exit__(self, *_args) -> None:
        self.close()

    def render(
        self,
        url: str,
        *,
        scroll_rounds: int = 4,
        load_more_selector: str = "",
        wait_ms: int = 800,
    ) -> tuple[str, str]:
        self.start()
        assert self._context is not None
        page = self._context.new_page()
        page.set_default_timeout(self.timeout_ms)
        try:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(wait_ms)
            stable_rounds = 0
            last_height = 0
            for _ in range(max(0, scroll_rounds)):
                if load_more_selector:
                    button = page.locator(load_more_selector).first
                    if button.count() and button.is_visible():
                        button.click()
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(wait_ms)
                height = page.evaluate("document.body.scrollHeight")
                stable_rounds = stable_rounds + 1 if height == last_height else 0
                last_height = height
                if stable_rounds >= 2:
                    break
            return page.content(), page.url
        finally:
            page.close()

    def render_pages(
        self,
        url: str,
        *,
        max_pages: int,
        next_selector: str = "",
        scroll_rounds: int = 4,
        wait_ms: int = 800,
    ) -> list[tuple[str, str]]:
        self.start()
        assert self._context is not None
        page = self._context.new_page()
        page.set_default_timeout(self.timeout_ms)
        pages: list[tuple[str, str]] = []
        try:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_timeout(wait_ms)
            for _ in range(max(1, max_pages)):
                for _ in range(max(0, scroll_rounds)):
                    previous = page.evaluate("document.body.scrollHeight")
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    page.wait_for_timeout(wait_ms)
                    current = page.evaluate("document.body.scrollHeight")
                    if current == previous:
                        break
                pages.append((page.content(), page.url))
                selectors = [
                    next_selector,
                    "button:has-text('下一页')",
                    "a:has-text('下一页')",
                    "li:has-text('下一页')",
                    "button[aria-label='Next']",
                    "button[aria-label='下一页']",
                    "[class*='pagination-next']",
                    "[class*='paginationNext']",
                ]
                clicked = False
                before = page.content()
                for selector in (item for item in selectors if item):
                    locator = page.locator(selector)
                    for index in range(min(locator.count(), 4)):
                        candidate = locator.nth(index)
                        try:
                            disabled = candidate.get_attribute("aria-disabled") == "true"
                            classes = candidate.get_attribute("class") or ""
                            if (
                                candidate.is_visible()
                                and candidate.is_enabled()
                                and not disabled
                                and "disabled" not in classes.lower()
                            ):
                                candidate.click()
                                page.wait_for_timeout(wait_ms)
                                clicked = page.content() != before
                                if clicked:
                                    break
                        except Exception:
                            continue
                    if clicked:
                        break
                if not clicked:
                    break
            return pages
        finally:
            page.close()

    def capture_paginated_json(
        self,
        url: str,
        *,
        max_pages: int,
        next_selector: str = "",
        wait_ms: int = 1200,
    ) -> list[dict[str, Any]]:
        self.start()
        assert self._context is not None
        page = self._context.new_page()
        page.set_default_timeout(self.timeout_ms)
        payloads: list[dict[str, Any]] = []
        fingerprints: set[str] = set()

        def capture(response) -> None:
            if response.request.resource_type not in {"xhr", "fetch"}:
                return
            try:
                payload = response.json()
            except Exception:
                return
            if not isinstance(payload, dict):
                return
            body = response.body()
            marker = f"{response.url}\x1f{sha256(body).hexdigest()}"
            if marker not in fingerprints:
                fingerprints.add(marker)
                payloads.append(payload)

        page.on("response", capture)
        try:
            page.goto(url, wait_until="domcontentloaded")
            # Initial ATS bootstrapping can take several seconds before the
            # first list request is emitted; subsequent page requests are faster.
            page.wait_for_timeout(max(wait_ms, 5000))
            for _ in range(max(1, max_pages) - 1):
                selectors = [
                    next_selector,
                    "li:has-text('下一页')",
                    "button:has-text('下一页')",
                    "a:has-text('下一页')",
                    "button[aria-label='Next']",
                    "button[aria-label='下一页']",
                    "[class*='pagination-next']",
                    "[class*='paginationNext']",
                ]
                clicked = False
                before = page.content()
                payload_count_before = len(payloads)
                for selector in (item for item in selectors if item):
                    locator = page.locator(selector)
                    for index in range(min(locator.count(), 4)):
                        candidate = locator.nth(index)
                        try:
                            disabled = candidate.get_attribute("aria-disabled") == "true"
                            classes = candidate.get_attribute("class") or ""
                            if (
                                candidate.is_visible()
                                and candidate.is_enabled()
                                and not disabled
                                and "disabled" not in classes.lower()
                            ):
                                candidate.click()
                                # Some portals update the DOM asynchronously. Use
                                # the captured API response as the page-change signal
                                # when it arrives before the DOM snapshot changes.
                                for _ in range(max(1, int(wait_ms / 100))):
                                    page.wait_for_timeout(100)
                                    if len(payloads) > payload_count_before:
                                        break
                                clicked = len(payloads) > payload_count_before or page.content() != before
                                if clicked:
                                    break
                        except Exception:
                            continue
                    if clicked:
                        break
                if not clicked:
                    break
            page.wait_for_timeout(wait_ms)
            return payloads
        finally:
            page.close()
