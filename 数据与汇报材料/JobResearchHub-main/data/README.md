# Data

The repository contains one canonical, deduplicated full-JD dataset. It does not keep separate BOSS, Liepin, Nowcoder, and official-site mirrors.

## Dataset layout

| Path | Purpose |
|---|---|
| `main/jobs-*.jsonl.gz` | Full normalized job records in gzip JSON Lines shards |
| `main/manifest.json` | Counts, source coverage, shard hashes, and data-quality corrections |
| `main/company_index.csv` | Company-level job counts and source coverage |
| `main/competition_labels.jsonl.gz` | Competition categories keyed by `record_id`; contains no JD copy |
| `research_snapshot.json` | Small aggregate snapshot used by documentation |

Every job record includes one complete `full_jd`, structured duties and requirements, the primary source, and any duplicate source references. Collector-specific raw responses and generated per-company Markdown are intentionally excluded.

## Querying records

Read the manifest:

```powershell
python scripts/data/query_dataset.py --summary
```

Verify shard hashes, unique IDs, source counts, complete JDs, and label references:

```powershell
python scripts/data/verify_dataset.py
```

Return one official-site C++ job with its complete JD:

```powershell
python scripts/data/query_dataset.py --source official --title "C++" --limit 1 --pretty
```

Filter by a competition label:

```powershell
python scripts/data/query_dataset.py --category "RoboMaster" --limit 5 --pretty
```

## Rebuilding the compact dataset

The input is the legacy `data/main/<company>/jobs.json` layout:

```powershell
python scripts/data/compact_dataset.py path/to/legacy/data/main data/main
```

The converter removes raw response copies, generated Markdown, and duplicate source databases. It also corrects the known Hai Robotics attribution error documented in `manifest.json`.

## Data terms

The MIT license applies to code and original documentation, not third-party job descriptions. Job text and company names remain subject to their original publishers' rights and platform terms. The snapshot is intended for research and personal analysis; verify each source before redistribution or commercial use.
