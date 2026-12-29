from official_careers.api import dig, job_from_api
from official_careers.models import CompanyConfig


def test_dig_and_api_mapping():
    record = {
        "name": "控制算法工程师",
        "place": {"name": "深圳"},
        "detail": "/jobs/42",
    }
    company = CompanyConfig(key="example", name="示例", homepage="https://example.com/")
    job = job_from_api(
        record,
        company,
        "https://example.com/api/jobs",
        {"title": "name", "location": "place.name", "url": "detail"},
    )
    assert dig(record, "place.name") == "深圳"
    assert job is not None
    assert job.title == "控制算法工程师"
    assert job.location == "深圳"
    assert job.url == "https://example.com/jobs/42"
