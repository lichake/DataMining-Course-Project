#!/usr/bin/env python3
"""Verify compact dataset hashes, counts, required fields, and label references."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any, Iterator


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = PROJECT_ROOT / "data" / "main"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def iter_jsonl_gzip(path: Path) -> Iterator[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"Expected an object at {path}:{line_number}")
            yield value


def verify(dataset_root: Path) -> dict[str, Any]:
    manifest_path = dataset_root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_shards = manifest.get("shards", [])
    if not expected_shards:
        raise ValueError("manifest has no shards")

    record_ids: set[str] = set()
    companies: set[str] = set()
    source_counts: Counter[str] = Counter()
    jobs = 0
    for shard in expected_shards:
        path = dataset_root / shard["path"]
        if path.stat().st_size != shard["bytes"]:
            raise ValueError(f"size mismatch: {path}")
        if sha256(path) != shard["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {path}")
        for job in iter_jsonl_gzip(path):
            record_id = str(job.get("record_id") or "")
            if not record_id:
                raise ValueError(f"record without record_id in {path}")
            if record_id in record_ids:
                raise ValueError(f"duplicate record_id: {record_id}")
            if not str(job.get("full_jd") or "").strip():
                raise ValueError(f"record without full_jd: {record_id}")
            source = str((job.get("source") or {}).get("platform") or "unknown")
            record_ids.add(record_id)
            companies.add(str(job.get("company_name") or "未标注公司"))
            source_counts[source] += 1
            jobs += 1

    if jobs != manifest["jobs"]:
        raise ValueError(f"job count mismatch: {jobs} != {manifest['jobs']}")
    if len(companies) != manifest["companies"]:
        raise ValueError(
            f"company count mismatch: {len(companies)} != {manifest['companies']}"
        )
    if dict(source_counts) != manifest["primary_source_counts"]:
        raise ValueError(
            f"source counts mismatch: {dict(source_counts)} != "
            f"{manifest['primary_source_counts']}"
        )

    labels_path = dataset_root / "competition_labels.jsonl.gz"
    labels_manifest_path = dataset_root / "competition_labels.manifest.json"
    labels_manifest = json.loads(labels_manifest_path.read_text(encoding="utf-8"))
    if labels_path.stat().st_size != labels_manifest["bytes"]:
        raise ValueError("competition label size mismatch")
    if sha256(labels_path) != labels_manifest["sha256"]:
        raise ValueError("competition label SHA-256 mismatch")
    label_ids: set[str] = set()
    for label in iter_jsonl_gzip(labels_path):
        record_id = str(label.get("record_id") or "")
        if not record_id or record_id not in record_ids:
            raise ValueError(f"orphan competition label: {record_id}")
        if record_id in label_ids:
            raise ValueError(f"duplicate competition label: {record_id}")
        label_ids.add(record_id)
    if len(label_ids) != labels_manifest["records"]:
        raise ValueError("competition label count mismatch")

    return {
        "status": "ok",
        "jobs": jobs,
        "companies": len(companies),
        "primary_source_counts": dict(source_counts),
        "competition_labels": len(label_ids),
        "shards": len(expected_shards),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-root", type=Path, default=DEFAULT_DATASET)
    args = parser.parse_args()
    result = verify(args.dataset_root.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
