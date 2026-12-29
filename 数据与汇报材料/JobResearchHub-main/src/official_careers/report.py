from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .models import Job


def load_raw_jobs(raw_dir: Path) -> list[Job]:
    jobs: list[Job] = []
    for path in sorted(raw_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        jobs.extend(Job.from_dict(item) for item in data.get("jobs", []))
    return deduplicate(jobs)


def deduplicate(jobs: Iterable[Job]) -> list[Job]:
    unique: dict[str, Job] = {}
    for job in jobs:
        current = unique.get(job.key)
        current_score = len(current.description) + len(current.requirements) if current else -1
        new_score = len(job.description) + len(job.requirements)
        if current is None or new_score > current_score:
            unique[job.key] = job
    return sorted(unique.values(), key=lambda job: (job.tier, job.company, job.location, job.title))


def _md_cell(value: str) -> str:
    return (value or "-").replace("|", " / ").replace("\n", " ").strip()


def write_reports(output_dir: Path, jobs: list[Job]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    companies_dir = output_dir / "companies"
    companies_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "official public career pages",
        "total": len(jobs),
        "jobs": [job.to_dict() for job in jobs],
    }
    (output_dir / "all_jobs.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    by_company: dict[str, list[Job]] = defaultdict(list)
    for job in jobs:
        by_company[job.company].append(job)

    lines = [
        "# 官网招聘岗位汇总",
        "",
        f"生成时间：{payload['generated_at']}",
        "",
        f"岗位总数：{len(jobs)}",
        "",
    ]
    for company, company_jobs in by_company.items():
        lines.extend(
            [
                f"## {company}（{len(company_jobs)}）",
                "",
                "| 岗位 | 地点 | 部门 / 类别 | 类型 | 发布时间 | 链接 |",
                "|---|---|---|---|---|---|",
            ]
        )
        for job in company_jobs:
            url = job.apply_url or job.url
            link = f"[查看]({url})" if url else "-"
            department = " / ".join(part for part in [job.department, job.category] if part)
            lines.append(
                "| "
                + " | ".join(
                    [
                        _md_cell(job.title),
                        _md_cell(job.location),
                        _md_cell(department),
                        _md_cell(job.employment_type),
                        _md_cell(job.published_at),
                        link,
                    ]
                )
                + " |"
            )
        lines.append("")
    (output_dir / "jobs.md").write_text("\n".join(lines), encoding="utf-8")

    tier_counts = Counter(job.tier or "未分组" for job in jobs)
    company_counts = Counter(job.company for job in jobs)
    no_job_companies: list[dict[str, object]] = []
    raw_dir = output_dir / "raw"
    for raw_path in sorted(raw_dir.glob("*.json")):
        try:
            raw_data = json.loads(raw_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if int(raw_data.get("total", 0) or 0) != 0:
            continue
        company = raw_data.get("company") or {}
        no_job_companies.append(
            {
                "id": company.get("key", raw_path.stem) if isinstance(company, dict) else raw_path.stem,
                "company": company.get("name", raw_path.stem) if isinstance(company, dict) else raw_path.stem,
                "source_url": company.get("homepage", "") if isinstance(company, dict) else "",
                "errors": raw_data.get("errors", []),
                "reason": "入口可访问但未解析到公开岗位" if not raw_data.get("errors") else "；".join(raw_data.get("errors", [])),
            }
        )
    summary = {
        "generated_at": payload["generated_at"],
        "total": len(jobs),
        "by_tier": dict(sorted(tier_counts.items())),
        "by_company": dict(company_counts.most_common()),
        "companies_without_jobs": no_job_companies,
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
