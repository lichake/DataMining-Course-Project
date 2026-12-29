import json

import pytest

from official_careers.config import ConfigError, load_config
from official_careers.models import Job
from official_careers.report import write_reports


def test_load_config_resolves_output(tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    path = config_dir / "companies.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "output_dir": "output/test",
                "companies": [
                    {"id": "example", "name": "示例", "homepage": "https://example.com/"}
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    config = load_config(path)
    assert config.companies[0].key == "example"
    assert config.output_dir == str((tmp_path / "output" / "test").resolve())


def test_rejects_duplicate_company(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "companies": [
                    {"name": "重复", "homepage": "https://a.example/"},
                    {"name": "重复", "homepage": "https://b.example/"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Duplicate"):
        load_config(path)


def test_writes_json_and_markdown_reports(tmp_path):
    jobs = [
        Job(
            company="示例",
            tier="Tier0",
            title="机器人软件工程师",
            location="深圳",
            url="https://example.com/jobs/1",
            source_url="https://example.com/careers",
        )
    ]
    write_reports(tmp_path, jobs)
    payload = json.loads((tmp_path / "all_jobs.json").read_text(encoding="utf-8"))
    assert payload["total"] == 1
    assert "机器人软件工程师" in (tmp_path / "jobs.md").read_text(encoding="utf-8")
