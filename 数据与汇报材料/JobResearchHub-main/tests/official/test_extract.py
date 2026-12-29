from pathlib import Path

from official_careers.extract import (
    discover_career_links,
    discover_next_links,
    extract_detail_text,
    extract_jobs,
)
from official_careers.models import CompanyConfig, Job


HTML = (Path(__file__).parent / "fixtures" / "careers.html").read_text(encoding="utf-8")


def company() -> CompanyConfig:
    return CompanyConfig(
        key="example",
        name="示例机器人",
        homepage="https://example.com/",
        selectors={
            "job": ".job-card",
            "title": ".job-title",
            "link": ".job-title",
            "location": ".location",
            "department": ".department",
        },
    )


def test_extracts_jsonld_and_selector_jobs():
    jobs = extract_jobs(HTML, company(), "https://example.com/careers")
    assert {job.title for job in jobs} == {"机器人软件工程师", "嵌入式软件工程师"}
    embedded = next(job for job in jobs if job.title == "嵌入式软件工程师")
    assert embedded.location == "深圳"
    assert embedded.url == "https://example.com/position/embedded"


def test_discovers_career_and_next_links():
    assert discover_career_links(HTML, "https://example.com/") == [
        "https://example.com/join-us"
    ]
    assert discover_next_links(HTML, "https://example.com/careers") == [
        "https://example.com/careers?page=2"
    ]


def test_job_key_falls_back_when_source_and_job_url_match():
    first = Job("示例", "岗位 A", "https://example.com/jobs", "https://example.com/jobs")
    second = Job("示例", "岗位 B", "https://example.com/jobs", "https://example.com/jobs")
    assert first.key != second.key


def test_extract_detail_text_falls_back_to_body():
    html = """
    <html><body><nav>人才招聘</nav><div>职位描述</div>
    <div>负责产品规划、跨团队协作、需求分析和项目交付，持续改进产品体验并跟踪业务指标。</div>
    <div>职位要求</div><div>本科及以上学历，三年以上相关经验，具有良好的沟通能力和执行能力。</div>
    </body></html>
    """
    description, requirements = extract_detail_text(html, {})
    assert "负责产品规划" in description
    assert "本科及以上学历" in requirements


def test_generic_links_ignore_numeric_pagination():
    config = CompanyConfig(key="x", name="示例", homepage="https://example.com/jobs")
    html = '<a href="/jobs?page=2">2</a><a href="/job/123">算法工程师</a>'
    jobs = extract_jobs(html, config, config.homepage)
    assert [job.title for job in jobs] == ["算法工程师"]
