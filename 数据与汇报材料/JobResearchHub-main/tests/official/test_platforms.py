import base64
import json

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from official_careers.models import CompanyConfig
from official_careers.platforms import (
    DJI_IV,
    decrypt_dji_envelope,
    jobs_from_dji_payloads,
    jobs_from_feishu_payloads,
)


def company(adapter: str) -> CompanyConfig:
    return CompanyConfig(
        key="example",
        name="示例公司",
        homepage="https://example.com",
        tier="Tier0",
        adapter=adapter,
    )


def encrypt_dji(payload: dict, key: bytes = b"0123456789abcdef") -> dict:
    padder = padding.PKCS7(128).padder()
    padded = padder.update(json.dumps(payload, ensure_ascii=False).encode()) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(DJI_IV)).encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()
    return {
        "necromancer": key.decode(),
        "data": base64.b64encode(ciphertext).decode(),
    }


def test_feishu_job_post_list_conversion_and_deduplication():
    payload = {
        "code": 0,
        "data": {
            "job_post_list": [
                {
                    "id": "123",
                    "title": "嵌入式软件工程师",
                    "description": "负责嵌入式平台开发",
                    "requirement": "熟悉 C/C++ 和 RTOS",
                    "city_list": [{"name": "深圳"}, {"name": "上海"}],
                    "department_info": {"name": "研发部"},
                    "publish_time": 1_700_000_000_000,
                },
                {"id": "123", "title": "重复岗位"},
            ]
        },
    }
    jobs = jobs_from_feishu_payloads(
        [payload], company("feishu"), "https://example.jobs.feishu.cn/campus/position"
    )

    assert len(jobs) == 1
    assert jobs[0].title == "嵌入式软件工程师"
    assert jobs[0].location == "深圳、上海"
    assert jobs[0].requirements == "熟悉 C/C++ 和 RTOS"
    assert jobs[0].url.endswith("/position/123/detail")
    assert jobs[0].source_kind == "feishu-api"


def test_dji_envelope_decryption_and_job_conversion():
    decoded = {
        "code": 0,
        "data": {
            "jobs": [
                {
                    "id": "456",
                    "title": "机器人软件工程师",
                    "jobDescription": (
                        "<p>工作职责：</p><p>负责机器人控制软件开发</p>"
                        "<p>任职要求：</p><p>熟悉 C++ 和 ROS 2</p>"
                    ),
                    "locations": [
                        {"country": "中国", "provinceName": "广东省", "cityName": "深圳市"}
                    ],
                    "department": {"name": "研发部"},
                    "zhineng": {"name": "软件类"},
                    "hireMode": "校园招聘",
                }
            ]
        },
    }
    envelope = encrypt_dji(decoded)

    assert decrypt_dji_envelope(envelope) == decoded
    jobs = jobs_from_dji_payloads(
        [envelope], company("dji"), "https://apply.careers.dji.com/campus-recruitment/dji/143359"
    )
    assert len(jobs) == 1
    assert jobs[0].title == "机器人软件工程师"
    assert jobs[0].location == "中国 广东省 深圳市"
    assert jobs[0].description == "工作职责： 负责机器人控制软件开发"
    assert jobs[0].requirements == "熟悉 C++ 和 ROS 2"
    assert jobs[0].url.endswith("?jobId=456")
    assert jobs[0].source_kind == "dji-api"
