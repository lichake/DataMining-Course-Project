# -*- coding: utf-8 -*-
"""阶段 4 · JD 文本预处理与中文分词（可 import 的模块）

流程：
  1) 去 HTML 标签 / 实体 / 链接 / 邮箱 / 电话 / 乱符号，全角转半角，压缩空格，英文小写
  2) 先把技术词（Spring Boot / C++ / Node.js / PyTorch …）整词抽出，避免被切成碎片
  3) 剩余文本用 jieba 分词（加载中文技术词 userdict，HMM 关闭，减少生造词）
  4) 去停用词、去单字、去纯数字、去纯符号
  5) 输出 token 列表（bag of words）

入口函数：
    tok = JdTokenizer()
    tokens = tok.tokenize(text)
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Iterable

import jieba

BASE = Path(__file__).resolve().parent
LEXICON = BASE / "lexicon" / "tech_terms.json"
STOPWORDS = BASE / "lexicon" / "stopwords.txt"
USERDICT = BASE / "lexicon" / "userdict.txt"

# ---------------------------------------------------------------- 清洗用正则

RE_SCRIPT_STYLE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)
RE_TAG = re.compile(r"<[^>]{0,200}>")
RE_URL = re.compile(r"(https?://\S+|www\.\S+|\b\w+\.(?:com|cn|net|org|io)/\S*)", re.I)
RE_EMAIL = re.compile(r"\S+@\S+\.\w+")
RE_PHONE = re.compile(r"(?<!\d)(?:1[3-9]\d{9}|0\d{2,3}-?\d{7,8}|400-?\d{3}-?\d{4})(?!\d)")
RE_SPACE = re.compile(r"[\s\u3000\xa0]+")
RE_KEEP_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff+#./\-\u0001]")
RE_PURE_SYMBOL = re.compile(r"^[\W_]+$", re.UNICODE)
RE_DIGITS = re.compile(r"^\d+(\.\d+)?$")
RE_CJK = re.compile(r"[\u4e00-\u9fff]")

# 全角 -> 半角
_FW = {i: i - 0xFEE0 for i in range(0xFF01, 0xFF5F)}
_FW[0x3000] = 0x20


def clean_text(text: str) -> str:
    """第 1 步：去噪。返回清洗后的字符串（英文已小写，保留 + # . / - 等技术符号）。"""
    if not text:
        return ""
    s = str(text)
    s = RE_SCRIPT_STYLE.sub(" ", s)
    s = RE_TAG.sub(" ", s)
    s = html.unescape(s)
    s = s.translate(_FW)
    s = RE_URL.sub(" ", s)
    s = RE_EMAIL.sub(" ", s)
    s = RE_PHONE.sub(" ", s)
    s = s.replace("\u200b", " ").replace("\ufeff", " ")
    s = RE_SPACE.sub(" ", s)
    s = s.lower()                      # 统一小写（技术词别名表也是小写）
    s = RE_KEEP_CHARS.sub(" ", s)      # 去掉无意义符号，保留 + # . / -
    return RE_SPACE.sub(" ", s).strip()


def _boundary_pattern(alias: str) -> str:
    """给别名加边界：字母数字开头/结尾时加 look-around，避免 c 命中 css、go 命中 google。"""
    p = re.escape(alias)
    if alias[0].isalnum():
        p = r"(?<![a-z0-9])" + p
    if alias[-1].isalnum():
        p = p + r"(?![a-z0-9])"
    return p


def _default_freq(word: str) -> int:
    """没写词频时，算一个「保证整词能被切出来」的词频。

    这里**必须**给明确的整数：有些 jieba 版本（本机 0.42.1 之外的实现）的
    add_word 不认 freq=None，内部直接 float(freq) 就抛
    `TypeError: float() argument must be ... not 'NoneType'`。
    """
    try:
        f = int(jieba.suggest_freq(word, False))
        if f > 0:
            return f
    except Exception:
        pass
    try:
        f = int(jieba.dt.suggest_freq(word, False))
        if f > 0:
            return f
    except Exception:
        pass
    return 2000        # 兜底：词频给足，保证整词切出


def _load_userdict(path: Path) -> int:
    """自己读用户词典并逐词 add_word，不走 jieba.load_userdict。

    原因：各版本 jieba 的 load_userdict 对「列数」的宽容度不一样，有的版本要求每行
    必须有「词 词频 [词性]」两列以上，遇到只写了一个词的行会直接 IndexError
    （word, freq = tup[0], tup[1]）。这里自己解析，兼容三种写法：
        词
        词 词频
        词 词频 词性
    并跳过空行与 # 注释行；词频一律显式传整数，不依赖 add_word 对 None 的处理。
    """
    n = 0
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()          # 任意空白（空格 / Tab）都认
        word = parts[0]
        freq = None
        tag = None
        if len(parts) > 1:
            if parts[1].isdigit():    # 第二列是数字 → 词频；否则当词性
                freq = int(parts[1])
                tag = parts[2] if len(parts) > 2 else None
            else:
                tag = parts[1]
        if not freq:                  # 未写词频 → 用 suggest_freq 估算，绝不留 None
            freq = _default_freq(word)
        jieba.add_word(word, freq, tag)
        n += 1
    return n


class JdTokenizer:
    """技术词典 + 停用词 + jieba。一次构造，反复调用。"""

    def __init__(self, use_hmm: bool = False):
        self.use_hmm = use_hmm
        data = json.loads(LEXICON.read_text(encoding="utf-8"))
        self.terms = data["terms"]
        self.canon: dict[str, str] = {}
        self.category: dict[str, str] = {}
        alias_map: dict[str, str] = {}
        for t in self.terms:
            self.canon[t["canonical"].lower()] = t["canonical"]
            self.category[t["canonical"]] = t["category"]
            for a in t["aliases"]:
                alias_map[a.lower()] = t["canonical"]

        # 最长别名优先，保证 "react native" 先于 "react" 命中
        aliases = sorted(alias_map, key=len, reverse=True)
        self._alias_map = alias_map
        self._re_term = re.compile("|".join(_boundary_pattern(a) for a in aliases))

        # 停用词
        self.stop: set[str] = set()
        if STOPWORDS.exists():
            for line in STOPWORDS.read_text(encoding="utf-8").splitlines():
                line = line.split("#")[0]
                for w in line.split():          # 一行可放多个词，用空格分隔
                    self.stop.add(w.lower())
        # 停用词里的技术词不算停用（防止误加）
        self.stop -= {k.lower() for k in self.canon}

        # jieba 用户词典：中文技术词，避免「向量数据库」被切成「向量/数据库」
        if USERDICT.exists():
            _load_userdict(USERDICT)
        for t in self.terms:
            for w in t["aliases"] + [t["canonical"]]:
                if RE_CJK.search(w) and len(w) >= 2:
                    jieba.add_word(w, 20000)   # 位置参数：老版本对关键字参数也不一定兼容

    # ------------------------------------------------------------ 分词主函数
    def tokenize(self, text: str) -> list[str]:
        s = clean_text(text)
        if not s:
            return []

        # 抽出技术词，原始位置用 \u0001 占位，避免左右文字粘连
        hits: list[str] = []

        def _take(m: re.Match) -> str:
            hits.append(self._alias_map[m.group(0).lower()])
            return "\u0001"

        residual = self._re_term.sub(_take, s)

        tokens: list[str] = list(hits)
        for w in jieba.cut(residual, HMM=self.use_hmm):
            w = w.strip()
            if not w or w == "\u0001":
                continue
            if RE_PURE_SYMBOL.match(w) or RE_DIGITS.match(w):
                continue
            if w in self.stop:
                continue
            is_cjk = bool(RE_CJK.search(w))
            if is_cjk:
                # 中文词要求 ≥2 字；中英混排（如 "3d"）保留
                if len(w) < 2:
                    continue
            else:
                # 纯英文/数字：≥3 位，且不是停用词（go / c++ / js 等由技术词表兜住）
                if len(w) < 3:
                    continue
            tokens.append(w)
        return tokens

    def tokenize_many(self, texts: Iterable[str]) -> list[list[str]]:
        return [self.tokenize(t) for t in texts]


# ---------------------------------------------------------------- 快速自测
if __name__ == "__main__":
    tok = JdTokenizer()
    demo = ("岗位职责：负责 Spring Boot 后端服务开发，熟悉 MySQL、Redis，了解 Kubernetes 与 Docker；"
            "参与大模型 Agent 与 RAG 检索增强项目，熟悉 prompt 提示词工程，"
            "有 PyTorch / C++ 经验者优先。<br/>要求：本科及以上，3年以上经验。")
    out = tok.tokenize(demo)
    print("清洗后：", clean_text(demo)[:120], "...")
    print("分词结果：", out)
