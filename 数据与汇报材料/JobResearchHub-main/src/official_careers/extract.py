from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from .models import CompanyConfig, Job, clean_text


CAREER_TEXT_RE = re.compile(
    r"招聘|职位|工作机会|加入我们|人才招聘|社会招聘|校园招聘|careers?|jobs?|join[ -]?us|recruit",
    re.I,
)
JOB_URL_RE = re.compile(
    r"(?:/|\?|&)(?:job|jobs|position|positions|vacancy|vacancies|opening|recruit)[/_?=&-]",
    re.I,
)
NEXT_TEXT_RE = re.compile(r"^(?:下一页|下页|更多|加载更多|next|more)\s*[>›»]*$", re.I)


def soup_from_html(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def absolute_url(base_url: str, value: str) -> str:
    value = clean_text(value)
    if not value or value.lower().startswith(("javascript:", "mailto:", "tel:")):
        return ""
    return urljoin(base_url, value)


def _text(node: Tag | None) -> str:
    return clean_text(node.get_text(" ", strip=True)) if node else ""


def _select_text(root: Tag, selector: str | None) -> str:
    if not selector:
        return ""
    return _text(root.select_one(selector))


def _select_attr(root: Tag, selector: str | None, attribute: str = "href") -> str:
    if not selector:
        return ""
    node = root.select_one(selector)
    return clean_text(node.get(attribute, "")) if node else ""


def _json_nodes(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _json_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from _json_nodes(child)


def _jsonld_types(value: Any) -> set[str]:
    raw = value.get("@type", []) if isinstance(value, dict) else []
    values = raw if isinstance(raw, list) else [raw]
    return {str(item).lower() for item in values}


def _address_text(location: Any) -> str:
    locations = location if isinstance(location, list) else [location]
    parts: list[str] = []
    for item in locations:
        if not isinstance(item, dict):
            continue
        address = item.get("address", item)
        if isinstance(address, str):
            parts.append(address)
            continue
        if isinstance(address, dict):
            fields = [
                address.get("addressCountry"),
                address.get("addressRegion"),
                address.get("addressLocality"),
                address.get("streetAddress"),
            ]
            parts.append(" ".join(clean_text(field) for field in fields if clean_text(field)))
    return " / ".join(dict.fromkeys(part for part in parts if part))


def _organization_name(value: Any, fallback: str) -> str:
    if isinstance(value, dict):
        return clean_text(value.get("name")) or fallback
    return clean_text(value) or fallback


def extract_jsonld_jobs(html: str, company: CompanyConfig, source_url: str) -> list[Job]:
    soup = soup_from_html(html)
    jobs: list[Job] = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            payload = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        for node in _json_nodes(payload):
            if "jobposting" not in _jsonld_types(node):
                continue
            title = clean_text(node.get("title") or node.get("name"))
            if not title:
                continue
            url = absolute_url(source_url, node.get("url") or node.get("@id") or source_url)
            jobs.append(
                Job(
                    company=_organization_name(node.get("hiringOrganization"), company.name),
                    tier=company.tier,
                    title=title,
                    url=url,
                    apply_url=absolute_url(source_url, node.get("applicationContact", {}).get("url", ""))
                    if isinstance(node.get("applicationContact"), dict)
                    else "",
                    source_url=source_url,
                    source_kind="jsonld",
                    location=_address_text(node.get("jobLocation") or node.get("applicantLocationRequirements")),
                    employment_type=clean_text(node.get("employmentType")),
                    salary=clean_text(node.get("baseSalary")),
                    description=clean_text(BeautifulSoup(str(node.get("description", "")), "html.parser").get_text(" ")),
                    published_at=clean_text(node.get("datePosted")),
                    updated_at=clean_text(node.get("validThrough")),
                    raw=node,
                ).normalize()
            )
    return jobs


def extract_selector_jobs(
    html: str, company: CompanyConfig, source_url: str
) -> list[Job]:
    selectors = company.selectors
    item_selector = selectors.get("job")
    if not item_selector:
        return []
    soup = soup_from_html(html)
    jobs: list[Job] = []
    for item in soup.select(item_selector):
        title = _select_text(item, selectors.get("title"))
        if not title:
            continue
        link_selector = selectors.get("link") or selectors.get("title")
        href = _select_attr(item, link_selector)
        if not href and item.name == "a":
            href = clean_text(item.get("href"))
        jobs.append(
            Job(
                company=company.name,
                tier=company.tier,
                title=title,
                url=absolute_url(source_url, href) or source_url,
                source_url=source_url,
                source_kind="selector",
                location=_select_text(item, selectors.get("location")),
                department=_select_text(item, selectors.get("department")),
                category=_select_text(item, selectors.get("category")),
                employment_type=_select_text(item, selectors.get("employment_type")),
                salary=_select_text(item, selectors.get("salary")),
                description=_select_text(item, selectors.get("description")),
                published_at=_select_text(item, selectors.get("published_at")),
            ).normalize()
        )
    return jobs


def _looks_like_job_record(node: dict[str, Any]) -> bool:
    keys = {str(key).lower() for key in node}
    title_keys = {"title", "jobtitle", "job_name", "jobname", "positionname", "position_name"}
    id_keys = {"jobid", "job_id", "positionid", "position_id", "recruitmentid"}
    url_keys = {"url", "joburl", "job_url", "applyurl", "apply_url"}
    context_keys = {"location", "city", "department", "joblocation", "workplace"}
    return bool(keys & title_keys) and bool(keys & (id_keys | url_keys | context_keys))


def _first(node: dict[str, Any], *keys: str) -> Any:
    lowered = {str(key).lower(): value for key, value in node.items()}
    for key in keys:
        if key.lower() in lowered:
            return lowered[key.lower()]
    return ""


def extract_embedded_json_jobs(
    html: str, company: CompanyConfig, source_url: str
) -> list[Job]:
    soup = soup_from_html(html)
    jobs: list[Job] = []
    seen_payloads: set[str] = set()
    for script in soup.select('script[type="application/json"], script#__NEXT_DATA__, script#__NUXT_DATA__'):
        raw = (script.string or script.get_text() or "").strip()
        if not raw or raw in seen_payloads:
            continue
        seen_payloads.add(raw)
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for node in _json_nodes(payload):
            if not _looks_like_job_record(node):
                continue
            title = clean_text(_first(node, "title", "jobTitle", "job_name", "jobName", "positionName"))
            if not title:
                continue
            identifier = clean_text(_first(node, "jobId", "job_id", "positionId", "position_id"))
            raw_url = clean_text(_first(node, "url", "jobUrl", "job_url", "applyUrl", "apply_url"))
            url = absolute_url(source_url, raw_url)
            if not url and identifier:
                url = f"{source_url.rstrip('/')}/{identifier}"
            jobs.append(
                Job(
                    company=company.name,
                    tier=company.tier,
                    title=title,
                    url=url or source_url,
                    apply_url=absolute_url(source_url, clean_text(_first(node, "applyUrl", "apply_url"))),
                    source_url=source_url,
                    source_kind="embedded-json",
                    location=clean_text(_first(node, "location", "city", "jobLocation", "workplace")),
                    department=clean_text(_first(node, "department", "departmentName")),
                    category=clean_text(_first(node, "category", "jobCategory", "jobType")),
                    employment_type=clean_text(_first(node, "employmentType", "employment_type")),
                    description=clean_text(_first(node, "description", "jobDescription", "content")),
                    published_at=clean_text(_first(node, "publishedAt", "createTime", "datePosted")),
                    raw=node,
                ).normalize()
            )
    return jobs


def extract_generic_job_links(
    html: str, company: CompanyConfig, source_url: str
) -> list[Job]:
    soup = soup_from_html(html)
    jobs: list[Job] = []
    for anchor in soup.select("a[href]"):
        href = absolute_url(source_url, clean_text(anchor.get("href")))
        title = _text(anchor)
        strings = [clean_text(item) for item in anchor.stripped_strings if clean_text(item)]
        if strings and (len(title) > 120 or "/position/" in href):
            title = strings[0]
        if not href or not title or len(title) > 140:
            continue
        if title.isdigit() or NEXT_TEXT_RE.match(title):
            continue
        if not JOB_URL_RE.search(href):
            continue
        if CAREER_TEXT_RE.fullmatch(title) or title.lower() in {"view", "details", "apply", "查看", "详情"}:
            parent = anchor.find_parent(["article", "li", "div"])
            heading = parent.select_one("h1,h2,h3,h4,[class*='title']") if parent else None
            title = _text(heading) or title
        if not title or CAREER_TEXT_RE.fullmatch(title):
            continue
        jobs.append(
            Job(
                company=company.name,
                tier=company.tier,
                title=title,
                url=href,
                source_url=source_url,
                source_kind="link",
            ).normalize()
        )
    return jobs


def extract_jobs(html: str, company: CompanyConfig, source_url: str) -> list[Job]:
    jobs = []
    jobs.extend(extract_jsonld_jobs(html, company, source_url))
    jobs.extend(extract_selector_jobs(html, company, source_url))
    jobs.extend(extract_embedded_json_jobs(html, company, source_url))
    jobs.extend(extract_generic_job_links(html, company, source_url))
    unique: dict[str, Job] = {}
    for job in jobs:
        existing = unique.get(job.key)
        if not existing or len(job.description) > len(existing.description):
            unique[job.key] = job
    return list(unique.values())


def discover_career_links(html: str, base_url: str) -> list[str]:
    soup = soup_from_html(html)
    scored: list[tuple[int, str]] = []
    for anchor in soup.select("a[href]"):
        text = _text(anchor)
        href_raw = clean_text(anchor.get("href"))
        if NEXT_TEXT_RE.match(text):
            continue
        haystack = f"{text} {href_raw}"
        if not CAREER_TEXT_RE.search(haystack):
            continue
        href = absolute_url(base_url, href_raw)
        if not href:
            continue
        score = 2 if CAREER_TEXT_RE.search(text) else 1
        if re.search(r"career|jobs?|join|recruit|招聘|职位", href, re.I):
            score += 2
        scored.append((score, href))
    return list(dict.fromkeys(url for _score, url in sorted(scored, reverse=True)))


def discover_next_links(html: str, base_url: str, selector: str = "") -> list[str]:
    soup = soup_from_html(html)
    nodes = soup.select(selector) if selector else soup.select('a[rel="next"], a[href]')
    links: list[str] = []
    for node in nodes:
        if not selector and not (
            "next" in [str(value).lower() for value in node.get("rel", [])]
            or NEXT_TEXT_RE.match(_text(node))
        ):
            continue
        href = absolute_url(base_url, clean_text(node.get("href")))
        if href:
            links.append(href)
    return list(dict.fromkeys(links))


def extract_detail_text(html: str, selectors: dict[str, str]) -> tuple[str, str]:
    soup = soup_from_html(html)
    description_selectors = [
        selectors.get("detail_description", ""),
        "[class*='job-description']",
        "[class*='jobDescription']",
        "[class*='description']",
        "article",
        "main",
    ]
    requirement_selectors = [
        selectors.get("detail_requirements", ""),
        "[class*='requirement']",
        "[class*='qualification']",
    ]
    description = ""
    requirements = ""
    for selector in description_selectors:
        if selector:
            description = _select_text(soup, selector)
            if len(description) >= 80:
                break
    for selector in requirement_selectors:
        if selector:
            requirements = _select_text(soup, selector)
            if len(requirements) >= 40:
                break
    if not description or not requirements:
        body = soup.body or soup
        body_text = "\n".join(
            clean_text(part) for part in body.get_text("\n", strip=True).splitlines() if clean_text(part)
        )
        description_marker = re.search(r"(?:岗位|职位|工作)职责|职位描述", body_text)
        requirement_marker = re.search(r"任职要求|职位要求|任职资格", body_text)
        if requirement_marker:
            if not description:
                start = description_marker.end() if description_marker else 0
                description = clean_text(body_text[start : requirement_marker.start()])
            if not requirements:
                requirements = clean_text(body_text[requirement_marker.end() :])
        elif not description and len(clean_text(body_text)) >= 80:
            description = clean_text(body_text)
    return description, requirements


def allowed_url(url: str, company: CompanyConfig) -> bool:
    host = urlparse(url).netloc.lower().split(":")[0]
    homepage_host = urlparse(company.homepage).netloc.lower().split(":")[0]
    allowed = {homepage_host, *(domain.lower() for domain in company.allow_domains)}
    platform_suffixes = (
        "jobs.feishu.cn",
        "mokahr.com",
        "mokahr.cn",
        "beisen.com",
        "hotjob.cn",
        "liepin.com",
    )
    return host in allowed or any(host.endswith(suffix) for suffix in platform_suffixes)
