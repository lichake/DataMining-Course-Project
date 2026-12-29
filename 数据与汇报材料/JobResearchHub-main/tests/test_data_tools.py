from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_compact_dataset_and_query(tmp_path):
    compact = load_script("compact_dataset", "scripts/data/compact_dataset.py")
    query = load_script("query_dataset", "scripts/data/query_dataset.py")

    manifest = compact.build_dataset(ROOT / "tests/fixtures/dataset", tmp_path, 2)
    jobs = list(query.iter_jobs(tmp_path))

    assert manifest["jobs"] == 4
    assert len(manifest["shards"]) == 2
    assert len(jobs) == 4
    assert all(job["full_jd"] for job in jobs)
    assert all("raw" not in job for job in jobs)
    assert any("RoboMaster" in job["full_jd"] for job in jobs)
