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


def test_boss_helpers_detect_verification_and_normalize_urls():
    boss = load_script("crawl_boss", "scripts/sources/boss/crawl_boss.py")

    assert boss.is_blocked("请完成安全验证后继续访问")
    assert not boss.is_blocked("机器人算法工程师招聘列表")
    assert boss.canonical_url("https://www.zhipin.com/job_detail/abc.html?ka=search") == (
        "https://www.zhipin.com/job_detail/abc.html"
    )


def test_official_wrapper_supplies_repository_config():
    official = load_script(
        "crawl_official", "scripts/sources/official/crawl_official.py"
    )

    arguments = official.with_default_config(["check"])

    assert arguments[0] == "--config"
    assert Path(arguments[1]) == ROOT / "config" / "companies.example.json"
    assert arguments[-1] == "check"


def test_liepin_card_mapping_and_company_filter():
    liepin = load_script("crawl_liepin_api", "scripts/sources/liepin/crawl_liepin_api.py")
    card = {
        "job": {
            "jobId": "123",
            "jobTitle": "算法工程师",
            "dqName": "深圳",
            "salary": "20-30k",
        },
        "comp": {"compName": "示例科技"},
    }

    record = liepin.card_to_record(card, "全国", 0, "https://www.liepin.com/zhaopin/")

    assert record["url"] == "https://www.liepin.com/job/123.shtml"
    assert record["title"] == "算法工程师"
    assert record["company"] == "示例科技"
    assert liepin.company_matches_target("银河通用机器人", "公司:银河通用")


def test_nowcoder_normalization_keeps_complete_jd():
    nowcoder = load_script(
        "crawl_nowcoder", "scripts/sources/nowcoder/crawl_nowcoder.py"
    )
    item = {
        "id": 42,
        "jobTitle": "嵌入式工程师",
        "companyName": "示例科技",
        "description": "<p>负责固件开发。</p><p>任职要求：熟悉 C++。</p>",
    }

    record = nowcoder.normalize_job(item, {})

    assert record["nowcoder_url"].endswith("/42")
    assert "负责固件开发" in record["full_jd"]
    assert "熟悉 C++" in record["full_jd"]
