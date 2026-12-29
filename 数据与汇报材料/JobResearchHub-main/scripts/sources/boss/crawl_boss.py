#!/usr/bin/env python3
"""Collect public BOSS job lists and complete JDs with a user-controlled browser session."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urljoin, urlparse, urlunparse


BASE_URL = "https://www.zhipin.com"
SEARCH_URL = f"{BASE_URL}/web/geek/job"
BLOCK_MARKERS = (
    "安全验证",
    "访问验证",
    "验证码",
    "访问过于频繁",
    "行为异常",
    "captcha",
    "verify you are human",
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\xa0", " ")).strip()


def safe_name(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]+", "_", clean(value)).strip("._") or "query"


def canonical_url(value: str) -> str:
    parsed = urlparse(value)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def is_blocked(body_text: str) -> bool:
    folded = body_text.casefold()
    return any(marker.casefold() in folded for marker in BLOCK_MARKERS)


def locator_text(root: Any, selector: str) -> str:
    locator = root.locator(selector)
    if not locator.count():
        return ""
    try:
        return clean(locator.first.inner_text(timeout=2_000))
    except Exception:
        return ""


def extract_cards(page: Any, query: str, page_number: int) -> list[dict[str, Any]]:
    cards = page.locator(".job-card-wrapper, .job-card-box, li.job-card-wrapper")
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index in range(cards.count()):
        card = cards.nth(index)
        anchor = card.locator("a[href*='/job_detail/']")
        if not anchor.count():
            continue
        href = clean(anchor.first.get_attribute("href"))
        url = canonical_url(urljoin(BASE_URL, href))
        title = locator_text(card, ".job-name") or locator_text(anchor.first, "span")
        if not url or not title or url in seen:
            continue
        seen.add(url)
        records.append(
            {
                "record_id": safe_name(urlparse(url).path.rsplit("/", 1)[-1]),
                "title": title,
                "company_name": locator_text(card, ".company-name"),
                "locations": [locator_text(card, ".job-area")],
                "salary": {"display": locator_text(card, ".salary")},
                "tags": [
                    clean(value)
                    for value in card.locator(".tag-list li, .job-card-footer li").all_inner_texts()
                    if clean(value)
                ],
                "full_jd": "",
                "source": {
                    "platform": "boss",
                    "record_type": "browser-list",
                    "url": url,
                    "collected_at": now(),
                },
                "query": query,
                "list_page": page_number,
            }
        )
    return records


def extract_complete_jd(page: Any, record: dict[str, Any]) -> dict[str, Any]:
    selectors = (
        ".job-sec-text",
        ".job-detail-section",
        ".job-detail",
        "[class*='job-detail']",
    )
    sections: list[str] = []
    for selector in selectors:
        locator = page.locator(selector)
        for index in range(locator.count()):
            try:
                text = locator.nth(index).inner_text(timeout=2_000).strip()
            except Exception:
                continue
            if len(clean(text)) >= 20 and text not in sections:
                sections.append(text)
        if sections:
            break
    full_jd = "\n\n".join(sections).strip()
    if not full_jd:
        raise RuntimeError(f"complete JD not found: {record['source']['url']}")
    result = dict(record)
    result["full_jd"] = full_jd
    result["source"] = {
        **record["source"],
        "record_type": "browser-detail",
        "collected_at": now(),
    }
    return result


def merge_outputs(root: Path) -> dict[str, Any]:
    records: dict[str, dict[str, Any]] = {}
    for path in sorted((root / "lists").glob("*.json")):
        for record in read_json(path, []):
            if isinstance(record, dict) and record.get("source", {}).get("url"):
                records[canonical_url(record["source"]["url"])] = record
    for path in sorted((root / "details").glob("*.json")):
        for record in read_json(path, []):
            if isinstance(record, dict) and record.get("source", {}).get("url"):
                records[canonical_url(record["source"]["url"])] = record
    jobs = sorted(records.values(), key=lambda item: (item.get("company_name", ""), item.get("title", "")))
    write_json(root / "all_jobs.json", jobs)
    summary = {
        "generated_at": now(),
        "jobs": len(jobs),
        "jobs_with_full_jd": sum(bool(job.get("full_jd")) for job in jobs),
        "companies": len({job.get("company_name") for job in jobs if job.get("company_name")}),
    }
    write_json(root / "summary.json", summary)
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", action="append", required=True, help="Search keyword; repeatable")
    parser.add_argument("--city", default="100010000", help="BOSS city code")
    parser.add_argument("--output", default="output/boss")
    parser.add_argument("--profile-dir", default="output/.profiles/boss")
    parser.add_argument("--max-pages", type=int, default=1)
    parser.add_argument("--max-details", type=int, default=20, help="0 skips detail pages")
    parser.add_argument("--wait-ms", type=int, default=3_000)
    parser.add_argument("--detail-wait-ms", type=int, default=4_000)
    parser.add_argument(
        "--login-wait-seconds",
        type=int,
        default=0,
        help="Headed-mode pause on the home page for manual login",
    )
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--force", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.max_pages < 1 or args.max_details < 0:
        raise SystemExit("--max-pages must be positive and --max-details cannot be negative")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('Playwright is required. Run: python -m pip install -e ".[browser]"', file=sys.stderr)
        return 2

    root = Path(args.output).resolve()
    for name in ("lists", "details", "errors"):
        (root / name).mkdir(parents=True, exist_ok=True)
    state = read_json(root / "state.json", {"queries": {}})

    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            str(Path(args.profile_dir).resolve()),
            headless=args.headless,
            viewport={"width": 1440, "height": 1000},
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.set_default_timeout(30_000)
        detail_page = context.new_page()
        detail_page.set_default_timeout(30_000)
        try:
            if args.login_wait_seconds:
                page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60_000)
                print(f"Complete login in the browser; waiting {args.login_wait_seconds}s", flush=True)
                page.wait_for_timeout(args.login_wait_seconds * 1_000)

            for query in args.query:
                key = safe_name(query)
                previous = state.get("queries", {}).get(query, {})
                if not args.force and previous.get("pages", 0) >= args.max_pages and not previous.get("error"):
                    print(f"[{query}] already complete, skip", flush=True)
                    continue
                list_path = root / "lists" / f"{key}.json"
                detail_path = root / "details" / f"{key}.json"
                records = read_json(list_path, [])
                details = read_json(detail_path, [])
                seen = {
                    canonical_url(item.get("source", {}).get("url", ""))
                    for item in records
                    if isinstance(item, dict)
                }
                detail_seen = {
                    canonical_url(item.get("source", {}).get("url", ""))
                    for item in details
                    if isinstance(item, dict)
                }
                try:
                    for page_number in range(1, args.max_pages + 1):
                        url = f"{SEARCH_URL}?{urlencode({'query': query, 'city': args.city, 'page': page_number})}"
                        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
                        page.wait_for_timeout(args.wait_ms)
                        body = page.locator("body").inner_text()
                        if is_blocked(body):
                            raise RuntimeError(f"verification page detected: {page.url}")
                        page_records = extract_cards(page, query, page_number)
                        if not page_records:
                            raise RuntimeError(f"no job cards found: {page.url}")
                        for record in page_records:
                            url_key = canonical_url(record["source"]["url"])
                            if url_key not in seen:
                                records.append(record)
                                seen.add(url_key)
                        write_json(list_path, records)
                        state.setdefault("queries", {})[query] = {
                            "pages": page_number,
                            "jobs": len(records),
                            "updated_at": now(),
                        }
                        write_json(root / "state.json", state)

                    candidates = [
                        record
                        for record in records
                        if canonical_url(record["source"]["url"]) not in detail_seen
                    ][: args.max_details]
                    for index, record in enumerate(candidates, start=1):
                        print(f"[{query}] detail {index}/{len(candidates)} {record['title']}", flush=True)
                        detail_page.goto(
                            record["source"]["url"],
                            wait_until="domcontentloaded",
                            timeout=60_000,
                        )
                        detail_page.wait_for_timeout(args.detail_wait_ms)
                        body = detail_page.locator("body").inner_text()
                        if is_blocked(body):
                            raise RuntimeError(
                                f"verification page detected: {detail_page.url}"
                            )
                        details.append(extract_complete_jd(detail_page, record))
                        detail_seen.add(canonical_url(record["source"]["url"]))
                        write_json(detail_path, details)
                        time.sleep(max(0.5, args.detail_wait_ms / 1_000))
                    state["queries"][query].pop("error", None)
                except Exception as exc:
                    error = {"query": query, "error": str(exc), "url": page.url, "at": now()}
                    write_json(root / "errors" / f"{key}.json", error)
                    state.setdefault("queries", {})[query] = {
                        **state.get("queries", {}).get(query, {}),
                        "error": str(exc),
                        "updated_at": now(),
                    }
                    write_json(root / "state.json", state)
                    print(f"[{query}] paused: {exc}", file=sys.stderr, flush=True)
                time.sleep(3)
        finally:
            detail_page.close()
            page.close()
            context.close()

    print(json.dumps(merge_outputs(root), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
