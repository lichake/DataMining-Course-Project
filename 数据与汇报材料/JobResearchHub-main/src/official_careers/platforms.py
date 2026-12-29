from __future__ import annotations

import base64
import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .models import CompanyConfig, Job, clean_text


DJI_IV = b"de7c21ed8d6f50fe"


def local_name(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float)):
        return clean_text(value)
    if isinstance(value, list):
        return " / ".join(dict.fromkeys(filter(None, (local_name(item) for item in value))))
    if isinstance(value, dict):
        for key in (
            "i18n_name",
            "name",
            "zh_cn",
            "zh-CN",
            "en_name",
            "en_us",
            "label",
            "title",
        ):
            if key in value:
                result = local_name(value[key])
                if result:
                    return result
    return ""


def _timestamp_ms(value: Any) -> str:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return clean_text(value)
    if number > 10_000_000_000:
        number //= 1000
    return datetime.fromtimestamp(number, tz=timezone.utc).isoformat(timespec="seconds")


def _feishu_location(record: dict[str, Any]) -> str:
    values = [*record.get("city_list", []), record.get("city_info")]
    return "、".join(dict.fromkeys(filter(None, (local_name(item) for item in values))))


def _feishu_url(source_url: str, job_id: str) -> str:
    parts = urlsplit(source_url)
    path = parts.path.rstrip("/")
    # Strip list query parameters before constructing a detail URL. Some
    # Feishu-powered portals (notably ByteDance) use /position/list?filters=...
    # for the index but /position/<id>/detail for individual jobs.
    if path.endswith("/position/list"):
        path = path[: -len("/list")]
    elif not path.endswith("/position"):
        path = f"{path}/position"
    base = urlunsplit((parts.scheme, parts.netloc, path, "", ""))
    return f"{base}/{job_id}/detail"


def jobs_from_feishu_payloads(
    payloads: list[dict[str, Any]], company: CompanyConfig, source_url: str
) -> list[Job]:
    records: list[dict[str, Any]] = []
    for payload in payloads:
        data = payload.get("data")
        if isinstance(data, dict) and isinstance(data.get("job_post_list"), list):
            records.extend(item for item in data["job_post_list"] if isinstance(item, dict))
    jobs: list[Job] = []
    seen: set[str] = set()
    for record in records:
        job_id = clean_text(record.get("id"))
        title = clean_text(record.get("title"))
        if not job_id or not title or job_id in seen:
            continue
        seen.add(job_id)
        function = local_name(record.get("job_function"))
        parent_function = local_name((record.get("job_function") or {}).get("parent")) \
            if isinstance(record.get("job_function"), dict) else ""
        tags = [
            local_name(record.get("job_subject")),
            *[local_name(item) for item in record.get("tag_list", []) or []],
        ]
        jobs.append(
            Job(
                company=company.name,
                tier=company.tier,
                title=title,
                url=_feishu_url(source_url, job_id),
                apply_url=_feishu_url(source_url, job_id),
                source_url=source_url,
                source_kind="feishu-api",
                location=_feishu_location(record),
                department=local_name(record.get("department_info")),
                category=" - ".join(part for part in [parent_function, function] if part),
                employment_type=local_name(record.get("recruit_type")),
                description=clean_text(record.get("description")),
                requirements=clean_text(record.get("requirement")),
                published_at=_timestamp_ms(record.get("publish_time")),
                tags=[tag for tag in tags if tag],
                raw=record,
            ).normalize()
        )
    return jobs


def decrypt_dji_envelope(envelope: dict[str, Any]) -> dict[str, Any]:
    key = clean_text(envelope.get("necromancer")).encode("utf-8")
    ciphertext = base64.b64decode(envelope.get("data", ""))
    if len(key) != 16 or not ciphertext:
        raise ValueError("Invalid DJI encrypted envelope")
    decryptor = Cipher(algorithms.AES(key), modes.CBC(DJI_IV)).decryptor()
    padded = decryptor.update(ciphertext) + decryptor.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    plain = unpadder.update(padded) + unpadder.finalize()
    return json.loads(plain.decode("utf-8"))


def _dji_locations(record: dict[str, Any]) -> str:
    locations = record.get("locations") or ([record["location"]] if record.get("location") else [])
    values: list[str] = []
    for item in locations:
        if isinstance(item, str):
            values.append(clean_text(item))
        elif isinstance(item, dict):
            values.append(
                " ".join(
                    filter(
                        None,
                        (
                            clean_text(item.get("country")),
                            clean_text(item.get("provinceName") or item.get("province")),
                            clean_text(item.get("cityName") or item.get("city")),
                            clean_text(item.get("districtName") or item.get("district")),
                            clean_text(item.get("address")),
                        ),
                    )
                )
            )
    return "、".join(dict.fromkeys(value for value in values if value))


def _dji_description(value: Any) -> tuple[str, str]:
    soup = BeautifulSoup(str(value or ""), "html.parser")
    lines = [clean_text(line) for line in soup.get_text("\n").splitlines()]
    lines = [line for line in lines if line]
    requirement_markers = {"任职要求", "职位要求", "岗位要求", "任职资格"}
    split_at = next(
        (
            index
            for index, line in enumerate(lines)
            if line.rstrip("：:").strip() in requirement_markers
        ),
        None,
    )
    if split_at is None:
        return "\n".join(lines), ""
    return "\n".join(lines[:split_at]), "\n".join(lines[split_at + 1 :])


def jobs_from_dji_payloads(
    payloads: list[dict[str, Any]], company: CompanyConfig, source_url: str
) -> list[Job]:
    records: list[dict[str, Any]] = []
    for payload in payloads:
        if "necromancer" not in payload or "data" not in payload:
            continue
        try:
            decoded = decrypt_dji_envelope(payload)
        except (ValueError, json.JSONDecodeError):
            continue
        if decoded.get("code") == 0 and isinstance(decoded.get("data", {}).get("jobs"), list):
            records.extend(item for item in decoded["data"]["jobs"] if isinstance(item, dict))
    jobs: list[Job] = []
    seen: set[str] = set()
    for record in records:
        job_id = clean_text(record.get("id"))
        title = clean_text(record.get("title"))
        if not job_id or not title or job_id in seen:
            continue
        seen.add(job_id)
        separator = "&" if "?" in source_url else "?"
        url = f"{source_url}{separator}jobId={job_id}"
        description, requirements = _dji_description(record.get("jobDescription"))
        jobs.append(
            Job(
                company=company.name,
                tier=company.tier,
                title=title,
                url=url,
                apply_url=url,
                source_url=source_url,
                source_kind="dji-api",
                location=_dji_locations(record),
                department=local_name(record.get("department")),
                category=local_name(record.get("zhineng")),
                employment_type=clean_text(record.get("hireMode")),
                description=description,
                requirements=requirements,
                published_at=clean_text(record.get("publishedAt")),
                raw=record,
            ).normalize()
        )
    return jobs
