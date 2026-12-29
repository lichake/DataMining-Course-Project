#!/usr/bin/env python3
"""Extract jobs whose JD mentions competitions or awards."""

from __future__ import annotations

import json
import hashlib
import argparse
import gzip
import io
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


WORKSPACE = Path(__file__).resolve().parents[2]
DATASET_ROOT = Path(
    os.environ.get(
        "COMPETITION_DATASET_ROOT",
        str(WORKSPACE / "data" / "main"),
    )
).resolve()
OUTPUT_DIR = WORKSPACE / "analysis" / ".work"
OUTPUT_DIR = Path(
    os.environ.get("COMPETITION_OUTPUT_DIR", str(OUTPUT_DIR))
).resolve()
SOURCE_DATASET = os.environ.get("COMPETITION_SOURCE_DATASET", str(DATASET_ROOT))
OUTPUT_JSON = OUTPUT_DIR / "competition_preferred_jobs.json"
OUTPUT_MD = OUTPUT_DIR / "competition_preferred_jobs.md"
PUBLIC_OUTPUT_MD = WORKSPACE / "analysis" / "competition_classification.md"

PREFERENCE_RE = re.compile(
    r"优先(?:考虑|录用|聘用|选择|推荐)?|加分项?|可加分|优先者|优先候选"
)

# Detailed taxonomy used for the final report.
SPECIFIC_COMPETITION_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "RoboMaster 机甲大师赛（RM）": [
        re.compile(r"Robo\s*Masters?", re.I),
        re.compile(r"Robot\s*Masters?", re.I),
        re.compile(r"机甲大师", re.I),
    ],
    "Robocon 亚太大学生机器人大赛（RC）": [
        re.compile(r"Robocon", re.I),
        re.compile(r"亚太大学生机器人大赛", re.I),
    ],
    "全国大学生智能汽车竞赛（智能车）": [
        re.compile(r"全国大学生智能汽车竞赛", re.I),
        re.compile(r"智能(?:汽)?车(?:竞赛|大赛|比赛)", re.I),
        re.compile(r"智能(?:汽)?车.{0,24}(?:竞赛|大赛|比赛)", re.I),
        re.compile(r"飞思卡尔(?:杯)?智能车", re.I),
    ],
    "全国大学生电子设计竞赛（电赛/NUEDC）": [
        re.compile(r"全国大学生电子设计(?:竞赛|大赛)", re.I),
        re.compile(r"全国电赛", re.I),
        re.compile(r"(?<![A-Za-z0-9])NUEDC(?![A-Za-z0-9])", re.I),
        re.compile(r"电子(?:类)?设计(?:类)?(?:竞赛|大赛|比赛)", re.I),
        re.compile(r"(?<!研)电赛", re.I),
    ],
    "中国研究生电子设计竞赛（研电赛）": [
        re.compile(r"研究生电子设计竞赛", re.I),
        re.compile(r"研电赛", re.I),
    ],
    "全国大学生物联网设计竞赛（华为杯）": [
        re.compile(r"全国大学生物联网设计大赛", re.I),
        re.compile(r"物联网设计(?:竞赛|大赛)", re.I),
        re.compile(r"华为杯", re.I),
    ],
    "ACM/ICPC/CCPC 程序设计竞赛": [
        re.compile(r"(?<![A-Za-z0-9])ACM(?:\s*[-/]?\s*ICPC)?(?![A-Za-z0-9])", re.I),
        re.compile(r"(?<![A-Za-z0-9])ICPC(?![A-Za-z0-9])", re.I),
        re.compile(r"(?<![A-Za-z0-9])CCPC(?![A-Za-z0-9])", re.I),
    ],
    "NOI/IOI 信息学奥林匹克竞赛": [
        re.compile(r"(?<![A-Za-z0-9])NOI(?![A-Za-z0-9])", re.I),
        re.compile(r"(?<![A-Za-z0-9])IOI(?![A-Za-z0-9])", re.I),
        re.compile(r"(?<![A-Za-z0-9])NO[lI](?![A-Za-z0-9])", re.I),
        re.compile(r"(?<![A-Za-z0-9])[lI]OI(?![A-Za-z0-9])", re.I),
        re.compile(r"信息学(?:奥赛|竞赛)", re.I),
        re.compile(r"全国信息学竞赛", re.I),
    ],
    "蓝桥杯全国软件和信息技术专业人才大赛": [re.compile(r"蓝桥杯", re.I)],
    "CTF/网络安全攻防竞赛": [
        re.compile(r"(?<![A-Za-z0-9])CTF(?![A-Za-z0-9])", re.I),
        re.compile(r"网络攻防竞赛", re.I),
        re.compile(r"安全攻防比赛", re.I),
        re.compile(r"网络安全(?:大赛|竞赛|比赛)", re.I),
    ],
    "Kaggle 数据科学竞赛": [re.compile(r"Kaggle", re.I)],
    "阿里天池竞赛": [re.compile(r"天池(?:大赛|竞赛)", re.I)],
    "TopCoder 算法竞赛": [re.compile(r"Top\s*Coder", re.I)],
    "ASC/PAC/ISC/IPCC/SC 超算竞赛": [
        re.compile(r"(?<![A-Za-z0-9])(?:ASC|PAC|ISC|IPCC|SC)(?:\s*[/、]\s*(?:ASC|PAC|ISC|IPCC|SC))*等?竞赛", re.I),
        re.compile(r"超算(?:竞赛|大赛|比赛)", re.I),
    ],
    "数学建模竞赛（国赛/美赛）": [
        re.compile(r"数学建模(?:竞赛|大赛|比赛|获奖)", re.I),
        re.compile(r"美赛(?:获奖|竞赛|比赛)", re.I),
    ],
    "IMO/CMO 数学奥林匹克竞赛": [
        re.compile(r"数学奥(?:赛|林匹克)", re.I),
    ],
    "挑战杯": [re.compile(r"挑战杯", re.I)],
    "互联网+/中国国际大学生创新大赛": [
        re.compile(r"互联网\+", re.I),
        re.compile(r"中国国际大学生创新大赛", re.I),
    ],
    "华为开发者大赛": [re.compile(r"华为开发者大赛", re.I)],
    "华为软件精英挑战赛": [re.compile(r"华为软件精英挑战赛", re.I)],
    "华为 ICT 大赛": [re.compile(r"华为\s*ICT\s*大赛", re.I)],
    "全国大学生机械设计/机械创新设计大赛": [
        re.compile(r"大学生机械(?:创新)?设计大赛", re.I),
        re.compile(r"机械创新设计(?:竞赛|大赛)", re.I),
        re.compile(r"机器人创新设计大赛", re.I),
    ],
    "全国大学生工业设计大赛": [re.compile(r"全国大学生工业设计大赛", re.I)],
    "全国大学生工程训练综合能力竞赛": [re.compile(r"工程训练综合能力竞赛", re.I)],
    "全国大学生集成电路创新创业大赛": [re.compile(r"集成电路创新创业大赛", re.I)],
    "VEX/FTC/FRC 机器人竞赛": [
        re.compile(r"(?<![A-Za-z0-9])(?:VEX|FTC|FRC)(?![A-Za-z0-9]).{0,16}(?:机器人|竞赛|大赛|比赛|参赛)", re.I),
        re.compile(r"(?:机器人|竞赛|大赛|比赛).{0,16}(?<![A-Za-z0-9])(?:VEX|FTC|FRC)(?![A-Za-z0-9])", re.I),
    ],
    "RoboCup/机器人足球比赛": [
        re.compile(r"RoboCup", re.I),
        re.compile(r"机器人足球比赛", re.I),
    ],
    "无人机竞赛": [re.compile(r"无人机(?:竞赛|大赛|比赛)", re.I)],
    "航模/大学生方程式大赛": [
        re.compile(r"航模.{0,20}(?:竞赛|大赛|比赛|赛事|参赛|方程式大赛)", re.I),
        re.compile(r"方程式(?:汽车)?(?:竞赛|大赛|比赛)|大学生方程式|(?<![A-Za-z0-9])FSAC(?![A-Za-z0-9])", re.I),
    ],
    "DARPA 挑战赛": [re.compile(r"DARPA挑战赛", re.I)],
    "VLN 视觉语言导航挑战赛": [re.compile(r"VLN挑战赛", re.I)],
    "Hackathon/黑客松竞赛": [
        re.compile(r"Hackathon", re.I),
        re.compile(r"黑客松", re.I),
    ],
    "ICDAR 文档分析识别竞赛": [re.compile(r"ICDAR.*比赛", re.I)],
    "KDD Cup 数据挖掘竞赛": [re.compile(r"KDD\s*Cup", re.I)],
    "Game Jam/Ludum Dare 游戏开发竞赛": [
        re.compile(r"Game\s*Jam", re.I),
        re.compile(r"Ludum\s*Dare", re.I),
        re.compile(r"GameJam", re.I),
    ],
    "自动驾驶公开数据集/挑战赛": [
        re.compile(r"Waymo\s+Open\s+Dataset\s+Challenges?", re.I),
        re.compile(r"Autonomous\s+Grand\s+Challenge", re.I),
        re.compile(r"KITTI\s*(?:/|、|,|，|\s)+AI\s*CITY", re.I),
        re.compile(r"(?:ImageNet|COCO|KITTI|Waymo).{0,28}(?:竞赛|大赛|比赛|挑战赛)", re.I),
    ],
}

GENERIC_COMPETITION_PATTERNS: dict[str, re.Pattern[str]] = {
    "未注明名称的编程/算法竞赛": re.compile(r"编程竞赛|程序设计竞赛|算法竞赛|编程大赛|算法大赛|程序竞赛|(?:编程|算法|代码).{0,16}(?:竞赛|大赛|比赛)", re.I),
    "未注明名称的 AI/机器学习竞赛": re.compile(r"(?:AI|人工智能|机器学习|深度学习|大模型|多模态|NLP|自然语言处理|数据挖掘|AIGC).{0,28}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,16}(?:AI|人工智能|机器学习|深度学习|大模型|NLP)", re.I),
    "未注明名称的计算机视觉/图像竞赛": re.compile(r"(?:计算机视觉|CV|CVPR|ICCV|ECCV|图像|视觉|人脸识别|ReID|三维重建|图形图像|视频/图像编码).{0,24}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,16}(?:计算机视觉|图像|视觉)", re.I),
    "未注明名称的数据科学/数据分析竞赛": re.compile(r"(?:数据科学|数据分析|数据类|公开数据集|相关数据集|benchmark|模型评测).{0,24}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,16}(?:数据科学|数据分析|数据类)", re.I),
    "未注明名称的软件开发/工程实践竞赛": re.compile(r"(?:前端|后端|软件开发|软件工程|嵌入式软件|GitHub|Flutter).{0,28}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,16}(?:前端|后端|软件开发|嵌入式软件)", re.I),
    "未注明名称的计算机/IT 技术竞赛": re.compile(r"计算机(?:类|相关)?(?:竞赛|大赛|比赛)|IT技术比赛|代码竞赛|软件相关比赛", re.I),
    "未注明名称的机器人/具身智能竞赛": re.compile(r"(?:机器人|具身智能).{0,28}(?:竞赛|大赛|比赛|赛事)|(?:竞赛|大赛|比赛).{0,16}(?:机器人|具身智能)", re.I),
    "未注明名称的智能驾驶/无人车竞赛": re.compile(r"(?:自动驾驶|智能驾驶|智驾|无人车|汽车领域).{0,24}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,16}(?:自动驾驶|智能驾驶|智驾|无人车)", re.I),
    "未注明名称的硬件/嵌入式竞赛": re.compile(r"(?:硬件|电子(?!类?设计)|电路|FPGA|MCU|嵌入式|传感器|传感系统).{0,28}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,16}(?:硬件|电子(?!类?设计)|电路|FPGA|MCU|嵌入式|传感器)|硬件类竞赛", re.I),
    "未注明名称的机械/工业工程竞赛": re.compile(r"(?:机械|机电|设备|智能制造|工业自动化).{0,24}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,16}(?:机械|机电|设备|智能制造)", re.I),
    "未注明名称的数学/建模竞赛": re.compile(r"数学(?:类)?竞赛|建模竞赛|建模大赛", re.I),
    "未注明名称的物理/力学竞赛": re.compile(r"(?:物理|力学).{0,16}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,12}(?:物理|力学)", re.I),
    "未注明名称的学科竞赛": re.compile(r"学科竞赛", re.I),
    "未注明名称的科创/创新创业竞赛": re.compile(r"科创竞赛|创新类大赛|创新大赛|创新创业(?:竞赛|大赛|比赛)|科技创新(?:竞赛|大赛)|互联网创业经历或创新创业比赛", re.I),
    # Keep electronic-design competitions in the dedicated NUEDC bucket.
    # The negative lookbehinds prevent the generic "设计竞赛" suffix from
    # reclassifying phrases such as "电子设计竞赛" or "电子类设计竞赛".
    "未注明名称的设计竞赛": re.compile(
        r"机械结构类竞赛|机械创新相关比赛|工业设计竞赛|(?<!电子)(?<!电子类)设计竞赛",
        re.I,
    ),
    "未注明名称的商业/营销/产品竞赛": re.compile(r"商业(?:营销)?(?:竞赛|大赛)|品牌推广类竞赛|市场类大赛|产品相关.*竞赛|互联网产品/创业大赛|游戏设计比赛", re.I),
    "未注明名称的金融/量化竞赛": re.compile(r"(?:金融工程|量化|金融|股票).{0,20}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,12}(?:金融工程|量化|金融)", re.I),
    "未注明名称的生物信息/医学竞赛": re.compile(r"(?:生物信息|生信|医学|医疗).{0,16}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,12}(?:生物信息|生信|医学)", re.I),
    "未注明名称的职业技能/行业竞赛": re.compile(r"技能大赛|行业大赛|职业技能竞赛|包装行业竞赛|财税类竞赛", re.I),
    "未注明名称的安全竞赛": re.compile(r"安全(?:竞赛|大赛|比赛)|攻防竞赛|攻防演练比赛", re.I),
    "未注明名称的其他工程/科研竞赛": re.compile(r"(?:研究型工程|学术会议|顶会论文|科研成果|课程设计|控制相关项目|演示实操).{0,28}(?:竞赛|大赛|比赛)|(?:竞赛|大赛|比赛).{0,16}(?:工程|科研|学术)", re.I),
    "未注明名称的其他技术竞赛": re.compile(r"高水平技术评测或竞赛|技术类竞赛|技术竞赛|开源(?:项目或|贡献或|相关)?比赛", re.I),
}

EXPLICIT_COMPETITION_RE = re.compile(r"竞赛|大赛|比赛|赛事|参赛", re.I)
AWARD_ONLY_RE = re.compile(r"获奖|奖项", re.I)
SUPPLEMENT_CANDIDATE_SIGNAL_RE = re.compile(
    r"经历|经验|参加|参与|参赛|获奖|成绩|名次|奖项|队员|同学|学生|竞赛者",
    re.I,
)
GENERIC_CATEGORY_NAMES = set(GENERIC_COMPETITION_PATTERNS) | {
    "未注明名称的竞赛经历",
    "未注明来源的奖项/获奖（可能非竞赛）",
}
# An award without a competition signal is not actionable for competition
# recommendations. It is removed here, while a JD with another real category
# is retained with only the actionable categories.
NON_COMPETITION_CATEGORIES = {
    "未注明来源的奖项/获奖（可能非竞赛）",
}

SECTION_MARKERS = re.compile(
    r"(?:任职要求|任职资格|职位要求|岗位要求|我们希望你|能力要求)[：:]?",
    re.I,
)


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalized(value: Any) -> str:
    return re.sub(r"\s+", "", clean_text(value)).lower()


GENERIC_LOCATION_NAMES = {
    normalized(value) for value in ["", "中国", "全国", "不限", "其他"]
}


def informative_locations(locations: list[str]) -> set[str]:
    return {
        normalized(location)
        for location in locations
        if normalized(location) not in GENERIC_LOCATION_NAMES
    }


def locations_compatible(left: list[str], right: list[str]) -> bool:
    left_info = informative_locations(left)
    right_info = informative_locations(right)
    return not left_info or not right_info or bool(left_info & right_info)


def merge_locations(left: list[str], right: list[str]) -> list[str]:
    left_info = informative_locations(left)
    right_info = informative_locations(right)
    if left_info or right_info:
        return list(
            dict.fromkeys(
                location
                for location in left + right
                if normalized(location) not in GENERIC_LOCATION_NAMES
            )
        )
    return list(dict.fromkeys(left + right))


def requirement_text(job: dict[str, Any]) -> tuple[str, str]:
    requirements = clean_text(job.get("requirements"))
    if requirements:
        return requirements, "requirements"
    full_jd = clean_text(job.get("full_jd"))
    markers = list(SECTION_MARKERS.finditer(full_jd))
    if markers:
        return full_jd[markers[-1].end() :].strip(), "full_jd_requirements_section"
    return full_jd, "full_jd_fallback"


def line_units(text: str) -> list[str]:
    units: list[str] = []
    for raw_line in text.splitlines():
        line = clean_text(raw_line)
        if not line:
            continue
        pieces = re.split(r"(?<=[。！？；;])\s*", line)
        units.extend(piece.strip() for piece in pieces if piece.strip())
    return units


def categories_in_text(text: str) -> list[str]:
    specific: list[str] = []
    for category, patterns in SPECIFIC_COMPETITION_PATTERNS.items():
        if any(pattern.search(text) for pattern in patterns):
            specific.append(category)

    # In comma/slash-separated lists, the competition suffix often appears only
    # once at the end, e.g. "机器人、电子设计、智能车大赛". Treat the earlier
    # "电子设计" item as the electronic-design competition in that context.
    if re.search(r"电子(?:类)?设计", text, re.I) and re.search(
        r"竞赛|大赛|比赛|参赛|获奖|经验者", text, re.I
    ):
        specific.append("全国大学生电子设计竞赛（电赛/NUEDC）")

    # RC/RM alone are accepted only in an explicit competition/robot-team context.
    if re.search(r"(?<![A-Za-z0-9])RC(?![A-Za-z0-9])", text, re.I) and re.search(
        r"机器人|竞赛|大赛|比赛|赛事|战队|队伍", text, re.I
    ):
        specific.append("Robocon 亚太大学生机器人大赛（RC）")
    if re.search(r"(?<![A-Za-z0-9])RM(?![A-Za-z0-9])", text, re.I) and re.search(
        r"机器人|竞赛|大赛|比赛|赛事|战队|队伍", text, re.I
    ):
        specific.append("RoboMaster 机甲大师赛（RM）")
    # Smart-car names are often written as one item in a slash/comma-separated
    # list of competitions, without repeating the word "competition".
    if re.search(r"智能(?:汽)?车", text, re.I) and re.search(
        r"竞赛|大赛|比赛|参赛|获奖|Robo\s*Master|Robot\s*Master|Robocon|电赛|NUEDC|ICPC",
        text,
        re.I,
    ):
        specific.append("全国大学生智能汽车竞赛（智能车）")
    if re.search(r"数学建模|数模", text, re.I) and re.search(
        r"竞赛|大赛|比赛|参赛|获奖|ACM|ICPC|CCPC|Kaggle|电赛|Robo",
        text,
        re.I,
    ):
        specific.append("数学建模竞赛（国赛/美赛）")
    # IMO/CMO are also common non-competition abbreviations (for example,
    # Chief Marketing Officer), so require explicit award/competition context.
    if re.search(r"(?<![A-Za-z0-9])(?:IMO|CMO)(?![A-Za-z0-9])", text, re.I) and re.search(
        r"竞赛|大赛|比赛|奥赛|奥林匹克|获奖|奖项|金牌|银牌|铜牌|成绩|经历",
        text,
        re.I,
    ):
        specific.append("IMO/CMO 数学奥林匹克竞赛")
    generic = [
        category
        for category, pattern in GENERIC_COMPETITION_PATTERNS.items()
        if pattern.search(text)
    ]
    unnamed_competition_signal = re.search(
        r"竞赛(?:奖项|经历|经验)|(?:国际级|国家级|相关|高水平|顶级).{0,8}(?:竞赛|大赛|比赛)",
        text,
        re.I,
    )
    if unnamed_competition_signal:
        generic.append("未注明名称的竞赛经历")
    if specific or generic:
        return list(dict.fromkeys(specific + generic))
    # Scholarships are not competition awards. Keep the unit eligible when it
    # contains another real competition/award signal after removing the term.
    fallback_text = re.sub(r"获?奖学金", "", text)
    if EXPLICIT_COMPETITION_RE.search(fallback_text):
        return ["未注明名称的竞赛经历"]
    if AWARD_ONLY_RE.search(fallback_text):
        return ["未注明来源的奖项/获奖（可能非竞赛）"]
    return []


def has_competition_signal(text: str) -> bool:
    return bool(categories_in_text(text))


def prefer_specific_categories(categories: list[str]) -> list[str]:
    # Keep every matched category. A JD can name one or more competitions while
    # also mentioning an unnamed competition experience or award requirement.
    return list(dict.fromkeys(categories))


def classification_type(categories: list[str]) -> str:
    if any(category in SPECIFIC_COMPETITION_PATTERNS for category in categories):
        return "具名赛事"
    if any(category in GENERIC_COMPETITION_PATTERNS for category in categories):
        return "未具名，但领域可判断"
    return "未具名，且领域不明确"


def screening_confidence(matches: list[dict[str, Any]]) -> str:
    categories = {
        category for match in matches for category in match.get("categories", [])
    }
    if categories == {"未注明来源的奖项/获奖（可能非竞赛）"}:
        return "需复核（奖项未明确来自竞赛）"
    return "JD直接提及"


def extract_matches(text: str) -> list[dict[str, Any]]:
    units = line_units(text)
    matches: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, unit in enumerate(units):
        categories = categories_in_text(unit)
        if not categories:
            continue
        context_start = max(0, index - 2)
        context_end = min(len(units), index + 3)
        context_units = units[context_start:context_end]
        context = "\n".join(context_units)

        # Avoid treating ordinary smart-car project experience as a competition.
        if categories == ["全国大学生智能汽车竞赛（智能车）"] and not re.search(
            r"竞赛|大赛|比赛|赛事|参赛|获奖", context, re.I
        ):
            continue

        # De-duplicate repeated requirement units, not their overlapping context
        # windows. Adjacent units can list different competitions while sharing
        # the same context; dropping the second unit would lose its categories.
        key = re.sub(r"\s+", "", unit)
        if key in seen:
            continue
        seen.add(key)
        matches.append(
            {
                "categories": categories,
                "matched_unit": unit,
                "context": context,
                "preference_in_same_unit": False,
                "preference_nearby": False,
                "preference_under_heading": False,
                "preference_evidence": "jd_mention",
            }
        )
    return matches


def supplemental_full_jd_matches(
    job: dict[str, Any], primary_text: str
) -> list[dict[str, Any]]:
    """Recover strict requirement-like matches omitted by a source field.

    Some records contain only a placeholder/location in ``requirements`` while
    the competition mention remains in ``full_jd``. Since any JD mention counts,
    matching units from the full JD are retained.
    """
    full_jd = clean_text(job.get("full_jd"))
    if not full_jd or normalized(full_jd) == normalized(primary_text):
        return []
    primary_units = {normalized(unit) for unit in line_units(primary_text)}
    supplements: list[dict[str, Any]] = []
    for match in extract_matches(full_jd):
        unit = match["matched_unit"]
        if normalized(unit) in primary_units:
            continue
        supplements.append(match)
    return supplements


def render_markdown(result: dict[str, Any]) -> str:
    jobs = result["jobs"]
    by_company: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for job in jobs:
        by_company[job["company_name"]].append(job)

    lines = [
        "# JD提及竞赛或获奖的岗位",
        "",
        f"- 生成时间：{result['generated_at']}",
        f"- 公司数：{result['company_count']}",
        f"- 岗位数：{result['job_count']}",
        f"- 去重模式：{'开启（默认）' if result['dedup_enabled'] else '关闭（保留全部匹配记录）'}",
        "- 规则：JD 任意部分出现竞赛/大赛/比赛/赛事/参赛/获奖等词即纳入，不要求同时出现“优先/加分”。",
        "- 分类层级：① 具名赛事；② 未写赛事名但可判断技术/学科领域；③ 只写“相关竞赛/高水平竞赛/获奖”，领域也不明确。",
        "- 奖项口径：只写“获奖/奖项”而未出现竞赛词的记录，单独标记为“可能非竞赛”并要求复核。",
        "- 注意：不会根据岗位名反推或虚构赛事名；只根据 JD 原文分类。",
        "- 计数说明：一个岗位可以同时命中多个具体类别，因此“竞赛类型”计数之和可能大于岗位数。",
        "",
        "## 分类层级统计",
        "",
        "| 分类层级 | 岗位数 |",
        "|---|---:|",
    ]
    for type_name, count in result["classification_type_counts"].items():
        lines.append(f"| {type_name} | {count} |")

    lines.extend([
        "",
        "## 粗筛证据强度",
        "",
        "| 证据强度 | 岗位数 |",
        "|---|---:|",
    ])
    for confidence, count in result["screening_confidence_counts"].items():
        lines.append(f"| {confidence} | {count} |")

    lines.extend([
        "",
        "## 竞赛类型统计",
        "",
        "| 分类层级 | 竞赛类型 | 粗筛岗位数 | JD直接提及 | 仅奖项/泛信号，需复核 |",
        "|---|---|---:|---:|---:|",
    ])
    for category, count in result["category_counts"].items():
        lines.append(
            f"| {classification_type([category])} | {category} | {count} | "
            f"{result['category_strong_evidence_counts'].get(category, 0)} | "
            f"{result['category_review_only_counts'].get(category, 0)} |"
        )

    lines.extend([
        "",
        "### 按公司去重的竞赛类型统计",
        "",
        "同一公司无论命中多少个岗位，同一竞赛类型只计 1 家公司；上表仍按岗位/JD 模板计数。",
        "",
        "| 分类层级 | 竞赛类型 | 公司数 |",
        "|---|---|---:|",
    ])
    for category, count in result["category_company_counts"].items():
        lines.append(
            f"| {classification_type([category])} | {category} | {count} |"
        )

    review_jobs = [
        job
        for job in jobs
        if job["screening_confidence"].startswith("需复核")
        or job["screening_confidence"].startswith("混合")
    ]
    lines.extend(
        [
            "",
            f"## 需复核岗位汇总（{len(review_jobs)}）",
            "",
            "这些岗位保留供复核，主要是仅写获奖但未明确来自竞赛，或竞赛类别本身较泛。",
            "",
            "| 公司 | 岗位 | 复核原因 | 类型 |",
            "|---|---|---|---|",
        ]
    )
    for job in review_jobs:
        lines.append(
            f"| {job['company_name']} | {job['title']} | "
            f"{job['screening_confidence']} | "
            f"{' / '.join(job['competition_categories'])} |"
        )

    lines.extend(["", "## 公司汇总", "", "| 公司 | 岗位数 |", "|---|---:|"])
    for company, company_jobs in sorted(
        by_company.items(), key=lambda item: (-len(item[1]), item[0])
    ):
        lines.append(f"| {company} | {len(company_jobs)} |")

    for company, company_jobs in sorted(by_company.items()):
        lines.extend(["", f"# {company}", ""])
        for index, job in enumerate(company_jobs, 1):
            lines.extend(
                [
                    f"## {index}. {job['title']}",
                    "",
                    f"- 地点：`{'、'.join(job['locations'])}`",
                    f"- 学历：`{job['education']}`",
                    f"- 经验：`{job['experience']}`",
                    f"- 来源：`{job['source_platform']}`",
                    f"- 分类层级：`{job['classification_type']}`",
                    f"- 粗筛证据：`{job['screening_confidence']}`",
                    f"- 竞赛类型：`{' | '.join(job['competition_categories'])}`",
                    f"- 原始链接：{job['source_url']}",
                    "",
                    "### 竞赛优先原文",
                    "",
                ]
            )
            for match in job["matches"]:
                lines.extend(["```text", match["context"], "```", ""])
            if job.get("duplicate_sources"):
                lines.extend(["### 同岗位的其他来源", ""])
                for source in job["duplicate_sources"]:
                    lines.append(
                        f"- `{source.get('platform', '')}`：{source.get('url', '')}"
                    )
                lines.append("")
            lines.extend(
                [
                    "### 完整任职要求",
                    "",
                    job["requirements_text"],
                    "",
                ]
            )
    return "\n".join(lines).rstrip() + "\n"


def render_summary_markdown(result: dict[str, Any]) -> str:
    lines = [
        "# JD 竞赛信号分类摘要",
        "",
        f"- 生成时间：{result['generated_at']}",
        f"- 数据集：`{result['dataset']}`",
        f"- 公司数：{result['company_count']}",
        f"- 竞赛相关岗位数：{result['job_count']}",
        f"- 去重模式：{'开启' if result['dedup_enabled'] else '关闭'}",
        "- 完整岗位正文仅保存在压缩主库中；本报告不再复制 JD。",
        "- 逐记录分类见 `data/main/competition_labels.jsonl.gz`，通过 `record_id` 与主库关联。",
        "",
        "## 分类层级",
        "",
        "| 分类层级 | 岗位数 |",
        "|---|---:|",
    ]
    for name, count in result["classification_type_counts"].items():
        lines.append(f"| {name} | {count} |")

    lines.extend(
        [
            "",
            "## 主要竞赛类型",
            "",
            "| 竞赛类型 | 岗位数 | 公司数 |",
            "|---|---:|---:|",
        ]
    )
    company_counts = result["category_company_counts"]
    for name, count in list(result["category_counts"].items())[:30]:
        lines.append(f"| {name} | {count} | {company_counts.get(name, 0)} |")

    lines.extend(
        [
            "",
            "## 竞赛相关岗位最多的公司",
            "",
            "| 公司 | 岗位数 |",
            "|---|---:|",
        ]
    )
    for name, count in list(result["company_counts"].items())[:30]:
        lines.append(f"| {name} | {count} |")

    lines.extend(
        [
            "",
            "## 口径与限制",
            "",
            "- JD 任意部分出现竞赛、大赛、比赛、赛事、参赛或获奖等信号即进入候选，不要求同时出现‘优先’或‘加分’。",
            "- 一个岗位可以命中多个竞赛类型，因此类型计数之和会大于岗位数。",
            "- 不根据岗位名或公司名反推赛事；未写具体名称的信号只归入领域类别或泛竞赛类别。",
            "- 招聘信息具有时效性，统计仅代表数据快照，不代表当前仍在招聘。",
        ]
    )
    return "\n".join(lines).rstrip() + "\n"


def iter_dataset_jobs(dataset_root: Path) -> Iterable[dict[str, Any]]:
    shards = sorted(dataset_root.glob("jobs-*.jsonl.gz"))
    if shards:
        for path in shards:
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                for line_number, line in enumerate(stream, start=1):
                    if not line.strip():
                        continue
                    job = json.loads(line)
                    if not isinstance(job, dict):
                        raise ValueError(f"Expected an object at {path}:{line_number}")
                    yield job
        return

    companies_root = dataset_root / "companies"
    search_root = (
        dataset_root
        if (dataset_root / "company_index.csv").exists()
        else (companies_root if companies_root.is_dir() else dataset_root)
    )
    for path in sorted(search_root.glob("*/jobs.json")):
        records = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(records, dict):
            records = records.get("jobs", [])
        yield from (job for job in records if isinstance(job, dict))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=DATASET_ROOT,
        help="Directory containing <company>/jobs.json files",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Directory for JSON and detailed Markdown work artifacts",
    )
    parser.add_argument(
        "--public-output",
        type=Path,
        default=PUBLIC_OUTPUT_MD,
        help="Summary report path; use '-' to skip writing it",
    )
    parser.add_argument(
        "--labels-output",
        type=Path,
        help="Optional gzip JSONL path for compact record_id-to-category labels",
    )
    parser.add_argument(
        "--no-dedup",
        action="store_true",
        help="关闭分类阶段的 JD 去重，保留所有匹配记录",
    )
    args = parser.parse_args()
    dataset_root = args.dataset_root.resolve()
    output_dir = args.output_dir.resolve()
    output_json = output_dir / OUTPUT_JSON.name
    output_md = output_dir / OUTPUT_MD.name
    jobs: list[dict[str, Any]] = []
    for job in iter_dataset_jobs(dataset_root):
        text, text_source = requirement_text(job)
        deduplication_text = text
        matches = extract_matches(text)
        supplements: list[dict[str, Any]] = []
        if text_source == "requirements":
            supplements = supplemental_full_jd_matches(job, text)
        if supplements:
            matches.extend(supplements)
            supplemental_units = list(
                dict.fromkeys(match["matched_unit"] for match in supplements)
            )
            text = (
                text
                + "\n\n[完整 JD 中补充识别的任职要求]\n"
                + "\n".join(supplemental_units)
            )
            text_source += "+full_jd_strict_supplement"
        if not matches:
            continue
        categories = list(
            dict.fromkeys(
                category
                for match in matches
                for category in match["categories"]
            )
        )
        categories = [
            category for category in categories
            if category not in NON_COMPETITION_CATEGORIES
        ]
        if not categories:
            continue
        categories = prefer_specific_categories(categories)
        jobs.append(
            {
                "record_id": job.get("record_id", ""),
                "company_name": job.get("company_name", ""),
                "title": job.get("title", ""),
                "locations": job.get("locations", []),
                "education": job.get("education", {}).get("display", ""),
                "experience": job.get("experience", ""),
                "source_platform": job.get("source", {}).get("platform", ""),
                "source_url": job.get("source", {}).get("url", ""),
                "source_job_id": job.get("source_job_id", ""),
                "requirements_source": text_source,
                "competition_categories": categories,
                "matches": matches,
                "requirements_text": text,
                "deduplication_text": deduplication_text,
            }
        )

    candidate_records = len(jobs)
    if args.no_dedup:
        for job in jobs:
            job["duplicate_sources"] = []
    else:
        dedupe_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for job in jobs:
            key_text = "|".join(
                [
                    normalized(job["company_name"]),
                    normalized(job["title"]),
                    normalized(job["deduplication_text"]),
                ]
            )
            key = hashlib.sha256(key_text.encode("utf-8")).hexdigest()
            existing = next(
                (
                    item
                    for item in dedupe_groups[key]
                    if locations_compatible(item["locations"], job["locations"])
                ),
                None,
            )
            if existing is None:
                job["duplicate_sources"] = []
                dedupe_groups[key].append(job)
                continue

            existing["duplicate_sources"].append(
                {
                    "platform": job["source_platform"],
                    "url": job["source_url"],
                    "source_job_id": job["source_job_id"],
                    "record_id": job["record_id"],
                }
            )
            existing["locations"] = merge_locations(existing["locations"], job["locations"])
            existing["competition_categories"] = prefer_specific_categories(
                list(dict.fromkeys(existing["competition_categories"] + job["competition_categories"]))
            )
            known_matches = {
                (normalized(match["matched_unit"]), tuple(match["categories"]))
                for match in existing["matches"]
            }
            for match in job["matches"]:
                match_key = (normalized(match["matched_unit"]), tuple(match["categories"]))
                if match_key not in known_matches:
                    existing["matches"].append(match)
                    known_matches.add(match_key)
            if len(job["requirements_text"]) > len(existing["requirements_text"]):
                existing["requirements_text"] = job["requirements_text"]
                existing["requirements_source"] = job["requirements_source"]
        jobs = [job for group in dedupe_groups.values() for job in group]
    for job in jobs:
        job.pop("deduplication_text", None)
    jobs.sort(key=lambda item: (item["company_name"], item["title"], item["record_id"]))
    for job in jobs:
        job["classification_type"] = classification_type(
            job["competition_categories"]
        )
        job["screening_confidence"] = screening_confidence(job["matches"])
    category_counts = Counter(
        category for job in jobs for category in job["competition_categories"]
    )
    category_strong_evidence_counts: Counter[str] = Counter()
    category_review_only_counts: Counter[str] = Counter()
    for job in jobs:
        for category in job["competition_categories"]:
            has_strong_evidence = any(
                category in match["categories"]
                and match.get("preference_evidence") != "global_only"
                for match in job["matches"]
            )
            if has_strong_evidence:
                category_strong_evidence_counts[category] += 1
            else:
                category_review_only_counts[category] += 1
    classification_type_counts = Counter(
        job["classification_type"] for job in jobs
    )
    screening_confidence_counts = Counter(
        job["screening_confidence"] for job in jobs
    )
    company_counts = Counter(job["company_name"] for job in jobs)
    company_categories: dict[str, set[str]] = defaultdict(set)
    for job in jobs:
        company_categories[job["company_name"].strip()].update(
            job["competition_categories"]
        )
    category_company_counts = Counter(
        category
        for categories in company_categories.values()
        for category in categories
    )
    dataset_display = os.path.relpath(dataset_root, WORKSPACE).replace("\\", "/")
    source_dataset_display = str(dataset_root)
    source_path = Path(source_dataset_display)
    if source_path.is_absolute():
        try:
            source_dataset_display = source_path.resolve().relative_to(WORKSPACE.resolve()).as_posix()
        except ValueError:
            source_dataset_display = source_path.as_posix()
    result = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "dataset": dataset_display,
        "source_dataset": source_dataset_display,
        "dedup_enabled": not args.no_dedup,
        "company_count": len(company_counts),
        "job_count": len(jobs),
        "candidate_records_before_report_deduplication": candidate_records,
        "duplicate_records_merged_in_report": candidate_records - len(jobs),
        "classification_type_counts": dict(classification_type_counts.most_common()),
        "screening_confidence_counts": dict(screening_confidence_counts.most_common()),
        "category_counts": dict(category_counts.most_common()),
        "category_strong_evidence_counts": dict(
            category_strong_evidence_counts.most_common()
        ),
        "category_review_only_counts": dict(
            category_review_only_counts.most_common()
        ),
        "category_company_counts": dict(
            category_company_counts.most_common()
        ),
        "company_counts": dict(company_counts.most_common()),
        "jobs": jobs,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    output_md.write_text(render_markdown(result), encoding="utf-8")
    if str(args.public_output) != "-":
        public_output = args.public_output.resolve()
        public_output.parent.mkdir(parents=True, exist_ok=True)
        public_output.write_text(render_summary_markdown(result), encoding="utf-8")
    if args.labels_output:
        labels_output = args.labels_output.resolve()
        labels_output.parent.mkdir(parents=True, exist_ok=True)
        with labels_output.open("wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
                with io.TextIOWrapper(compressed, encoding="utf-8", newline="\n") as stream:
                    for job in jobs:
                        label = {
                            "record_id": job["record_id"],
                            "classification_type": job["classification_type"],
                            "screening_confidence": job["screening_confidence"],
                            "competition_categories": job["competition_categories"],
                        }
                        stream.write(
                            json.dumps(label, ensure_ascii=False, separators=(",", ":"))
                            + "\n"
                        )
        label_digest = hashlib.sha256(labels_output.read_bytes()).hexdigest()
        label_manifest = {
            "schema_version": "1.0",
            "generated_at": result["generated_at"],
            "source_dataset": result["dataset"],
            "records": len(jobs),
            "companies": result["company_count"],
            "path": labels_output.name,
            "bytes": labels_output.stat().st_size,
            "sha256": label_digest,
        }
        labels_output.with_suffix("").with_suffix(".manifest.json").write_text(
            json.dumps(label_manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    summary = {
        "company_count": result["company_count"],
        "job_count": result["job_count"],
        "top_categories": dict(Counter(result["category_counts"]).most_common(10)),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
