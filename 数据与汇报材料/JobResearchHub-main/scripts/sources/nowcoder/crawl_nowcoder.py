from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import html
import json
import logging
import os
import random
import re
import shutil
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable


SCHEDULE_PAGE_URL = "https://www.nowcoder.com/jobs/school/schedule"
SCHEDULE_API = "https://www.nowcoder.com/np-api/u/school-schedule/list-card"
COMPANY_PAGE_URL = "https://www.nowcoder.com/enterprise/{company_id}?pageSource=5001"
COMPANY_JOBS_API = "https://nowpick.nowcoder.com/u/company/job/list/v2"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/150.0.0.0 Safari/537.36"
)
LOG = logging.getLogger("nowcoder_school")
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class CrawlError(RuntimeError):
    pass


class _HTMLTextExtractor(HTMLParser):
    BLOCK_TAGS = {
        "address", "article", "aside", "blockquote", "br", "div", "footer",
        "h1", "h2", "h3", "h4", "h5", "h6", "header", "li", "main", "p",
        "section", "table", "td", "th", "tr", "ul", "ol",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def text(self) -> str:
        raw = html.unescape("".join(self.parts)).replace("\u00a0", " ")
        lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in raw.split("\n")]
        compact: list[str] = []
        for line in lines:
            if line:
                compact.append(line)
            elif compact and compact[-1] != "":
                compact.append("")
        return "\n".join(compact).strip()


def html_to_text(value: Any) -> str:
    if not value:
        return ""
    parser = _HTMLTextExtractor()
    parser.feed(str(value))
    parser.close()
    return parser.text()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(value, encoding="utf-8")
    for attempt in range(10):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.05 * (attempt + 1))


def write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2))


def load_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def safe_name(value: Any, limit: int = 80) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(value or "unknown"))
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._")
    return (cleaned or "unknown")[:limit]


def parse_ext(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str) or not value.strip():
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {"unparsed": value}
    return parsed if isinstance(parsed, dict) else {"value": parsed}


def stable_job_id(company_id: Any, item: dict[str, Any]) -> str:
    data = item.get("data") if isinstance(item.get("data"), dict) else item
    identifier = data.get("jobId") or data.get("id") or data.get("entityId")
    if identifier not in (None, "", 0):
        return str(identifier)
    stable = "\x1f".join(
        str(part or "")
        for part in (
            company_id,
            data.get("jobTitle") or data.get("jobName"),
            data.get("city") or data.get("jobCity"),
            data.get("description") or data.get("ext"),
        )
    )
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()[:24]


def normalize_job(item: dict[str, Any], fallback_company: dict[str, Any]) -> dict[str, Any]:
    data = item.get("data") if isinstance(item.get("data"), dict) else item
    company_id = data.get("companyId") or fallback_company.get("company_id")
    company_name = (
        data.get("companyName")
        or (data.get("recommendInternCompany") or {}).get("companyName")
        or fallback_company.get("company_name")
        or ""
    )
    ext = parse_ext(data.get("ext"))
    description_html = str(data.get("description") or "")
    description_text = html_to_text(description_html)
    responsibilities = str(ext.get("infos") or "").strip()
    requirements = str(ext.get("requirements") or "").strip()
    jd_parts = []
    if description_text:
        jd_parts.append(description_text)
    if responsibilities and responsibilities not in description_text:
        jd_parts.append(f"工作职责\n{responsibilities}")
    if requirements and requirements not in description_text:
        jd_parts.append(f"任职要求\n{requirements}")
    full_jd = "\n\n".join(jd_parts).strip()

    salary = data.get("salary") or data.get("salaryShow") or ""
    if not salary and data.get("salaryMin") is not None and data.get("salaryMax") is not None:
        salary = f"{data.get('salaryMin')}-{data.get('salaryMax')}"
        if data.get("salaryMonth"):
            salary += f"K*{data.get('salaryMonth')}"

    city_list = data.get("jobCityList")
    if not isinstance(city_list, list):
        city_list = [data.get("city") or data.get("jobCity")] if data.get("city") or data.get("jobCity") else []

    job_id = stable_job_id(company_id, item)
    numeric_id = data.get("id")
    detail_url = f"https://www.nowcoder.com/jobs/detail/{numeric_id}" if numeric_id else ""
    return {
        "job_id": job_id,
        "numeric_id": numeric_id,
        "external_job_id": data.get("jobId"),
        "company_id": company_id,
        "company_name": company_name,
        "job_title": data.get("jobTitle") or data.get("jobName") or "",
        "cities": city_list,
        "job_address": data.get("jobAddress") or "",
        "salary": salary,
        "salary_type": data.get("salaryType"),
        "salary_min": data.get("salaryMin"),
        "salary_max": data.get("salaryMax"),
        "salary_months": data.get("salaryMonth"),
        "education": data.get("education") or data.get("eduLevel"),
        "graduation_year": data.get("graduationYear") or "",
        "recruit_type": data.get("recruitType"),
        "industry": data.get("industry") or data.get("industryName") or "",
        "company_scale": data.get("scale") or (data.get("recommendInternCompany") or {}).get("personScales") or "",
        "financing": data.get("financing") or data.get("companyFinancing") or "",
        "platform": data.get("platform") or "",
        "skills": data.get("skills") or data.get("jobKeys") or [],
        "deliver_begin": data.get("deliverBegin"),
        "deliver_end": data.get("deliverEnd"),
        "create_time": data.get("createTime"),
        "update_time": data.get("updateTime"),
        "refresh_time": data.get("refreshTime"),
        "responsibilities": responsibilities,
        "requirements": requirements,
        "description_html": description_html,
        "description_text": description_text,
        "full_jd": full_jd,
        "nowcoder_url": detail_url,
        "router": data.get("router") or data.get("redirectExternalUrl") or "",
        "record_type": item.get("rc_type"),
        "raw": item,
    }


class RateLimiter:
    def __init__(self, requests_per_second: float) -> None:
        self.interval = 1.0 / max(0.1, requests_per_second)
        self.lock = asyncio.Lock()
        self.next_request = 0.0

    async def wait(self) -> None:
        async with self.lock:
            now = time.monotonic()
            if now < self.next_request:
                await asyncio.sleep(self.next_request - now)
            self.next_request = time.monotonic() + self.interval


class NowcoderClient:
    def __init__(self, request: Any, *, requests_per_second: float, retries: int = 5) -> None:
        self.request = request
        self.retries = retries
        self.limiter = RateLimiter(requests_per_second)

    async def post_json(self, url: str, form: dict[str, Any], *, referer: str) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            await self.limiter.wait()
            try:
                response = await self.request.post(
                    url,
                    form={key: str(value) for key, value in form.items()},
                    headers={
                        "Accept": "application/json, text/plain, */*",
                        "Referer": referer,
                        "X-Requested-With": "XMLHttpRequest",
                    },
                    timeout=45_000,
                )
                status = response.status
                if status == 429 or status >= 500:
                    raise CrawlError(f"HTTP {status}")
                if status >= 400:
                    raise CrawlError(f"HTTP {status}: {(await response.text())[:300]}")
                payload = await response.json()
                if not isinstance(payload, dict) or payload.get("code") != 0:
                    raise CrawlError(f"API error: {payload!r}")
                if not isinstance(payload.get("data"), dict):
                    raise CrawlError("API response has no data object")
                return payload
            except Exception as exc:
                last_error = exc
                if attempt >= self.retries:
                    break
                delay = min(30.0, (2**attempt) + random.random())
                LOG.warning("Request failed (%s), retrying in %.1fs", exc, delay)
                await asyncio.sleep(delay)
        raise CrawlError(f"Request failed after {self.retries + 1} attempts: {last_error}")


def schedule_page_path(output_dir: Path, page: int) -> Path:
    return output_dir / "raw" / "schedules" / f"page_{page:04d}.json"


async def fetch_schedules(
    client: NowcoderClient,
    output_dir: Path,
    *,
    tab: int,
    page_size: int,
    concurrency: int,
    force: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    form = {"query": "", "propertyId": "", "page": 1, "pageSize": page_size, "tab": tab}
    first = await client.post_json(SCHEDULE_API, form, referer=SCHEDULE_PAGE_URL)
    write_json(schedule_page_path(output_dir, 1), first)
    data = first["data"]
    total_count = int(data.get("totalCount") or 0)
    total_pages = int(data.get("totalPage") or 0)
    LOG.info("Schedule scope: %s records across %s pages", total_count, total_pages)
    semaphore = asyncio.Semaphore(max(1, concurrency))

    async def fetch_page(page: int) -> None:
        path = schedule_page_path(output_dir, page)
        if path.exists() and not force:
            cached = load_json(path)
            cached_data = cached.get("data", {}) if isinstance(cached, dict) else {}
            if int(cached_data.get("currentPage") or 0) == page:
                return
        async with semaphore:
            payload = await client.post_json(
                SCHEDULE_API,
                {**form, "page": page},
                referer=SCHEDULE_PAGE_URL,
            )
            if int(payload["data"].get("currentPage") or 0) != page:
                raise CrawlError(f"Schedule page mismatch: requested {page}")
            write_json(path, payload)

    if total_pages > 1:
        await asyncio.gather(*(fetch_page(page) for page in range(2, total_pages + 1)))

    records: list[dict[str, Any]] = []
    missing_pages: list[int] = []
    for page in range(1, total_pages + 1):
        payload = load_json(schedule_page_path(output_dir, page), {})
        page_data = payload.get("data", {}) if isinstance(payload, dict) else {}
        if int(page_data.get("currentPage") or 0) != page:
            missing_pages.append(page)
            continue
        page_records = page_data.get("datas", [])
        if not isinstance(page_records, list):
            missing_pages.append(page)
            continue
        records.extend(item for item in page_records if isinstance(item, dict))
    if missing_pages:
        raise CrawlError(f"Missing or invalid schedule pages: {missing_pages[:20]}")
    if len(records) != total_count:
        raise CrawlError(f"Schedule count mismatch: API={total_count}, saved={len(records)}")

    verification = await client.post_json(SCHEDULE_API, form, referer=SCHEDULE_PAGE_URL)
    verification_total = int(verification["data"].get("totalCount") or 0)
    verification_pages = int(verification["data"].get("totalPage") or 0)
    consistency = verification_total == total_count and verification_pages == total_pages
    metadata = {
        "tab": tab,
        "page_size": page_size,
        "total_count": total_count,
        "total_pages": total_pages,
        "verification_total_count": verification_total,
        "verification_total_pages": verification_pages,
        "snapshot_consistent": consistency,
        "fetched_at": utc_now(),
    }
    write_json(output_dir / "raw" / "schedules" / "metadata.json", metadata)
    if not consistency:
        LOG.warning("Schedule changed during collection; raw pages are retained and marked inconsistent")
    return records, metadata


def group_schedules(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for record in records:
        company_id = record.get("companyId")
        name = str(record.get("name") or "")
        key = schedule_company_key(record)
        entry = grouped.setdefault(
            key,
            {
                "company_key": key,
                "company_id": company_id,
                "company_name": name,
                "schedules": [],
                "latest_update_time": 0,
            },
        )
        entry["schedules"].append(record)
        update_time = int(record.get("updateTime") or record.get("wangshenUpdateTime") or 0)
        entry["latest_update_time"] = max(entry["latest_update_time"], update_time)
        if update_time == entry["latest_update_time"] and name:
            entry["company_name"] = name
    return sorted(grouped.values(), key=lambda item: item["latest_update_time"], reverse=True)


def schedule_company_key(record: dict[str, Any]) -> str:
    company_id = record.get("companyId")
    if company_id not in (None, ""):
        return str(company_id)
    name = str(record.get("name") or "")
    return f"name-{hashlib.sha256(name.encode('utf-8')).hexdigest()[:16]}"


def find_company_output(output_dir: Path, company_key: str) -> Path | None:
    matches = list((output_dir / "by_company").glob(f"{company_key}_*.json"))
    return matches[0] if matches else None


async def fetch_company_bundle(
    client: NowcoderClient,
    output_dir: Path,
    company: dict[str, Any],
    *,
    page_size: int,
    force: bool,
) -> tuple[dict[str, Any], bool]:
    company_key = company["company_key"]
    company_id = company.get("company_id")
    existing_path = find_company_output(output_dir, company_key)
    if existing_path and not force:
        existing = load_json(existing_path, {})
        if existing.get("complete") is True:
            return existing, True

    output_path = output_dir / "by_company" / f"{company_key}_{safe_name(company['company_name'])}.json"
    if company_id in (None, ""):
        bundle = {
            **company,
            "complete": True,
            "job_total_count": 0,
            "job_total_pages": 0,
            "jobs": [],
            "raw_job_pages": [],
            "note": "Schedule record has no companyId; company job API cannot be queried.",
            "scraped_at": utc_now(),
        }
        write_json(output_path, bundle)
        return bundle, False

    referer = "https://www.nowcoder.com/"
    base_form = {"recruitType": 0, "page": 1, "pageSize": page_size, "companyId": company_id}
    first = await client.post_json(COMPANY_JOBS_API, base_form, referer=referer)
    total_count = int(first["data"].get("totalCount") or 0)
    total_pages = int(first["data"].get("totalPage") or 0)
    raw_pages = [first]
    for page in range(2, total_pages + 1):
        payload = await client.post_json(
            COMPANY_JOBS_API,
            {**base_form, "page": page},
            referer=referer,
        )
        if int(payload["data"].get("currentPage") or 0) != page:
            raise CrawlError(f"Company {company_id}: requested page {page}, got another page")
        raw_pages.append(payload)

    raw_items: list[dict[str, Any]] = []
    for payload in raw_pages:
        items = payload.get("data", {}).get("datas", [])
        if isinstance(items, list):
            raw_items.extend(item for item in items if isinstance(item, dict))
    if len(raw_items) != total_count:
        raise CrawlError(f"Company {company_id}: API={total_count}, saved={len(raw_items)}")

    fallback = {"company_id": company_id, "company_name": company["company_name"]}
    unique_jobs: dict[str, dict[str, Any]] = {}
    for item in raw_items:
        job = normalize_job(item, fallback)
        unique_jobs.setdefault(job["job_id"], job)
    bundle = {
        **company,
        "complete": True,
        "job_total_count": total_count,
        "job_unique_count": len(unique_jobs),
        "job_total_pages": total_pages,
        "jobs": list(unique_jobs.values()),
        "raw_job_pages": raw_pages,
        "company_page_url": COMPANY_PAGE_URL.format(company_id=company_id),
        "scraped_at": utc_now(),
    }
    write_json(output_path, bundle)
    if existing_path and existing_path != output_path:
        try:
            existing_path.unlink()
        except OSError:
            pass
    return bundle, False


async def fetch_all_companies(
    client: NowcoderClient,
    output_dir: Path,
    companies: list[dict[str, Any]],
    *,
    page_size: int,
    concurrency: int,
    force: bool,
) -> list[dict[str, Any]]:
    semaphore = asyncio.Semaphore(max(1, concurrency))
    errors: list[dict[str, Any]] = []
    progress_lock = asyncio.Lock()
    progress = {"completed": 0, "cached": 0, "failed": 0, "total": len(companies), "jobs": 0}
    started = time.monotonic()

    async def worker(company: dict[str, Any]) -> None:
        async with semaphore:
            try:
                bundle, cached = await fetch_company_bundle(
                    client,
                    output_dir,
                    company,
                    page_size=page_size,
                    force=force,
                )
                async with progress_lock:
                    progress["completed"] += 1
                    progress["cached"] += int(cached)
                    progress["jobs"] += int(bundle.get("job_unique_count") or 0)
            except Exception as exc:
                error = {
                    "company_key": company["company_key"],
                    "company_id": company.get("company_id"),
                    "company_name": company.get("company_name"),
                    "error": str(exc),
                    "failed_at": utc_now(),
                }
                errors.append(error)
                async with progress_lock:
                    progress["completed"] += 1
                    progress["failed"] += 1
            async with progress_lock:
                completed = progress["completed"]
                if completed % 50 == 0 or completed == progress["total"]:
                    progress["elapsed_seconds"] = round(time.monotonic() - started, 1)
                    progress["updated_at"] = utc_now()
                    try:
                        write_json(output_dir / "progress.json", progress)
                    except OSError as exc:
                        LOG.warning("Could not update progress.json: %s", exc)
                    LOG.info(
                        "Companies %s/%s, jobs=%s, cached=%s, failed=%s",
                        completed,
                        progress["total"],
                        progress["jobs"],
                        progress["cached"],
                        progress["failed"],
                    )

    await asyncio.gather(*(worker(company) for company in companies))
    error_path = output_dir / "errors.jsonl"
    atomic_write_text(error_path, "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in errors))
    return errors


def scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def list_values(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def export_results(
    output_dir: Path,
    schedules: list[dict[str, Any]],
    schedule_meta: dict[str, Any],
    expected_companies: int,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(
        output_dir / "schedules.jsonl",
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in schedules),
    )
    company_files = sorted((output_dir / "by_company").glob("*.json"))
    companies_fields = [
        "company_id", "company_name", "schedule_count", "job_count", "job_pages",
        "latest_update_time", "cities", "batches", "industries", "career_categories",
        "apply_urls", "source_urls", "company_page_url", "scraped_at",
    ]
    companies_tmp = output_dir / ".companies.csv.tmp"
    jobs_tmp = output_dir / ".jobs.csv.tmp"
    jobs_jsonl_tmp = output_dir / ".all_jobs.jsonl.tmp"
    job_fields = [
        "job_id", "numeric_id", "external_job_id", "company_id", "company_name",
        "job_title", "cities", "job_address", "salary", "salary_type", "salary_min",
        "salary_max", "salary_months", "education", "graduation_year", "recruit_type",
        "industry", "company_scale", "financing", "platform", "skills", "deliver_begin",
        "deliver_end", "create_time", "update_time", "refresh_time", "responsibilities",
        "requirements", "description_text", "full_jd", "description_html", "nowcoder_url",
        "router", "record_type",
    ]

    total_jobs = 0
    jobs_with_jd = 0
    companies_with_jobs = 0
    complete_company_files = 0
    with companies_tmp.open("w", encoding="utf-8-sig", newline="") as company_handle, jobs_tmp.open(
        "w", encoding="utf-8-sig", newline=""
    ) as jobs_handle, jobs_jsonl_tmp.open("w", encoding="utf-8") as jsonl_handle:
        company_writer = csv.DictWriter(company_handle, fieldnames=companies_fields)
        jobs_writer = csv.DictWriter(jobs_handle, fieldnames=job_fields)
        company_writer.writeheader()
        jobs_writer.writeheader()
        for path in company_files:
            bundle = load_json(path, {})
            if bundle.get("complete") is not True:
                continue
            complete_company_files += 1
            bundle_schedules = bundle.get("schedules", [])
            jobs = bundle.get("jobs", [])
            if jobs:
                companies_with_jobs += 1
            cities: set[str] = set()
            batches: set[str] = set()
            industries: set[str] = set()
            categories: set[str] = set()
            apply_urls: set[str] = set()
            source_urls: set[str] = set()
            for schedule in bundle_schedules:
                cities.update(str(value) for value in list_values(schedule.get("cityList")) if value)
                batches.add(str(schedule.get("batchName") or ""))
                industries.update(str(value) for value in list_values(schedule.get("industryList")) if value)
                categories.update(str(value) for value in list_values(schedule.get("careerNameList")) if value)
                for key in ("customWangshenLink",):
                    if schedule.get(key):
                        apply_urls.add(str(schedule[key]))
                ad_info = schedule.get("adInfo") or {}
                if ad_info.get("rawUrl"):
                    apply_urls.add(str(ad_info["rawUrl"]))
                if schedule.get("sourceInformation"):
                    source_urls.add(str(schedule["sourceInformation"]))
            company_writer.writerow(
                {
                    "company_id": bundle.get("company_id"),
                    "company_name": bundle.get("company_name"),
                    "schedule_count": len(bundle_schedules),
                    "job_count": len(jobs),
                    "job_pages": bundle.get("job_total_pages", 0),
                    "latest_update_time": bundle.get("latest_update_time", 0),
                    "cities": "、".join(sorted(cities)),
                    "batches": "、".join(sorted(value for value in batches if value)),
                    "industries": "、".join(sorted(industries)),
                    "career_categories": "、".join(sorted(categories)),
                    "apply_urls": "\n".join(sorted(apply_urls)),
                    "source_urls": "\n".join(sorted(source_urls)),
                    "company_page_url": bundle.get("company_page_url", ""),
                    "scraped_at": bundle.get("scraped_at", ""),
                }
            )
            for job in jobs:
                total_jobs += 1
                jobs_with_jd += int(bool(job.get("full_jd")))
                jobs_writer.writerow({field: scalar(job.get(field)) for field in job_fields})
                jsonl_handle.write(json.dumps(job, ensure_ascii=False) + "\n")
    os.replace(companies_tmp, output_dir / "companies.csv")
    os.replace(jobs_tmp, output_dir / "jobs.csv")
    os.replace(jobs_jsonl_tmp, output_dir / "all_jobs.jsonl")

    manifest = {
        "generated_at": utc_now(),
        "schedule_scope": schedule_meta,
        "schedule_records": len(schedules),
        "expected_unique_companies": expected_companies,
        "complete_company_files": complete_company_files,
        "companies_with_jobs": companies_with_jobs,
        "jobs": total_jobs,
        "jobs_with_jd": jobs_with_jd,
        "companies_complete": complete_company_files == expected_companies,
    }
    write_json(output_dir / "manifest.json", manifest)
    lines = [
        "# 牛客校招抓取汇总",
        "",
        f"- 生成时间：{manifest['generated_at']}",
        f"- 日程记录：{manifest['schedule_records']}",
        f"- 唯一公司：{manifest['expected_unique_companies']}",
        f"- 已完成公司：{manifest['complete_company_files']}",
        f"- 有公开岗位的公司：{manifest['companies_with_jobs']}",
        f"- 岗位总数：{manifest['jobs']}",
        f"- 含 JD 的岗位：{manifest['jobs_with_jd']}",
        f"- 公司抓取完整：{'是' if manifest['companies_complete'] else '否'}",
        "",
        "完整原始信息见 `raw/` 和 `by_company/`，后续分类建议读取 `all_jobs.jsonl`。",
    ]
    atomic_write_text(output_dir / "summary.md", "\n".join(lines) + "\n")
    return manifest


def export_saved_results(output_dir: Path) -> dict[str, Any]:
    schedules: list[dict[str, Any]] = []
    schedules_path = output_dir / "schedules.jsonl"
    manifest = load_json(output_dir / "manifest.json", {})
    metadata = manifest.get("schedule_scope", {}) if isinstance(manifest, dict) else {}
    if schedules_path.exists():
        with schedules_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    item = json.loads(line)
                    if isinstance(item, dict):
                        schedules.append(item)
    else:
        metadata = load_json(output_dir / "raw" / "schedules" / "metadata.json", {})
        total_pages = int(metadata.get("total_pages") or 0)
        if total_pages <= 0:
            raise CrawlError("Saved schedule metadata is missing or invalid")
        for page in range(1, total_pages + 1):
            payload = load_json(schedule_page_path(output_dir, page), {})
            page_data = payload.get("data", {}) if isinstance(payload, dict) else {}
            records = page_data.get("datas", [])
            if not isinstance(records, list):
                raise CrawlError(f"Saved schedule page {page} is invalid")
            schedules.extend(item for item in records if isinstance(item, dict))
    expected = len(group_schedules(schedules))
    return export_results(output_dir, schedules, metadata, expected)


def prune_no_jd(output_dir: Path) -> dict[str, Any]:
    output_dir = output_dir.resolve()
    by_company = (output_dir / "by_company").resolve()
    if not by_company.is_dir() or not by_company.is_relative_to(output_dir):
        raise CrawlError(f"Invalid by_company directory: {by_company}")

    company_files = sorted(by_company.glob("*.json"))
    if not company_files:
        raise CrawlError("No company files found to prune")

    retained_keys: set[str] = set()
    retained_company_ids: set[str] = set()
    deleted_companies = 0
    retained_companies = 0
    removed_jobs = 0
    retained_jobs = 0

    for path in company_files:
        if not path.resolve().is_relative_to(by_company):
            raise CrawlError(f"Refusing to modify path outside by_company: {path}")
        bundle = load_json(path, {})
        jobs = bundle.get("jobs", []) if isinstance(bundle, dict) else []
        if not isinstance(jobs, list):
            jobs = []
        kept_jobs = [job for job in jobs if isinstance(job, dict) and str(job.get("full_jd") or "").strip()]
        removed_jobs += len(jobs) - len(kept_jobs)
        if not kept_jobs:
            path.unlink()
            deleted_companies += 1
            continue

        retained_companies += 1
        retained_jobs += len(kept_jobs)
        company_key = str(bundle.get("company_key") or bundle.get("company_id") or path.name.split("_", 1)[0])
        retained_keys.add(company_key)
        if bundle.get("company_id") not in (None, ""):
            retained_company_ids.add(str(bundle["company_id"]))

        if len(kept_jobs) != len(jobs):
            keep_job_ids = {str(job.get("job_id")) for job in kept_jobs}
            filtered_pages = []
            for payload in bundle.get("raw_job_pages", []):
                if not isinstance(payload, dict):
                    continue
                page_data = payload.get("data")
                if isinstance(page_data, dict) and isinstance(page_data.get("datas"), list):
                    page_data["datas"] = [
                        item
                        for item in page_data["datas"]
                        if isinstance(item, dict)
                        and stable_job_id(bundle.get("company_id"), item) in keep_job_ids
                    ]
                    page_data["totalCount"] = len(kept_jobs)
                filtered_pages.append(payload)
            bundle["raw_job_pages"] = filtered_pages
            bundle["jobs"] = kept_jobs
            bundle["original_job_total_count"] = bundle.get("job_total_count")
            bundle["job_total_count"] = len(kept_jobs)
            bundle["job_unique_count"] = len(kept_jobs)
            bundle["pruned_jobs_without_jd"] = len(jobs) - len(kept_jobs)
            write_json(path, bundle)

    schedules_path = output_dir / "schedules.jsonl"
    if not schedules_path.exists():
        raise CrawlError("schedules.jsonl is required for pruning")
    filtered_schedules: list[dict[str, Any]] = []
    with schedules_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            if isinstance(record, dict) and schedule_company_key(record) in retained_keys:
                filtered_schedules.append(record)

    queue_path = output_dir / "company_queue.json"
    queue = load_json(queue_path, [])
    filtered_queue = [
        item
        for item in queue
        if isinstance(item, dict) and str(item.get("company_key")) in retained_keys
    ]
    write_json(queue_path, filtered_queue)

    raw_schedule_dir = (output_dir / "raw" / "schedules").resolve()
    if raw_schedule_dir.exists():
        if not raw_schedule_dir.is_relative_to(output_dir):
            raise CrawlError(f"Refusing to delete path outside output: {raw_schedule_dir}")
        shutil.rmtree(raw_schedule_dir)
    raw_root = output_dir / "raw"
    if raw_root.exists() and not any(raw_root.iterdir()):
        raw_root.rmdir()

    source_gaps = output_dir / "source_gaps.json"
    if source_gaps.exists():
        source_gaps.unlink()

    previous_manifest = load_json(output_dir / "manifest.json", {})
    previous_scope = previous_manifest.get("schedule_scope", {}) if isinstance(previous_manifest, dict) else {}
    scope = {
        **previous_scope,
        "pruned_no_jd": True,
        "source_schedule_records_before_prune": previous_manifest.get("schedule_records"),
        "source_companies_before_prune": previous_manifest.get("complete_company_files"),
        "pruned_at": utc_now(),
    }
    manifest = export_results(output_dir, filtered_schedules, scope, retained_companies)
    progress = {
        "completed": retained_companies,
        "cached": retained_companies,
        "failed": 0,
        "total": retained_companies,
        "jobs": retained_jobs,
        "updated_at": utc_now(),
        "pruned_no_jd": True,
    }
    write_json(output_dir / "progress.json", progress)
    report = {
        "pruned_at": utc_now(),
        "companies_before": len(company_files),
        "companies_retained": retained_companies,
        "companies_deleted": deleted_companies,
        "jobs_retained": retained_jobs,
        "jobs_without_jd_deleted": removed_jobs,
        "schedule_records_retained": len(filtered_schedules),
        "raw_schedule_pages_deleted": True,
        "manifest": manifest,
    }
    write_json(output_dir / "prune_report.json", report)
    return report


def discover_browser_path(project_dir: Path) -> None:
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        return
    candidates = [
        project_dir / ".playwright-browsers",
    ]
    for candidate in candidates:
        if candidate.exists():
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(candidate.resolve())
            return


async def run(args: argparse.Namespace) -> int:
    project_dir = Path(
        os.environ.get(
            "NOWCODER_PROJECT_DIR",
            str(PROJECT_ROOT),
        )
    ).resolve()
    output_dir = Path(args.output).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "by_company").mkdir(parents=True, exist_ok=True)
    discover_browser_path(project_dir)
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print('Playwright is not installed. Run: python -m pip install -e ".[browser]"', file=sys.stderr)
        return 2

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=not args.headed)
        context = await browser.new_context(locale="zh-CN", user_agent=USER_AGENT)
        page = await context.new_page()
        try:
            await page.goto(SCHEDULE_PAGE_URL, wait_until="domcontentloaded", timeout=60_000)
            await page.wait_for_timeout(1_500)
            client = NowcoderClient(
                context.request,
                requests_per_second=args.requests_per_second,
                retries=args.retries,
            )
            schedules, schedule_meta = await fetch_schedules(
                client,
                output_dir,
                tab=args.tab,
                page_size=args.schedule_page_size,
                concurrency=args.schedule_concurrency,
                force=args.force_schedules,
            )
            companies = group_schedules(schedules)
            if args.max_companies > 0:
                companies = companies[: args.max_companies]
            write_json(output_dir / "company_queue.json", companies)
            if args.schedule_only:
                manifest = export_results(output_dir, schedules, schedule_meta, len(companies))
                LOG.info("Schedule-only collection complete: %s", manifest)
                return 0

            errors = await fetch_all_companies(
                client,
                output_dir,
                companies,
                page_size=args.company_page_size,
                concurrency=args.company_concurrency,
                force=args.force_companies,
            )
            manifest = export_results(output_dir, schedules, schedule_meta, len(companies))
            LOG.info("Collection complete: %s", manifest)
            return 2 if errors or not manifest["companies_complete"] else 0
        finally:
            await page.close()
            await context.close()
            await browser.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Collect complete Nowcoder school schedules and company jobs")
    parser.add_argument("--output", default="output/nowcoder", help="Output directory")
    parser.add_argument("--tab", type=int, default=0, help="Schedule tab; 0 is cumulative all records")
    parser.add_argument("--schedule-page-size", type=int, default=200)
    parser.add_argument("--company-page-size", type=int, default=200)
    parser.add_argument("--schedule-concurrency", type=int, default=4)
    parser.add_argument("--company-concurrency", type=int, default=4)
    parser.add_argument("--requests-per-second", type=float, default=8.0)
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument("--max-companies", type=int, default=0, help="0 means all companies")
    parser.add_argument("--schedule-only", action="store_true")
    parser.add_argument("--export-only", action="store_true", help="Build exports from saved complete files")
    parser.add_argument("--prune-no-jd", action="store_true", help="Delete companies without any non-empty JD")
    parser.add_argument("--force-schedules", action="store_true")
    parser.add_argument("--force-companies", action="store_true")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        if args.prune_no_jd:
            report = prune_no_jd(Path(args.output).resolve())
            LOG.info("Prune complete: %s", report)
            return 0
        if args.export_only:
            manifest = export_saved_results(Path(args.output).resolve())
            LOG.info("Export complete: %s", manifest)
            return 0 if manifest["companies_complete"] else 2
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        LOG.warning("Interrupted; completed company files are safe and the next run will resume")
        return 130
    except Exception:
        LOG.exception("Fatal crawl error")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
