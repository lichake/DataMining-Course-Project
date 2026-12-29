# -*- coding: utf-8 -*-
"""在《数据挖掘终期汇报.pptx》中插入阶段 6 的 4 页（时间切片 / 词级与趋势 / 技术栈路线 / 新词），
并同步更新全篇页码（xx / 15 → xx / 19）。全部编辑通过 editor_sdk（edsdk.py）完成。

用法：python build_ppt_pages.py <源pptx> <输出pptx>
"""
import json
import os
import subprocess
import sys
import shutil
from pathlib import Path
from PIL import ImageFont

EDS = r"D:/rj/workBuddy/resources/app.asar.unpacked/resources/plugins/workbuddy-builtin/skills/tencent-local-office-edit/edsdk.py"
PY = r"D:/JobRepro_20261216/env/Scripts/python.exe"
HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
FONT_R = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"

ENV = dict(os.environ, PYTHONIOENCODING="utf-8")


def call(tool, **kw):
    p = subprocess.run([PY, EDS, "call", tool, "--json", json.dumps(kw, ensure_ascii=False)],
                       capture_output=True, text=True, encoding="utf-8", env=ENV)
    out = (p.stdout or "").strip()
    if p.returncode != 0 or not out:
        raise RuntimeError(f"{tool} failed: rc={p.returncode}\nSTDOUT:{out}\nSTDERR:{p.stderr}")
    try:
        return json.loads(out)
    except Exception:
        return out


def tw(text, pt, bold=False):
    f = ImageFont.truetype(FONT_B if bold else FONT_R, int(round(pt)))
    return round(f.getlength(text) * pt / int(round(pt)), 1)


def page(fid, idx):
    return call("slide_get_page_info", file_id=fid, page_index=idx)["shapes"]


def set_text(fid, idx, sid, text):
    return call("slide_set_text", file_id=fid, page_index=idx, shape_id=sid, text=text)


def set_props(fid, idx, shapes):
    return call("slide_set_shape_properties", file_id=fid, page_index=idx, shapes=shapes)


# ===================================================================== 页面文案
P1_TITLE = "时间切片：大模型类 19.9%→52.7%，近六成是构成效应"
P1_KICK = "12 / 19　时间切片分析"
P1_LEAD = ("阶段 6 按发布时间把四类 JD 切成 2025 全年 801 条与 2026 年 1—8 月 2,486 条，词口径沿用 242 词 / 19 类。"
           "7 个类别通过 BH-FDR：大模型 +32.8pp、AI 框架 +9.4pp、系统基础 +6.3pp 上升，前端基础 −6.5pp、后端框架 −3.2pp 下降。")
P1_CAP1 = "图 13　19 个技术类别的 JD 覆盖率（2025 全年 vs 2026 年 1—8 月）；* 为 BH-FDR<0.05，n=801 / 2,486"
P1_CAP2 = "图 14　shift-share 分解：岗位构成变化（蓝）+ 同族内要求变化（红）= 总变化"
P1_BAR = ("拆掉构成效应后仍上升的是大模型（族内 +13.6pp）、系统基础（+4.9pp）、编程语言（+3.9pp）；"
          "测试 −2.5pp = 构成 −7.1 + 族内 +4.6，不能读成「测试要求下降」。")

P2_TITLE = "词级看：agent、评测、RAG 上升，html、css、设计模式下降"
P2_KICK = "13 / 19　词级变化"
P2_LEAD = ("43 / 242 个词通过 BH-FDR：agent 9.9→40.1%、大模型 15.0→42.1%、评测 2.9→15.0%、RAG 4.0→15.5%，"
           "推理、prompt、function calling 同步上升；下降端是 html −5.6pp、css −3.7pp、设计模式 −3.2pp、spring mvc −1.6pp。")
P2_CAP1 = "图 15　覆盖率上升/下降最大的技术词（FDR<0.05），数值为 2026 年 1—8 月 − 2025 全年（百分点）"
P2_CAP2 = "图 16　10 个代表类别的季度覆盖率（%）；2025 年单季 n=126–244，2026Q3 仅 8 月 1—18 日"
P2_BAR = ("大模型类每季度 +9.3pp（z=18.3），前端基础 −2.1pp；未去重、仅官网、仅牛客、剔除 2026-07 四种对照下"
          "大模型 +25.6～+36.9pp、前端基础均为负。季度只示方向，推断以年度对比为准。")

P3_TITLE = "四条路线：从基础写法与框架，转向工程化与大模型接入"
P3_KICK = "14 / 19　技术栈路线"
P3_LEAD = "在各自岗位族内按 2025 全年 → 2026 年 7—8 月的覆盖率变化，把代表词归纳为 3—4 个节点。"
P3_CAP1 = "图 17　四类岗位的技术栈变化路线（节点按 2025 全年 → 2026 年 7—8 月覆盖率变化归纳）"
P3_BAR = ("同一门课，不同入口：agent 在 Agent 岗已 81.0%→86.2%，后端 5.4%→23.0%、前端 4.1%→18.7%、测试 1.0%→12.6%"
          "（2025 全年 → 2026 年 1—8 月）。")

P4_TITLE = "新词只在 Agent 岗成规模：harness 10.3%、claude 11.1%"
P4_KICK = "15 / 19　新词与工具"
P4_CAP1 = "图 18　词典外新词的 2026 年出现率（token 精确匹配）"
P4_BAR = "新词只在 Agent 岗成规模（harness 10.3%、claude 11.1%）；token 口径为 jieba 分词，中文复合词会漏。"
P4_CARDS = [
    ("10.3%", "Agent 岗 harness 2026 年 JD 出现率", "2025 年为 0；前端 1.0% · 后端 0.8% · 测试 0"),
    ("11.1%", "Agent 岗 claude 2026 年 JD 出现率", "2025 年 3.2%；前端 7.1% · 后端 3.1% · 测试 0"),
    ("13.3%", "Agent 岗 memory 2026 年 JD 出现率", "2025 年 3.2%；coding 16.1% · cursor 6.1%"),
]


def validate():
    print("---- 文案宽度自检（单位 pt，整行）----")
    checks = [
        ("P1 title", tw(P1_TITLE, 27, True), 730, "1 行"),
        ("P2 title", tw(P2_TITLE, 27, True), 730, "1 行"),
        ("P3 title", tw(P3_TITLE, 27, True), 730, "1 行"),
        ("P4 title", tw(P4_TITLE, 27, True), 760, "1 行"),
        ("P1 lead", tw(P1_LEAD, 16), 1700, "≤2 行"),
        ("P2 lead", tw(P2_LEAD, 16), 1700, "≤2 行"),
        ("P3 lead", tw(P3_LEAD, 16), 850, "1 行"),
        ("P1 bar", tw(P1_BAR, 15), 1650, "≤2 行"),
        ("P2 bar", tw(P2_BAR, 15), 1650, "≤2 行"),
        ("P3 bar", tw(P3_BAR, 15), 1650, "≤2 行"),
        ("P4 bar", tw(P4_BAR, 16), 835, "1 行"),
    ]
    for name, w, lim, note in checks:
        print(f"  {name:9s} {w:7.1f} / {lim}  {'OK' if w <= lim else 'OVER'}  ({note})")
    for i, (_, lab, sub) in enumerate(P4_CARDS, 1):
        print(f"  card{i} label {tw(lab, 16):6.1f} / 341   sub {tw(sub, 13):6.1f} / 341")


def build(src, dst):
    src = Path(src).resolve()
    dst = Path(dst).resolve()
    if src != dst:
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o666)
    fid = str(dst)

    info = call("open_file", file_path=fid)
    print("open:", info if isinstance(info, str) else info.get("ok", info))

    # ---------- 1. 复制模板页，插入到 index 11..14
    call("slide_duplicate_slide", file_id=fid, page_indexes=[6], target_page_index=11)   # S1
    call("slide_duplicate_slide", file_id=fid, page_indexes=[6], target_page_index=12)   # S2
    call("slide_duplicate_slide", file_id=fid, page_indexes=[6], target_page_index=13)   # S3
    call("slide_duplicate_slide", file_id=fid, page_indexes=[5], target_page_index=14)   # S4
    n = call("slide_get_info", file_id=fid)["slide_count"]
    print("slides:", n)
    assert n == 19

    # ---------- 2. 两个图版式：S1 / S2 / S3
    def two_col(idx, title, kick, lead, figs, caps, bar, keep_lead=True, single_fig=False):
        sh = page(fid, idx)
        title_sh = [s for s in sh if s.get("font_size") == 27.0][0]
        kick_sh = [s for s in sh if s.get("font_size") == 10.5][0]
        caps_sh = sorted([s for s in sh if s.get("font_size") == 12.0 and s.get("font_color") == "5E6B7C"],
                         key=lambda s: s["x"])
        pics = sorted([s for s in sh if s["type"] == "picture"], key=lambda s: s["x"])
        lead_sh = [s for s in sh if s.get("font_size") == 15.75 and s["y"] < 120][0]
        bar_sh = [s for s in sh if s.get("font_color") == "0E3F8C" and s.get("font_size") in (15.0, 15.75) and s["y"] > 400][0]
        pn_sh = [s for s in sh if s.get("font_size") == 11.25][0]

        set_text(fid, idx, title_sh["id"], title)
        set_props(fid, idx, [{"shape_id": title_sh["id"], "w": round(tw(title, 27, True) + 6, 1)}])

        set_text(fid, idx, kick_sh["id"], kick)
        kw = tw(kick, 10.5)
        set_props(fid, idx, [{"shape_id": kick_sh["id"], "x": round(915 - kw - 2, 1), "w": round(kw + 4, 1)}])

        set_text(fid, idx, lead_sh["id"], lead)
        set_text(fid, idx, bar_sh["id"], bar)

        # 图片：删除旧图，加入新图
        call("slide_remove_shapes", file_id=fid, page_index=idx, shape_ids=[p["id"] for p in pics])
        if single_fig:
            path, x, y, w, h = figs[0]
            call("slide_add_image", file_id=fid, page_index=idx, x=x, y=y, w=w, h=h, image=str(path))
            # 图注：保留第 1 个，移到新位置；删掉第 2 个
            c = caps_sh[0]
            set_props(fid, idx, [{"shape_id": c["id"], "x": x, "y": y + h + 3, "w": w, "h": 15}])
            set_text(fid, idx, c["id"], caps[0])
            if len(caps_sh) > 1:
                call("slide_remove_shapes", file_id=fid, page_index=idx, shape_ids=[caps_sh[1]["id"]])
        else:
            for (path, x, y, w, h), c, ctext in zip(figs, caps_sh, caps):
                call("slide_add_image", file_id=fid, page_index=idx, x=x, y=y, w=w, h=h, image=str(path))
                set_text(fid, idx, c["id"], ctext)
                set_props(fid, idx, [{"shape_id": c["id"], "x": x}])

        set_text(fid, idx, pn_sh["id"], f"{idx + 1:02d}")

    two_col(11, P1_TITLE, P1_KICK, P1_LEAD,
            [(FIG / "fig13_类别覆盖率.png", 45, 159, 420, 236),
             (FIG / "fig14_shift_share.png", 495, 159, 420, 236)],
            [P1_CAP1, P1_CAP2], P1_BAR)

    two_col(12, P2_TITLE, P2_KICK, P2_LEAD,
            [(FIG / "fig15_词级变化.png", 45, 159, 420, 236),
             (FIG / "fig16_季度热力图.png", 495, 159, 420, 236)],
            [P2_CAP1, P2_CAP2], P2_BAR)

    two_col(13, P3_TITLE, P3_KICK, P3_LEAD,
            [(FIG / "fig17_技术栈路线.png", 92, 112, 775, 298)],
            [P3_CAP1], P3_BAR, single_fig=True)

    # ---------- 3. S4（模板 = 原第 6 页：左图 + 右 3 张 KPI 卡 + 深色结论条）
    idx = 14
    sh = page(fid, idx)
    title_sh = [s for s in sh if s.get("font_size") == 27.0][0]
    kick_sh = [s for s in sh if s.get("font_size") == 10.5][0]
    cap_sh = [s for s in sh if s.get("font_size") == 12.0 and s.get("font_color") == "5E6B7C"][0]
    pic_sh = [s for s in sh if s["type"] == "picture"][0]
    bar_sh = [s for s in sh if s.get("font_color") == "FFFFFF" and s.get("font_size") == 15.75][0]
    pn_sh = [s for s in sh if s.get("font_size") == 11.25][0]
    bigs = sorted([s for s in sh if s.get("font_size") == 33.0], key=lambda s: s["y"])
    labs = sorted([s for s in sh if s.get("font_color") == "1A2230" and s.get("font_size") in (15.0, 15.75) and s["y"] < 420],
                  key=lambda s: s["y"])
    subs = sorted([s for s in sh if s.get("font_size") == 12.75], key=lambda s: s["y"])
    assert len(bigs) == 3 and len(labs) == 3 and len(subs) == 2, (len(bigs), len(labs), len(subs))

    set_text(fid, idx, title_sh["id"], P4_TITLE)
    set_props(fid, idx, [{"shape_id": title_sh["id"], "w": round(tw(P4_TITLE, 27, True) + 6, 1)}])
    set_text(fid, idx, kick_sh["id"], P4_KICK)
    kw = tw(P4_KICK, 10.5)
    set_props(fid, idx, [{"shape_id": kick_sh["id"], "x": round(915 - kw - 2, 1), "w": round(kw + 4, 1)}])

    call("slide_remove_shapes", file_id=fid, page_index=idx, shape_ids=[pic_sh["id"]])
    call("slide_add_image", file_id=fid, page_index=idx, x=45, y=91, w=450, h=253,
         image=str(FIG / "fig18_新词_token.png"))
    set_text(fid, idx, cap_sh["id"], P4_CAP1)
    set_props(fid, idx, [{"shape_id": cap_sh["id"], "x": 45, "y": 350, "w": 450, "h": 15}])

    for k in range(3):
        set_text(fid, idx, bigs[k]["id"], P4_CARDS[k][0])
        set_text(fid, idx, labs[k]["id"], P4_CARDS[k][1])
    # 模板只有卡 2、卡 3 带副说明；卡 1 新建一条，放在数字与标签下方
    set_text(fid, idx, subs[0]["id"], P4_CARDS[1][2])
    set_text(fid, idx, subs[1]["id"], P4_CARDS[2][2])
    call("slide_add_text", file_id=fid, page_index=idx, x=558, y=171, w=341, h=15,
         text=P4_CARDS[0][2], font_name="Microsoft YaHei", font_size=12.75, font_color="5E6B7C")

    set_text(fid, idx, bar_sh["id"], P4_BAR)
    set_props(fid, idx, [{"shape_id": bar_sh["id"], "w": 837}])
    set_text(fid, idx, pn_sh["id"], f"{idx + 1:02d}")

    # ---------- 4. 原页面重编号（kicker 的期号与总数 → / 19；原 12–15 页 → 16–19）
    def re_kicker(old, new_no):
        rest = old.split("\u3000", 1)[1] if "\u3000" in old else ""
        return f"{new_no:02d} / 19" + (("\u3000" + rest) if rest else "")

    for i in list(range(0, 11)) + list(range(15, 19)):
        shs = page(fid, i)
        ks = sorted([s for s in shs if s.get("font_size") == 10.5 and s.get("font_color") == "5E6B7C"],
                    key=lambda s: s["y"])
        if not ks:
            continue
        k = ks[0]
        old = (k.get("text") or "").strip()
        if "/ 15" in old or "/ 19" in old:
            new = re_kicker(old, i + 1)
            if new != old:
                set_text(fid, i, k["id"], new)
                kw = tw(new, 10.5)
                set_props(fid, i, [{"shape_id": k["id"], "x": round(915 - kw - 2, 1), "w": round(kw + 4, 1)}])
        if i >= 15:
            pn = [s for s in shs if s.get("font_size") == 11.25]
            if pn:
                set_text(fid, i, pn[0]["id"], f"{i + 1:02d}")

    # ---------- 5. 致谢页：阶段数由五改六；李蕊分工补第 ⑤ 项
    shs = page(fid, 18)
    for s in shs:
        t = (s.get("text") or "")
        if "五个阶段的脚本" in t:
            set_text(fid, 18, s["id"], t.strip().replace("五个阶段", "六个阶段"))
        elif t.startswith("① 补充招聘数据采集"):
            new_t = (t.strip() + "\n⑤ 时间切片分析与四类岗位技术栈路线（阶段 6）")
            set_text(fid, 18, s["id"], new_t)
            set_props(fid, 18, [{"shape_id": s["id"], "h": 150}])

    call("save_file", file_id=fid)
    try:
        call("close_file", file_id=fid)
    except Exception:
        pass
    import time
    time.sleep(1)
    patch_negative_ext(dst)
    print("saved:", dst)


def patch_negative_ext(path):
    """editor_sdk 复制的页面会在 grpSpPr 写入 <a:ext cx="-2147483648" cy="-2147483648"/>，
    OOXML 的 ST_PositiveCoordinate 不接受负值，PowerPoint 会直接拒绝打开。改为 0 后即正常。"""
    import re, zipfile, os
    path = Path(path)
    tmp = path.with_suffix(".tmp.docx")
    fixed = 0
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", item.filename) and b"-2147483648" in data:
                fixed += data.count(b"-2147483648")
                data = data.replace(b"-2147483648", b"0")
            zout.writestr(item, data)
    os.replace(tmp, path)
    print("patch negative ext:", fixed)


if __name__ == "__main__":
    validate()
    src = sys.argv[1] if len(sys.argv) > 1 else r"C:/Users/Lenovo/xwechat_files/wxid_utrhxqoptgzd22_eceb/msg/file/2026-12/数据挖掘终期汇报.pptx"
    dst = sys.argv[2] if len(sys.argv) > 2 else str(HERE / "阶段6_页面版.pptx")
    build(src, dst)
