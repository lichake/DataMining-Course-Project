#!/usr/bin/env python3
"""Convert the legacy per-company dataset into deterministic gzip JSONL shards."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, TextIO


KEEP_FIELDS = (
    "record_id",
    "company_name",
    "company_alias",
    "source_company_id",
    "source_job_id",
    "title",
    "locations",
    "address",
    "salary",
    "education",
    "experience",
    "graduation_year",
    "recruitment_type",
    "industry",
    "company_scale",
    "financing",
    "category",
    "skills",
    "tags",
    "delivery",
    "published_at",
    "updated_at",
    "responsibilities",
    "requirements",
    "full_jd",
    "source",
    "duplicate_sources",
)

SOURCE_FIELDS = ("platform", "record_type", "url", "collected_at")
MISATTRIBUTED_COMPANY = "로보티즈（乐博益思）"
CORRECT_COMPANY = "海柔创新"
CORRECT_SOURCE_DOMAIN = "hairobotics.zhiye.com"


def compact_source(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    return {key: value[key] for key in SOURCE_FIELDS if value.get(key) not in (None, "")}


def normalize_job(job: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    full_jd = str(job.get("full_jd") or "").strip()
    reconstructed = False
    if not full_jd:
        responsibilities = str(job.get("responsibilities") or "").strip()
        requirements = str(job.get("requirements") or "").strip()
        sections = []
        if responsibilities:
            sections.append(f"岗位职责\n\n{responsibilities}")
        if requirements:
            sections.append(f"任职要求\n\n{requirements}")
        full_jd = "\n\n".join(sections)
        reconstructed = bool(full_jd)

    result = {
        key: job[key]
        for key in KEEP_FIELDS
        if key in job and job[key] not in (None, "", [], {})
    }
    result["schema_version"] = "2.0"
    result["full_jd"] = full_jd
    result["source"] = compact_source(job.get("source"))
    if (
        result.get("company_name") == MISATTRIBUTED_COMPANY
        and CORRECT_SOURCE_DOMAIN in str(result["source"].get("url", ""))
    ):
        result["company_name"] = CORRECT_COMPANY
        result["company_alias"] = CORRECT_COMPANY
    return result, reconstructed


def iter_jobs(input_root: Path) -> Iterator[tuple[str, dict[str, Any]]]:
    for path in sorted(input_root.glob("*/jobs.json"), key=lambda item: item.as_posix()):
        payload = json.loads(path.read_text(encoding="utf-8"))
        records = payload.get("jobs", []) if isinstance(payload, dict) else payload
        if not isinstance(records, list):
            raise ValueError(f"Expected a job list in {path}")
        for job in records:
            if isinstance(job, dict):
                yield path.parent.name, job


@contextmanager
def deterministic_gzip_text(path: Path) -> Iterator[TextIO]:
    with path.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with io.TextIOWrapper(compressed, encoding="utf-8", newline="\n") as text:
                yield text


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_dataset(input_root: Path, output_root: Path, records_per_shard: int) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    for old_shard in output_root.glob("jobs-*.jsonl.gz"):
        old_shard.unlink()

    shard_paths: list[Path] = []
    company_counts: Counter[str] = Counter()
    company_sources: dict[str, set[str]] = {}
    primary_sources: Counter[str] = Counter()
    all_sources: Counter[str] = Counter()
    total = 0
    missing_full_jd = 0
    reconstructed_full_jd = 0
    attribution_duplicates_removed = 0
    corrected_titles: set[str] = set()
    for company_dir in input_root.glob(f"{CORRECT_COMPANY}__*"):
        payload = json.loads((company_dir / "jobs.json").read_text(encoding="utf-8"))
        records = payload.get("jobs", []) if isinstance(payload, dict) else payload
        corrected_titles.update(
            str(job["title"]).strip()
            for job in records
            if isinstance(job, dict) and job.get("title")
        )
    writer_context = None
    writer: TextIO | None = None

    try:
        for _company_dir, original in iter_jobs(input_root):
            is_misattributed = (
                original.get("company_name") == MISATTRIBUTED_COMPANY
                and CORRECT_SOURCE_DOMAIN
                in str((original.get("source") or {}).get("url", ""))
            )
            if is_misattributed and str(original.get("title") or "").strip() in corrected_titles:
                attribution_duplicates_removed += 1
                continue
            if total % records_per_shard == 0:
                if writer_context is not None:
                    writer_context.__exit__(None, None, None)
                shard_path = output_root / f"jobs-{len(shard_paths):03d}.jsonl.gz"
                shard_paths.append(shard_path)
                writer_context = deterministic_gzip_text(shard_path)
                writer = writer_context.__enter__()

            job, reconstructed = normalize_job(original)
            if reconstructed:
                reconstructed_full_jd += 1
            if not job["full_jd"]:
                missing_full_jd += 1
            company = str(job.get("company_name") or "未标注公司")
            primary = str(job.get("source", {}).get("platform") or "unknown")
            observed_sources = {primary}
            observed_sources.update(
                str(item.get("platform"))
                for item in job.get("duplicate_sources", [])
                if isinstance(item, dict) and item.get("platform")
            )
            company_counts[company] += 1
            company_sources.setdefault(company, set()).update(observed_sources)
            primary_sources[primary] += 1
            all_sources.update(observed_sources)
            assert writer is not None
            writer.write(json.dumps(job, ensure_ascii=False, separators=(",", ":")) + "\n")
            total += 1
    finally:
        if writer_context is not None:
            writer_context.__exit__(None, None, None)

    if missing_full_jd:
        raise ValueError(f"{missing_full_jd} records have no complete full_jd")

    with (output_root / "company_index.csv").open("w", encoding="utf-8", newline="") as stream:
        writer_csv = csv.writer(stream, lineterminator="\n")
        writer_csv.writerow(["company_name", "jobs", "sources"])
        for company in sorted(company_counts):
            writer_csv.writerow(
                [company, company_counts[company], ",".join(sorted(company_sources[company]))]
            )

    manifest = {
        "schema_version": "2.0",
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "format": "gzip-compressed JSON Lines",
        "record_order": "company directory name, then source record order",
        "records_per_shard": records_per_shard,
        "jobs": total,
        "companies": len(company_counts),
        "all_jobs_have_full_jd": missing_full_jd == 0,
        "reconstructed_full_jd": reconstructed_full_jd,
        "data_quality_corrections": {
            "misattributed_company": MISATTRIBUTED_COMPANY,
            "correct_company": CORRECT_COMPANY,
            "duplicate_records_removed": attribution_duplicates_removed,
        },
        "primary_source_counts": dict(primary_sources.most_common()),
        "source_presence_counts": dict(all_sources.most_common()),
        "shards": [
            {
                "path": path.name,
                "bytes": path.stat().st_size,
                "sha256": file_sha256(path),
            }
            for path in shard_paths
        ],
        "removed_redundancy": [
            "raw collector responses",
            "generated per-company Markdown",
            "duplicate per-source aggregate databases",
        ],
    }
    (output_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_root", type=Path, help="Legacy data/main directory")
    parser.add_argument("output_root", type=Path, help="Compact dataset directory")
    parser.add_argument("--records-per-shard", type=int, default=5000)
    args = parser.parse_args()
    if args.records_per_shard < 1:
        parser.error("--records-per-shard must be positive")
    manifest = build_dataset(
        args.input_root.resolve(), args.output_root.resolve(), args.records_per_shard
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
