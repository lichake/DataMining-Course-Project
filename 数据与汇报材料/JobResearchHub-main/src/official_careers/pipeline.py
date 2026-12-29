from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from .api import scrape_api
from .browser import BrowserRenderer, BrowserUnavailable
from .extract import (
    allowed_url,
    discover_career_links,
    discover_next_links,
    extract_detail_text,
    extract_jobs,
)
from .http_client import HttpFetcher, RobotsDenied
from .models import AppConfig, CompanyConfig, Job
from .platforms import jobs_from_dji_payloads, jobs_from_feishu_payloads
from .report import deduplicate, load_raw_jobs, write_reports


LOG = logging.getLogger(__name__)


class Pipeline:
    def __init__(
        self,
        config: AppConfig,
        *,
        output_dir: str | Path | None = None,
        selected_companies: set[str] | None = None,
        browser_override: str | None = None,
        headed: bool = False,
    ) -> None:
        self.config = config
        self.output_dir = Path(output_dir or config.output_dir).resolve()
        self.selected_companies = selected_companies or set()
        self.browser_override = browser_override
        self.headed = headed
        defaults = config.defaults
        self.fetcher = HttpFetcher(
            timeout=float(defaults.get("timeout_seconds", 25)),
            delay_seconds=float(defaults.get("delay_seconds", 1.0)),
            retries=int(defaults.get("retries", 2)),
            respect_robots_txt=bool(defaults.get("respect_robots_txt", True)),
        )
        self.browser: BrowserRenderer | None = None

    def close(self) -> None:
        self.fetcher.close()
        if self.browser:
            self.browser.close()

    def __enter__(self) -> "Pipeline":
        return self

    def __exit__(self, *_args) -> None:
        self.close()

    @property
    def companies(self) -> list[CompanyConfig]:
        return [
            company
            for company in self.config.companies
            if company.enabled
            and (
                not self.selected_companies
                or company.name in self.selected_companies
                or company.key in self.selected_companies
            )
        ]

    def _options(self, company: CompanyConfig) -> dict[str, Any]:
        return {**self.config.defaults, **company.options}

    def _browser_mode(self, company: CompanyConfig) -> str:
        return self.browser_override or company.browser

    def _render(self, url: str, company: CompanyConfig) -> tuple[str, str]:
        self.fetcher.ensure_allowed(url)
        if not self.browser:
            self.browser = BrowserRenderer(headless=not self.headed)
        options = self._options(company)
        return self.browser.render(
            url,
            scroll_rounds=int(options.get("scroll_rounds", 5)),
            load_more_selector=str(company.selectors.get("load_more", "")),
            wait_ms=int(options.get("browser_wait_ms", 900)),
        )

    def _fetch_html(self, url: str, company: CompanyConfig) -> tuple[str, str]:
        if self._browser_mode(company) == "always" or company.adapter == "playwright":
            return self._render(url, company)
        return self.fetcher.get_text(url)

    def discover(self, *, force: bool = False) -> dict[str, Any]:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output = self.output_dir / "discovered.json"
        if output.exists() and not force:
            return json.loads(output.read_text(encoding="utf-8"))
        result: dict[str, Any] = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "companies": {},
        }
        for company in self.companies:
            entry = {"homepage": company.homepage, "career_urls": list(company.career_urls), "errors": []}
            if not entry["career_urls"]:
                try:
                    html, final_url = self._fetch_html(company.homepage, company)
                    entry["career_urls"] = [
                        url for url in discover_career_links(html, final_url) if allowed_url(url, company)
                    ]
                    if not entry["career_urls"] and self._browser_mode(company) == "fallback":
                        html, final_url = self._render(company.homepage, company)
                        entry["career_urls"] = [
                            url for url in discover_career_links(html, final_url) if allowed_url(url, company)
                        ]
                except (httpx.HTTPError, RobotsDenied, BrowserUnavailable, TimeoutError) as exc:
                    entry["errors"].append(str(exc))
            result["companies"][company.key] = entry
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    def _load_discovered(self) -> dict[str, Any]:
        path = self.output_dir / "discovered.json"
        return self.discover() if not path.exists() else json.loads(path.read_text(encoding="utf-8"))

    def _enrich_details(self, jobs: list[Job], company: CompanyConfig) -> None:
        options = self._options(company)
        if not bool(options.get("fetch_details", True)):
            return
        limit = min(int(options.get("max_details", 500)), len(jobs))
        for job in jobs[:limit]:
            if len(job.description) >= 120 or not job.url or job.url == job.source_url:
                continue
            if not allowed_url(job.url, company):
                continue
            try:
                html, final_url = self._fetch_html(job.url, company)
                detail_jobs = extract_jobs(html, company, final_url)
                match = next((item for item in detail_jobs if item.title == job.title), None)
                if match and len(match.description) > len(job.description):
                    job.description = match.description
                    job.requirements = match.requirements
                    job.apply_url = match.apply_url or job.apply_url
                else:
                    description, requirements = extract_detail_text(html, company.selectors)
                    job.description = description or job.description
                    job.requirements = requirements or job.requirements
            except (httpx.HTTPError, RobotsDenied, BrowserUnavailable, TimeoutError) as exc:
                LOG.warning("Detail failed for %s: %s", job.url, exc)

    def _scrape_web(self, company: CompanyConfig, start_urls: list[str]) -> tuple[list[Job], list[str]]:
        options = self._options(company)
        max_pages = int(options.get("max_pages", 30))
        max_jobs = int(options.get("max_jobs", 1000))
        queue = list(dict.fromkeys(start_urls))
        visited: set[str] = set()
        jobs: list[Job] = []
        errors: list[str] = []
        while queue and len(visited) < max_pages and len(jobs) < max_jobs:
            url = queue.pop(0)
            if url in visited or not allowed_url(url, company):
                continue
            visited.add(url)
            try:
                html, final_url = self._fetch_html(url, company)
                page_jobs = extract_jobs(html, company, final_url)
                if not page_jobs and self._browser_mode(company) == "fallback":
                    html, final_url = self._render(url, company)
                    page_jobs = extract_jobs(html, company, final_url)
                jobs.extend(page_jobs)
                next_selector = company.selectors.get("next", "")
                for next_url in discover_next_links(html, final_url, next_selector):
                    if next_url not in visited and allowed_url(next_url, company):
                        queue.append(next_url)
            except (httpx.HTTPError, RobotsDenied, BrowserUnavailable, TimeoutError) as exc:
                errors.append(f"{url}: {exc}")
        jobs = deduplicate(jobs)[:max_jobs]
        self._enrich_details(jobs, company)
        return jobs, errors

    def _scrape_browser_pages(
        self, company: CompanyConfig, start_urls: list[str]
    ) -> tuple[list[Job], list[str]]:
        options = self._options(company)
        max_pages = int(options.get("max_pages", 30))
        max_jobs = int(options.get("max_jobs", 1000))
        jobs: list[Job] = []
        errors: list[str] = []
        for url in start_urls:
            if not allowed_url(url, company):
                continue
            try:
                self.fetcher.ensure_allowed(url)
                if not self.browser:
                    self.browser = BrowserRenderer(headless=not self.headed)
                rendered_pages = self.browser.render_pages(
                    url,
                    max_pages=max_pages,
                    next_selector=company.selectors.get("next", ""),
                    scroll_rounds=int(options.get("scroll_rounds", 5)),
                    wait_ms=int(options.get("browser_wait_ms", 900)),
                )
                for html, final_url in rendered_pages:
                    jobs.extend(extract_jobs(html, company, final_url))
                    if len(jobs) >= max_jobs:
                        break
            except (RobotsDenied, BrowserUnavailable, TimeoutError) as exc:
                errors.append(f"{url}: {exc}")
        jobs = deduplicate(jobs)[:max_jobs]
        self._enrich_details(jobs, company)
        return jobs, errors

    def _scrape_structured_browser_api(
        self, company: CompanyConfig, start_urls: list[str]
    ) -> tuple[list[Job], list[str]]:
        options = self._options(company)
        max_pages = int(options.get("max_pages", 30))
        max_jobs = int(options.get("max_jobs", 1000))
        jobs: list[Job] = []
        errors: list[str] = []
        for url in start_urls:
            if not allowed_url(url, company):
                continue
            try:
                self.fetcher.ensure_allowed(url)
                if not self.browser:
                    self.browser = BrowserRenderer(headless=not self.headed)
                payloads = self.browser.capture_paginated_json(
                    url,
                    max_pages=max_pages,
                    next_selector=company.selectors.get("next", ""),
                    wait_ms=int(options.get("browser_wait_ms", 1200)),
                )
                if company.adapter == "feishu":
                    jobs.extend(jobs_from_feishu_payloads(payloads, company, url))
                else:
                    jobs.extend(jobs_from_dji_payloads(payloads, company, url))
            except (RobotsDenied, BrowserUnavailable, TimeoutError, ValueError) as exc:
                errors.append(f"{url}: {exc}")
        return deduplicate(jobs)[:max_jobs], errors

    def scrape(self, *, force: bool = False, fetch_details: bool | None = None) -> list[Job]:
        raw_dir = self.output_dir / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        discovered = self._load_discovered()
        all_jobs: list[Job] = []
        for company in self.companies:
            raw_path = raw_dir / f"{company.key}.json"
            if raw_path.exists() and not force:
                data = json.loads(raw_path.read_text(encoding="utf-8"))
                all_jobs.extend(Job.from_dict(item) for item in data.get("jobs", []))
                continue
            if fetch_details is not None:
                company.options = {**company.options, "fetch_details": fetch_details}
            options = self._options(company)
            errors: list[str] = []
            try:
                if company.adapter == "api" or company.api:
                    jobs = scrape_api(
                        company,
                        self.fetcher,
                        max_pages=int(options.get("max_pages", 30)),
                        max_jobs=int(options.get("max_jobs", 1000)),
                    )
                else:
                    entry = discovered.get("companies", {}).get(company.key, {})
                    urls = company.career_urls or entry.get("career_urls", []) or [company.homepage]
                    if company.adapter in {"feishu", "dji"}:
                        jobs, errors = self._scrape_structured_browser_api(company, urls)
                    elif company.adapter == "playwright-pages":
                        jobs, errors = self._scrape_browser_pages(company, urls)
                    else:
                        jobs, errors = self._scrape_web(company, urls)
            except Exception as exc:
                jobs = []
                errors.append(f"{type(exc).__name__}: {exc}")
            data = {
                "company": asdict(company),
                "scraped_at": datetime.now().isoformat(timespec="seconds"),
                "total": len(jobs),
                "errors": errors,
                "jobs": [job.to_dict() for job in jobs],
            }
            raw_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            all_jobs.extend(jobs)
        return deduplicate(all_jobs)

    def report(self) -> list[Job]:
        jobs = load_raw_jobs(self.output_dir / "raw")
        write_reports(self.output_dir, jobs)
        return jobs
