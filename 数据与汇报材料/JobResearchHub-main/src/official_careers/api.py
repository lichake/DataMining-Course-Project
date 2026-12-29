from __future__ import annotations

from copy import deepcopy
from typing import Any
from urllib.parse import urljoin

from .http_client import HttpFetcher
from .models import CompanyConfig, Job, clean_text


def dig(value: Any, path: str, default: Any = None) -> Any:
    if not path:
        return value
    current = value
    for part in path.replace("[", ".").replace("]", "").split("."):
        if not part:
            continue
        if isinstance(current, dict):
            current = current.get(part, default)
        elif isinstance(current, list) and part.isdigit():
            index = int(part)
            current = current[index] if index < len(current) else default
        else:
            return default
    return current


def mapped(record: dict[str, Any], mapping: dict[str, str], field: str) -> Any:
    return dig(record, mapping.get(field, ""), "")


def job_from_api(
    record: dict[str, Any], company: CompanyConfig, source_url: str, mapping: dict[str, str]
) -> Job | None:
    title = clean_text(mapped(record, mapping, "title"))
    if not title:
        return None
    raw_url = clean_text(mapped(record, mapping, "url"))
    apply_url = clean_text(mapped(record, mapping, "apply_url"))
    tags = mapped(record, mapping, "tags")
    if isinstance(tags, str):
        tags = [part.strip() for part in tags.split("|") if part.strip()]
    elif not isinstance(tags, list):
        tags = []
    return Job(
        company=company.name,
        tier=company.tier,
        title=title,
        url=urljoin(source_url, raw_url) if raw_url else source_url,
        apply_url=urljoin(source_url, apply_url) if apply_url else "",
        source_url=source_url,
        source_kind="api",
        location=clean_text(mapped(record, mapping, "location")),
        department=clean_text(mapped(record, mapping, "department")),
        category=clean_text(mapped(record, mapping, "category")),
        employment_type=clean_text(mapped(record, mapping, "employment_type")),
        salary=clean_text(mapped(record, mapping, "salary")),
        description=clean_text(mapped(record, mapping, "description")),
        requirements=clean_text(mapped(record, mapping, "requirements")),
        published_at=clean_text(mapped(record, mapping, "published_at")),
        updated_at=clean_text(mapped(record, mapping, "updated_at")),
        tags=[clean_text(tag) for tag in tags],
        raw=record,
    ).normalize()


def scrape_api(
    company: CompanyConfig,
    fetcher: HttpFetcher,
    *,
    max_pages: int,
    max_jobs: int,
) -> list[Job]:
    config = company.api
    url = str(config.get("url", "")).strip()
    if not url:
        raise ValueError(f"API adapter for {company.name} requires api.url")
    method = str(config.get("method", "GET")).upper()
    items_path = str(config.get("items_path", "data.items"))
    mapping = dict(config.get("field_map", {}))
    pagination = dict(config.get("pagination", {}))
    page_param = str(pagination.get("page_param", "page"))
    page_size_param = str(pagination.get("page_size_param", "page_size"))
    page_size = int(pagination.get("page_size", 50))
    page = int(pagination.get("start", 1))
    base_params = deepcopy(config.get("params", {}))
    base_body = deepcopy(config.get("json", {}))
    headers = dict(config.get("headers", {}))

    jobs: list[Job] = []
    for _ in range(max_pages):
        params = deepcopy(base_params)
        body = deepcopy(base_body)
        target = params if method == "GET" else body
        target[page_param] = page
        if page_size_param:
            target[page_size_param] = page_size
        payload = fetcher.get_json(
            url,
            method=method,
            params=params or None,
            json=body or None,
            headers=headers or None,
        )
        records = dig(payload, items_path, [])
        if not isinstance(records, list) or not records:
            break
        for record in records:
            if not isinstance(record, dict):
                continue
            job = job_from_api(record, company, url, mapping)
            if job:
                jobs.append(job)
                if len(jobs) >= max_jobs:
                    return jobs
        if len(records) < page_size:
            break
        page += 1
    return jobs
