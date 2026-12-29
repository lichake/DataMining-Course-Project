#!/usr/bin/env python3
"""Collect Liepin search results through the public frontend search API.

The frontend creates the session pass-through form (including ckId), so this
script opens one normal Liepin page first, captures that request, then reuses
the same browser session for low-rate API pagination.  It never attempts to
bypass verification pages.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import secrets
import time
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse


DEFAULT_URL = (
    "https://www.liepin.com/zhaopin/?city=410&dq=410&currentPage=0&pageSize=40"
)
CITY_CODES = {
    "全国": "410", "北京": "010", "上海": "020", "天津": "030", "重庆": "040",
    "广州": "050020", "深圳": "050090", "苏州": "060080", "南京": "060020",
    "杭州": "070020", "大连": "210040", "成都": "280020", "武汉": "170020",
    "西安": "270020",
}
TAGS = {
    "财富中国500强": "qua_0004", "创新企业100强": "qua_0009", "制造业500强": "qua_0005",
    "专精特新企业": "qua_0003", "高新技术企业": "qua_0001", "独角兽": "qua_0008",
}

# Search by company name is a keyword search on Liepin and also returns
# recommended/unrelated companies.  These confirmed variants let the company
# mode retain the intended legal entity without broad fuzzy matching.
COMPANY_ALIASES = {
    "KK集团": "KK",
    "Manner咖啡": "Manner Coffee",
    "Soul": "Soul APP",
    "AGILE ROBOTS思灵机器人": "思灵机器人",
    "智谱华章": "北京智谱华章科技",
    "银河通用": "银河通用机器人",
    "昆仑芯科技": "昆仑芯",
    "星河动力航天": "星河动力",
    "云鲸智能": "云鲸智能（Narwal）",
    "科工火箭": "航天科工火箭技术有限公司",
    "卓驭科技": "卓驭",
    "思谋科技": "思谋科技（SmartMore）",
    "正浩创新": "正浩创新EcoFlow",
    "正泰安能": "正泰安能数字能源（浙江）股份有限公司",
}


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").replace("\xa0", " ")).strip()


def normalize_company(value: str) -> str:
    value = unicodedata.normalize("NFKC", clean(value)).lower()
    return "".join(char for char in value if char.isalnum())


def company_matches_target(company: str, shard_name: str) -> bool:
    if not shard_name.startswith("公司:"):
        return True
    target = clean(shard_name.split(":", 1)[1])
    expected = COMPANY_ALIASES.get(target, target)
    return normalize_company(company) in {normalize_company(target), normalize_company(expected)}


def safe_name(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]+", "_", clean(value)).strip("._") or "unknown"


def canonical(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))


def build_url(base: str, values: dict[str, str]) -> str:
    parsed = urlparse(base)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.update(values)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, urlencode(query), parsed.fragment))


def get_job_cards(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    if isinstance(data, dict):
        data = data.get("data", data)
    cards = data.get("jobCardList", []) if isinstance(data, dict) else []
    return cards if isinstance(cards, list) else []


def first_value(nodes: list[Any], keys: tuple[str, ...]) -> str:
    for node in nodes:
        if not isinstance(node, dict):
            continue
        for key in keys:
            value = node.get(key)
            if isinstance(value, (str, int, float)) and clean(value):
                return clean(value)
    return ""


def card_to_record(card: dict[str, Any], shard: str, page_no: int, source_url: str) -> dict[str, Any]:
    job = card.get("job") if isinstance(card.get("job"), dict) else card
    comp = card.get("comp") if isinstance(card.get("comp"), dict) else {}
    nodes = [job, card, comp]
    job_id = first_value(nodes, ("jobId", "job_id", "positionId", "id"))
    raw_url = first_value(nodes, ("link", "url", "jobLink", "jobUrl"))
    if "/job/" not in raw_url and job_id:
        raw_url = f"https://www.liepin.com/job/{job_id}.shtml"
    url = canonical(raw_url)
    title = first_value(nodes, ("jobTitle", "title", "jobName", "positionName", "name"))
    company = first_value([comp, card, job], ("compName", "companyName", "company", "name"))
    return {
        "url": url,
        "title": title,
        "company": company,
        "location": first_value(nodes, ("dqName", "cityName", "location", "address", "workCity", "city")),
        "salary": first_value(nodes, ("salary", "salaryDesc", "salaryName", "salaryText")),
        "experience": first_value(nodes, ("workYear", "workYearName", "experience")),
        "education": first_value(nodes, ("eduLevel", "eduLevelName", "education")),
        "industry": first_value([comp, card], ("compIndustry", "industry")),
        "company_scale": first_value([comp, card], ("compScale", "companyScale")),
        "company_stage": first_value([comp, card], ("compStage", "financeStage")),
        "company_id": first_value([comp, card], ("compId", "companyId")),
        "source": "liepin-api",
        "source_url": source_url,
        "shard": shard,
        "list_page": page_no,
        "raw_card": card,
    }


def target_names(path: Path, limit: int, existing: set[str]) -> list[str]:
    payload = read_json(path, {})
    rows = payload.get("companies", []) if isinstance(payload, dict) else []
    result: list[str] = []
    for row in rows:
        name = clean(row.get("name")) if isinstance(row, dict) else ""
        if not name or name in existing or name.lower() in {x.lower() for x in existing}:
            continue
        name = re.sub(r"\s*\[[^]]+\]\s*$", "", name).strip()
        if name and name not in result:
            result.append(name)
        if limit and len(result) >= limit:
            break
    return result


def make_shards(
    mode: str,
    company_file: Path | None,
    company_limit: int,
    existing: set[str],
) -> list[tuple[str, dict[str, str]]]:
    shards: list[tuple[str, dict[str, str]]] = []
    if mode in {"national", "broad"}:
        shards.append(("全国", {"city": "410", "dq": "410"}))
    if mode in {"tags", "broad"}:
        shards.extend((name, {"city": "410", "dq": "410", "compTag": code}) for name, code in TAGS.items())
    if mode in {"cities", "broad"}:
        shards.extend((name, {"city": code, "dq": code}) for name, code in CITY_CODES.items() if name != "全国")
    if mode in {"companies", "broad"}:
        if company_file is None or not company_file.is_file():
            raise ValueError("--company-file is required for companies or broad mode")
        shards.extend((f"公司:{name}", {"city": "410", "dq": "410", "key": name}) for name in target_names(company_file, company_limit, existing))
    return shards


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--output", default="output/liepin")
    parser.add_argument("--mode", choices=("national", "tags", "cities", "companies", "broad"), default="national")
    parser.add_argument("--company-file", default="", help="JSON file with a companies list")
    parser.add_argument("--company-limit", type=int, default=80)
    parser.add_argument("--start-shard", type=int, default=0)
    parser.add_argument("--max-pages", type=int, default=2)
    parser.add_argument("--max-details", type=int, default=0)
    parser.add_argument("--wait-ms", type=int, default=2500)
    parser.add_argument(
        "--initial-wait-ms",
        type=int,
        default=60000,
        help="maximum time to wait for the first successful frontend search response",
    )
    parser.add_argument("--detail-wait-ms", type=int, default=3500)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument(
        "--user-data-dir",
        default="",
        help="persistent Chromium profile directory for manual login/verification",
    )
    parser.add_argument("--no-details", action="store_true")
    args = parser.parse_args()

    from playwright.sync_api import sync_playwright

    helper_path = Path(__file__).with_name("crawl_liepin_search.py")
    spec = importlib.util.spec_from_file_location("liepin_search_helper", helper_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load Liepin detail helper")
    helper = importlib.util.module_from_spec(spec)
    import sys
    sys.modules["liepin_search_helper"] = helper
    spec.loader.exec_module(helper)

    root = Path(args.output).resolve()
    for name in ("lists", "details", "errors"):
        (root / name).mkdir(parents=True, exist_ok=True)
    existing = set()
    company_file = Path(args.company_file).resolve() if args.company_file else None
    shards = make_shards(args.mode, company_file, args.company_limit, existing)
    state = read_json(root / "state.json", {"shards": {}})

    with sync_playwright() as pw:
        browser = None
        context_kwargs = {
            "viewport": {"width": 1440, "height": 1000},
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
        }
        if args.user_data_dir:
            context = pw.chromium.launch_persistent_context(
                str(Path(args.user_data_dir).resolve()),
                headless=not args.headed,
                **context_kwargs,
            )
            page = context.pages[0] if context.pages else context.new_page()
        else:
            browser = pw.chromium.launch(headless=not args.headed)
            context = browser
            page = context.new_page(**context_kwargs)
        page.set_default_timeout(30000)
        captured: dict[str, Any] = {}

        def on_request(request: Any) -> None:
            if "pc-search-job" in request.url and "cond-init" not in request.url and request.post_data:
                try: captured["payload"] = json.loads(request.post_data)
                except json.JSONDecodeError: pass

        def on_response(response: Any) -> None:
            if "pc-search-job" in response.url and "cond-init" not in response.url:
                try:
                    value = response.json()
                    if isinstance(value, dict) and value.get("flag") == 1:
                        captured["response"] = value
                except Exception: pass

        page.on("request", on_request); page.on("response", on_response)
        # Navigate once per shard/page instead of replaying POST bodies.  This
        # mirrors the site's own URL-driven search flow and avoids the API
        # rejecting replayed initialization state with -1400.
        for index, (name, filters) in enumerate(shards[max(0, args.start_shard):], start=max(0, args.start_shard)):
            previous_state = state.get("shards", {}).get(name, {})
            if (
                isinstance(previous_state, dict)
                and previous_state.get("pages", 0) >= max(1, args.max_pages)
                and not previous_state.get("error")
            ):
                print(f"[{index + 1}/{len(shards)}] {name}: already complete, skip", flush=True)
                continue
            list_path = root / "lists" / f"{safe_name(name)}.json"
            detail_path = root / "details" / f"{safe_name(name)}.json"
            records = read_json(list_path, [])
            details = read_json(detail_path, [])
            seen = {canonical(str(x.get("url"))) for x in records if isinstance(x, dict) and x.get("url")}
            detail_seen = {canonical(str(x.get("url"))) for x in details if isinstance(x, dict) and x.get("url")}
            try:
                for page_no in range(max(1, args.max_pages)):
                    captured.clear()
                    target_url = build_url(
                        args.url,
                        {
                            **filters,
                            "currentPage": str(page_no),
                            "pageSize": "40",
                            "scene": "condition" if page_no == 0 else "page",
                            "ckId": secrets.token_hex(16),
                        },
                    )
                    try:
                        page.goto(target_url, wait_until="commit", timeout=60000)
                    except Exception as exc:
                        print(f"[{index + 1}/{len(shards)}] {name} page {page_no}: navigation warning: {exc}")
                    deadline = time.monotonic() + max(5000, args.initial_wait_ms) / 1000
                    while time.monotonic() < deadline and "response" not in captured:
                        page.wait_for_timeout(1000)
                    value = captured.get("response")
                    if not isinstance(value, dict) or value.get("flag") != 1:
                        raise RuntimeError(f"no successful search API response for {target_url}")
                    cards = get_job_cards(value)
                    if not cards:
                        break
                    for card in cards:
                        record = card_to_record(card, name, page_no, target_url)
                        if not company_matches_target(record["company"], name):
                            continue
                        if record["url"] and record["url"] not in seen:
                            records.append(record); seen.add(record["url"])
                    write_json(list_path, records)
                    state["shards"][name] = {"pages": page_no + 1, "jobs": len(records), "updated_at": time.time()}
                    write_json(root / "state.json", state)
                    time.sleep(max(0.5, args.wait_ms / 1000))
                if not args.no_details and args.max_details != 0:
                    candidates = [x for x in records if x.get("url") not in detail_seen][:args.max_details]
                    for record in candidates:
                        helper.navigate(page, record["url"], args.detail_wait_ms)
                        body = page.locator("body").inner_text()
                        if helper.is_shell_page(body):
                            raise RuntimeError(f"verification/empty shell at detail {record['url']}")
                        details.append(helper.extract_detail(page, record, helper.Shard(name, filters)))
                        detail_seen.add(record["url"]); write_json(detail_path, details)
                        time.sleep(max(0.5, args.detail_wait_ms / 1000))
            except Exception as exc:
                write_json(root / "errors" / f"{safe_name(name)}.json", {"shard": name, "error": str(exc), "at": time.time()})
                state["shards"][name] = {**state["shards"].get(name, {}), "error": str(exc), "updated_at": time.time()}
                write_json(root / "state.json", state)
                print(f"[{index + 1}/{len(shards)}] {name}: paused: {exc}")
            if index + 1 < len(shards): time.sleep(3)
        page.close(); context.close()
        if browser is not None:
            browser.close()
    print(json.dumps(helper.merge_outputs(root), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
