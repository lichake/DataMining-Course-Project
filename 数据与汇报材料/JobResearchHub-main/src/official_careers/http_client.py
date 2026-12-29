from __future__ import annotations

import logging
import time
from collections import defaultdict
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx


LOG = logging.getLogger(__name__)


class RobotsDenied(RuntimeError):
    pass


class HttpFetcher:
    def __init__(
        self,
        *,
        timeout: float = 25.0,
        delay_seconds: float = 1.0,
        retries: int = 2,
        respect_robots_txt: bool = True,
        user_agent: str = "OfficialCareersScraper/0.1 (+personal job research)",
    ) -> None:
        self.delay_seconds = max(0.0, delay_seconds)
        self.retries = max(0, retries)
        self.respect_robots_txt = respect_robots_txt
        self.user_agent = user_agent
        self._last_request: dict[str, float] = defaultdict(float)
        self._robots: dict[str, RobotFileParser] = {}
        self.client = httpx.Client(
            follow_redirects=True,
            timeout=timeout,
            headers={
                "User-Agent": user_agent,
                "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.7",
            },
        )

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> "HttpFetcher":
        return self

    def __exit__(self, *_args) -> None:
        self.close()

    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc.lower()
        elapsed = time.monotonic() - self._last_request[host]
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)
        self._last_request[host] = time.monotonic()

    def _robot_parser(self, url: str) -> RobotFileParser:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots:
            parser = RobotFileParser(f"{origin}/robots.txt")
            try:
                self._throttle(parser.url)
                response = self.client.get(parser.url)
                if response.status_code < 400:
                    parser.parse(response.text.splitlines())
                else:
                    parser.parse([])
            except httpx.HTTPError:
                parser.parse([])
            self._robots[origin] = parser
        return self._robots[origin]

    def _check_robots(self, url: str) -> None:
        if not self.respect_robots_txt:
            return
        if not self._robot_parser(url).can_fetch(self.user_agent, url):
            raise RobotsDenied(f"robots.txt disallows: {url}")

    def ensure_allowed(self, url: str) -> None:
        self._check_robots(url)

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        self._check_robots(url)
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                self._throttle(url)
                response = self.client.request(method, url, **kwargs)
                if response.status_code in {429, 500, 502, 503, 504} and attempt < self.retries:
                    time.sleep(2 ** attempt)
                    continue
                response.raise_for_status()
                return response
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(2 ** attempt)
        assert last_error is not None
        raise last_error

    def get_text(self, url: str) -> tuple[str, str]:
        response = self.request("GET", url)
        return response.text, str(response.url)

    def get_json(self, url: str, *, method: str = "GET", **kwargs):
        return self.request(method, url, **kwargs).json()
