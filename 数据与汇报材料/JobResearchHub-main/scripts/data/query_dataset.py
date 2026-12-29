#!/usr/bin/env python3
"""Query the compact full-JD dataset without extracting it."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any, Iterator


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = PROJECT_ROOT / "data" / "main"


def iter_jobs(dataset_root: Path) -> Iterator[dict[str, Any]]:
    shards = sorted(dataset_root.glob("jobs-*.jsonl.gz"))
    if not shards:
        raise FileNotFoundError(f"No jobs-*.jsonl.gz shards in {dataset_root}")
    for path in shards:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError(f"Expected an object at {path}:{line_number}")
                yield record


def matching_label_ids(labels_path: Path, category: str) -> set[str]:
    category_folded = category.casefold()
    result: set[str] = set()
    with gzip.open(labels_path, "rt", encoding="utf-8") as stream:
        for line in stream:
            label = json.loads(line)
            categories = label.get("competition_categories", [])
            if any(category_folded in str(item).casefold() for item in categories):
                result.add(str(label.get("record_id", "")))
    return result


def contains(value: Any, query: str | None) -> bool:
    return not query or query.casefold() in str(value or "").casefold()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-root", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--source", help="Primary source: boss, liepin, nowcoder, or official")
    parser.add_argument("--company", help="Company name substring")
    parser.add_argument("--title", help="Job title substring")
    parser.add_argument("--category", help="Competition category substring")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--pretty", action="store_true", help="Pretty-print a JSON array")
    parser.add_argument("--summary", action="store_true", help="Print manifest and exit")
    args = parser.parse_args()
    dataset_root = args.dataset_root.resolve()

    if args.summary:
        print((dataset_root / "manifest.json").read_text(encoding="utf-8"), end="")
        return
    if args.limit < 1:
        parser.error("--limit must be positive")

    label_ids: set[str] | None = None
    if args.category:
        labels_path = dataset_root / "competition_labels.jsonl.gz"
        if not labels_path.exists():
            parser.error(f"classification labels not found: {labels_path}")
        label_ids = matching_label_ids(labels_path, args.category)

    matches: list[dict[str, Any]] = []
    for job in iter_jobs(dataset_root):
        source = (job.get("source") or {}).get("platform", "")
        if not contains(source, args.source):
            continue
        if not contains(job.get("company_name"), args.company):
            continue
        if not contains(job.get("title"), args.title):
            continue
        if label_ids is not None and str(job.get("record_id", "")) not in label_ids:
            continue
        matches.append(job)
        if len(matches) >= args.limit:
            break

    if args.pretty:
        json.dump(matches, sys.stdout, ensure_ascii=False, indent=2)
        print()
    else:
        for job in matches:
            print(json.dumps(job, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
