#!/usr/bin/env python3
"""Resumable Liepin search collector.

The search page is rendered by JavaScript, so list and detail pages are read
through Playwright.  This collector deliberately uses small, low-frequency
requests and stops a shard when Liepin serves a verification/empty shell.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


DEFAULT_URL = (
    "https://www.liepin.com/zhaopin/?city=410&dq=&pubTime=&currentPage=0&"
    "pageSize=40&key=&suggestTag=&workYearCode=&compId=&compName=&compTag=&"
    "industry=&salaryCode=&jobKind=&compScale=&compKind=&compStage=&eduLevel=&"
    "otherCity=&ckId=pwpfx3tiv7umkekyf9hq1g5ueqh2m0t9&"
    "skId=hdra74kfrtr74wi2n2vqz99gkshqxnab&"
    "fkId=pwpfx3tiv7umkekyf9hq1g5ueqh2m0t9&scene=condition&"
    "sfrom=search_job_pc&suggestId="
)

CITY_CODES = {
    "全国": "410", "北京": "010", "上海": "020", "天津": "030", "重庆": "040",
    "广州": "050020", "深圳": "050090", "苏州": "060080", "南京": "060020",
    "杭州": "070020", "大连": "210040", "成都": "280020", "武汉": "170020",
    "西安": "270020",
}
COMP_TAG_CODES = {
    "财富中国500强": "qua_0004", "创新企业100强": "qua_0009", "制造业500强": "qua_0005",
    "专精特新企业": "qua_0003", "高新技术企业": "qua_0001", "独角兽": "qua_0008",
}


@dataclass
class Shard:
    name: str
    params: dict[str, str] = field(default_factory=dict)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def clean(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\xa0", " ")).strip()


def safe_name(value: str) -> str:
    value = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]+", "_", value)
    return value.strip("._") or "unknown"


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def canonical_url(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))


def build_url(base: str, params: dict[str, str]) -> str:
    parsed = urlparse(base)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.update({k: str(v) for k, v in params.items()})
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, urlencode(query), parsed.fragment))


def is_shell_page(body: str) -> bool:
    text = clean(body).lower()
    if len(text) < 900:
        return True
    markers = ("验证码", "安全验证", "访问验证", "captcha", "verify you are human")
    return any(marker in text for marker in markers)


def navigate(page: Any, url: str, wait_ms: int) -> None:
    """Navigate once, retrying only transport timeouts with a long pause."""
    last: Exception | None = None
    for attempt in range(2):
        try:
            page.goto(url, wait_until="commit", timeout=30000)
            page.wait_for_timeout(wait_ms)
            return
        except Exception as exc:
            last = exc
            if attempt == 0 and ("TIMEOUT" in str(exc).upper() or "ERR_CONNECTION" in str(exc).upper()):
                time.sleep(8)
                continue
            raise
    if last:
        raise last


def locator_text(locator: Any, selector: str) -> str:
    try:
        return clean(locator.locator(selector).first.inner_text())
    except Exception:
        return ""


def extract_cards(page: Any, shard: Shard, page_no: int) -> list[dict[str, Any]]:
    cards = page.locator(".job-card-pc-container")
    records: list[dict[str, Any]] = []
    for index in range(cards.count()):
        card = cards.nth(index)
        try:
            link = card.locator("a[data-nick='job-detail-job-info']").first.get_attribute("href") or ""
        except Exception:
            link = ""
        link = canonical_url(link)
        if not link or "/job/" not in link:
            continue
        title = ""
        try:
            title = clean(card.locator(".ellipsis-1[title]").first.get_attribute("title"))
        except Exception:
            pass
        title = title or locator_text(card, ".job-detail-box .ellipsis-1")
        location = locator_text(card, "[class*='__9nJ']")
        location = location.strip("【】[]")
        salary = locator_text(card, "[class*='E8PWS']")
        meta = []
        try:
            meta = [clean(x) for x in card.locator("[class*='hJbMl']").all_inner_texts() if clean(x)]
        except Exception:
            pass
        company = locator_text(card, "[data-nick='job-detail-company-info'] [class*='K6Y1c']")
        company_meta = []
        try:
            company_meta = [clean(x) for x in card.locator("[data-nick='job-detail-company-info'] [class*='hFeAm'] span").all_inner_texts() if clean(x)]
        except Exception:
            pass
        recruiter = locator_text(card, "[class*='jHFC5']")
        active = locator_text(card, "[class*='WbQER']")
        records.append({
            "url": link, "title": title, "company": company, "location": location,
            "salary": salary, "experience": meta[0] if meta else "",
            "education": meta[1] if len(meta) > 1 else "", "company_tags": company_meta,
            "recruiter": recruiter, "recruiter_active": active,
            "source": "liepin", "source_url": page.url, "shard": shard.name,
            "filters": dict(shard.params), "list_page": page_no, "collected_at": now(),
        })
    return records


def section_between(text: str, start_markers: tuple[str, ...], end_markers: tuple[str, ...]) -> str:
    start = -1
    start_marker = ""
    for marker in start_markers:
        pos = text.find(marker)
        if pos >= 0 and (start < 0 or pos < start):
            start, start_marker = pos, marker
    if start < 0:
        return ""
    start += len(start_marker)
    end = len(text)
    for marker in end_markers:
        pos = text.find(marker, start)
        if pos >= 0:
            end = min(end, pos)
    return text[start:end].strip()


def extract_detail(page: Any, record: dict[str, Any], shard: Shard) -> dict[str, Any]:
    body = page.locator("body").inner_text()
    text = "\n".join(clean(line) for line in body.splitlines() if clean(line))
    intro = section_between(text, ("职位介绍",), ("其他信息", "公司简介", "猜你喜欢"))
    requirements = section_between(intro, ("任职要求", "职位要求", "岗位要求"), ())
    responsibilities = intro
    if requirements:
        responsibilities = intro[: intro.find(requirements)].strip()
    company_intro = section_between(text, ("公司简介",), ("查看全部", "猎聘温馨提示", "猜你喜欢"))
    title = ""
    try:
        title = clean(page.locator("h1").first.inner_text())
    except Exception:
        pass
    if not title:
        title = record.get("title", "")
    # Preserve the whole rendered text as evidence.  The structured slices are
    # convenience fields and are not used to discard a valid JD.
    return {
        **record,
        "title": title,
        "description": intro,
        "responsibilities": responsibilities,
        "requirements": requirements,
        "company_intro": company_intro,
        "detail_text": text,
        "detail_url": page.url,
        "detail_collected_at": now(),
        "has_jd": bool(intro or requirements),
        "detail_shard": shard.name,
    }


def default_shards(mode: str) -> list[Shard]:
    if mode == "national":
        return [Shard("全国", {"city": CITY_CODES["全国"], "dq": ""})]
    if mode == "tags":
        return [Shard(name, {"city": CITY_CODES["全国"], "dq": "", "compTag": code}) for name, code in COMP_TAG_CODES.items()]
    if mode == "cities":
        return [Shard(name, {"city": code, "dq": code}) for name, code in CITY_CODES.items()]
    # Broad mode intentionally avoids a full Cartesian product.  Tags and
    # cities partition the high-volume national result while deduplication
    # keeps the final dataset stable.
    return [Shard("全国", {"city": CITY_CODES["全国"], "dq": ""})] + default_shards("tags") + default_shards("cities")[1:]


def parse_shards(path: str | None, mode: str) -> list[Shard]:
    if not path:
        return default_shards(mode)
    payload = read_json(Path(path), [])
    result = []
    for item in payload if isinstance(payload, list) else []:
        if isinstance(item, dict):
            result.append(Shard(str(item.get("name") or item.get("key") or "shard"), {str(k): str(v) for k, v in item.get("params", {}).items()}))
    return result or default_shards(mode)


def merge_outputs(root: Path) -> dict[str, Any]:
    jobs: dict[str, dict[str, Any]] = {}
    for path in (root / "details").glob("*.json"):
        for item in read_json(path, []):
            if not isinstance(item, dict) or not item.get("url"):
                continue
            key = canonical_url(str(item["url"]))
            existing = jobs.get(key)
            if not existing or len(item.get("requirements", "")) + len(item.get("detail_text", "")) > len(existing.get("requirements", "")) + len(existing.get("detail_text", "")):
                jobs[key] = item
    for path in (root / "lists").glob("*.json"):
        for item in read_json(path, []):
            if not isinstance(item, dict) or not item.get("url"):
                continue
            jobs.setdefault(canonical_url(str(item["url"])), item)
    values = sorted(jobs.values(), key=lambda x: (x.get("company", ""), x.get("title", ""), x.get("url", "")))
    write_json(root / "all_jobs.json", values)
    with (root / "all_jobs.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        fields = ["title", "company", "location", "salary", "experience", "education", "url", "shard", "has_jd", "requirements", "responsibilities", "company_intro"]
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(values)
    lines = ["# 猎聘搜索岗位", "", f"- 生成时间：`{now()}`", f"- 去重岗位：`{len(values)}`", "- 说明：详情页成功读取的岗位保留完整渲染文本；列表页未成功访问详情的岗位不会被删除。", ""]
    by_company: dict[str, list[dict[str, Any]]] = {}
    for item in values:
        by_company.setdefault(item.get("company") or "未识别公司", []).append(item)
    for company, items in by_company.items():
        lines += [f"## {company}", ""]
        for item in items:
            lines += [f"### {item.get('title') or '未命名岗位'}", f"- 地点：{item.get('location', '')}", f"- 薪资：{item.get('salary', '')}", f"- 经验：{item.get('experience', '')}", f"- 学历：{item.get('education', '')}", f"- 来源分片：{item.get('shard', '')}", f"- 原始链接：{item.get('url', '')}", ""]
            if item.get("requirements"):
                lines += ["#### 任职要求", "", item["requirements"], ""]
            elif item.get("description"):
                lines += ["#### 职位介绍", "", item["description"], ""]
    (root / "jobs.md").write_text("\n".join(lines), encoding="utf-8")
    summary = {"generated_at": now(), "jobs": len(values), "with_jd": sum(bool(x.get("has_jd")) for x in values), "companies": len(by_company)}
    write_json(root / "summary.json", summary)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--output", default="output/liepin-browser")
    parser.add_argument("--mode", choices=("national", "tags", "cities", "broad"), default="national")
    parser.add_argument("--shards-json")
    parser.add_argument("--start-shard", type=int, default=0)
    parser.add_argument("--max-pages", type=int, default=1)
    parser.add_argument("--max-details", type=int, default=3)
    parser.add_argument("--page-wait-ms", type=int, default=2500)
    parser.add_argument("--detail-wait-ms", type=int, default=3500)
    parser.add_argument("--headful", action="store_true")
    parser.add_argument("--profile-dir", default="output/.profiles/liepin")
    parser.add_argument("--no-details", action="store_true")
    args = parser.parse_args()
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        print('Playwright is required. Run: python -m pip install -e ".[browser]"', file=sys.stderr)
        raise SystemExit(2) from exc

    root = Path(args.output).resolve(); (root / "lists").mkdir(parents=True, exist_ok=True); (root / "details").mkdir(parents=True, exist_ok=True); (root / "errors").mkdir(parents=True, exist_ok=True)
    shards = parse_shards(args.shards_json, args.mode)
    state = read_json(root / "state.json", {"shards": {}})
    with sync_playwright() as pw:
        context = pw.chromium.launch_persistent_context(
            str(Path(args.profile_dir).resolve()),
            headless=not args.headful,
            viewport={"width": 1440, "height": 1000},
        )
        list_page = context.pages[0] if context.pages else context.new_page()
        list_page.set_default_timeout(30000)
        detail_page = context.new_page(); detail_page.set_default_timeout(30000)
        for shard in shards[max(0, args.start_shard):]:
            shard_key = safe_name(shard.name)
            list_path = root / "lists" / f"{shard_key}.json"
            detail_path = root / "details" / f"{shard_key}.json"
            records = read_json(list_path, [])
            existing_details = read_json(detail_path, [])
            seen = {canonical_url(str(x.get("url"))) for x in records if isinstance(x, dict) and x.get("url")}
            detail_seen = {canonical_url(str(x.get("url"))) for x in existing_details if isinstance(x, dict) and x.get("url")}
            try:
                for page_no in range(max(1, args.max_pages)):
                    url = build_url(args.url, {**shard.params, "currentPage": str(page_no), "pageSize": "40"})
                    print(f"[{shard.name}] list page {page_no + 1}/{args.max_pages}", flush=True)
                    navigate(list_page, url, args.page_wait_ms)
                    body = list_page.locator("body").inner_text()
                    if is_shell_page(body):
                        raise RuntimeError(f"verification/empty shell at page {page_no + 1}, url={list_page.url}")
                    cards = extract_cards(list_page, shard, page_no)
                    if not cards:
                        raise RuntimeError(f"no job cards at page {page_no + 1}, url={list_page.url}")
                    for record in cards:
                        key = canonical_url(record["url"])
                        if key not in seen:
                            records.append(record); seen.add(key)
                    write_json(list_path, records)
                    state["shards"][shard.name] = {"list_pages": page_no + 1, "list_jobs": len(records), "updated_at": now(), "url": list_page.url}
                    write_json(root / "state.json", state)
                    if page_no + 1 < args.max_pages:
                        time.sleep(max(0.5, args.page_wait_ms / 1000))
                if not args.no_details:
                    candidates = [x for x in records if canonical_url(str(x.get("url"))) not in detail_seen]
                    if args.max_details == 0:
                        candidates = []
                    elif args.max_details > 0:
                        candidates = candidates[:args.max_details]
                    for idx, record in enumerate(candidates, 1):
                        print(f"[{shard.name}] detail {idx}/{len(candidates)} {record.get('title', '')}", flush=True)
                        navigate(detail_page, record["url"], args.detail_wait_ms)
                        body = detail_page.locator("body").inner_text()
                        if is_shell_page(body):
                            raise RuntimeError(f"verification/empty shell at detail {record['url']}")
                        existing_details.append(extract_detail(detail_page, record, shard)); detail_seen.add(canonical_url(record["url"]))
                        write_json(detail_path, existing_details)
                        time.sleep(max(0.5, args.detail_wait_ms / 1000))
            except Exception as exc:
                error = {"shard": shard.name, "error": str(exc), "url": list_page.url, "at": now()}
                write_json(root / "errors" / f"{shard_key}.json", error)
                state["shards"][shard.name] = {**state["shards"].get(shard.name, {}), "error": str(exc), "updated_at": now()}
                write_json(root / "state.json", state)
                print(f"[{shard.name}] paused: {exc}", file=sys.stderr, flush=True)
            time.sleep(3)
        list_page.close(); detail_page.close(); context.close()
    print(json.dumps(merge_outputs(root), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
