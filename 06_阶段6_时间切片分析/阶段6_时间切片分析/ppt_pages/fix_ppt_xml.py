# -*- coding: utf-8 -*-
"""在 out2.pptx（editor_sdk 已生成 19 页）基础上做三处收尾修补：
1) 新增页图注压成单行并统一放到图片下方（原图注换行后被结论条遮住）
2) 新增第 15 页：第 3 张 KPI 卡仍残留模板文字；第 1 张卡补的副说明位置压住了第 2 张卡
3) 原 12–15 页顺延为 16–19 页后，kicker 的期号仍是 12–15
"""
import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape
from PIL import ImageFont

FR = r"C:\Windows\Fonts\msyh.ttc"


def tw(text, pt):
    f = ImageFont.truetype(FR, int(round(pt * 4)))
    return round(f.getlength(text) / 4, 1)


def pt2emu(v):
    return int(round(v * 12700))


SP = re.compile(r"<p:sp>.*?</p:sp>", re.S)
XFRM = re.compile(r'<a:off x="(-?\d+)" y="(-?\d+)"/><a:ext cx="(-?\d+)" cy="(-?\d+)"/>')
RUN = re.compile(r"<a:r>.*?</a:r>", re.S)


def replace_text(s, text):
    """把形状内所有 run 合并成一个（保留首个 run 的 rPr，避免残留旧文本片段）。"""
    runs = list(RUN.finditer(s))
    if not runs:
        raise RuntimeError("shape has no run")
    first = runs[0]
    body = re.sub(r"<a:t>.*?</a:t>", "<a:t>" + escape(text) + "</a:t>",
                  first.group(0), count=1, flags=re.S)
    parts = [s[:first.start()], body]
    pos = first.end()
    for r in runs[1:]:
        parts.append(s[pos:r.start()])
        pos = r.end()
    parts.append(s[pos:])
    return "".join(parts)


def patch_slide(xml, edits):
    def repl(m):
        s = m.group(0)
        cid = int(re.search(r'<p:cNvPr id="(\d+)"', s).group(1))
        e = edits.get(cid)
        if not e:
            return s
        xf = XFRM.search(s)
        if xf:
            x, y, w, h = (int(v) for v in xf.groups())
            nx, ny = e.get("x", x), e.get("y", y)
            nw, nh = e.get("w", w), e.get("h", h)
            s = s[:xf.start()] + f'<a:off x="{nx}" y="{ny}"/><a:ext cx="{nw}" cy="{nh}"/>' + s[xf.end():]
        if "text" in e:
            s = replace_text(s, e["text"])
        return s

    return SP.sub(repl, xml)


def main(src, dst):
    zin = zipfile.ZipFile(src)
    slides = {n: zin.read(f"ppt/slides/slide{n}.xml").decode("utf-8") for n in range(1, 20)}

    # ---------------- 1) 图注压缩为单行，放到图片下方
    cap_y = pt2emu(401)
    intro = {
        12: {
            58: ("图 13　19 个类别的 JD 覆盖率；* 为 FDR<0.05（n=801 / 2,486）",
                 {"w": pt2emu(420), "h": pt2emu(16), "y": cap_y, "x": pt2emu(45)}),
            59: ("图 14　shift-share：构成效应（蓝）+ 族内效应（红）",
                 {"w": pt2emu(420), "h": pt2emu(16), "y": cap_y, "x": pt2emu(495)}),
        },
        13: {
            73: ("图 15　覆盖率变化最大的词（FDR<0.05，升 14 / 降 5）",
                 {"w": pt2emu(420), "h": pt2emu(16), "y": cap_y, "x": pt2emu(45)}),
            74: ("图 16　10 个代表类别的季度覆盖率（%），Q3 仅 8 月 1—18 日",
                 {"w": pt2emu(420), "h": pt2emu(16), "y": cap_y, "x": pt2emu(495)}),
        },
    }
    for n in (12, 13):
        slides[n] = patch_slide(slides[n], {cid: dict(geo, text=txt) for cid, (txt, geo) in intro[n].items()})

    # ---------------- 2) slide15：KPI 卡
    s15 = slides[15]
    # 形状 109=卡3 大数字, 110=卡3 标签, 100=图注, 117=卡1 新增副说明
    s15 = patch_slide(s15, {
        109: {"text": "13.3%"},
        110: {"text": "Agent 岗 memory 2026 年 JD 出现率"},
        100: {"text": "图 18　词典外新词的 2026 年出现率（token 精确匹配）"},
        117: {"y": pt2emu(171), "h": pt2emu(15)},
    })
    slides[15] = s15

    # ---------------- 3) 原 12–15 页（现 16–19 页）kicker 期号
    for n in (16, 17, 18, 19):
        x = slides[n]
        for m in SP.finditer(x):
            s = m.group(0)
            txt = "".join(re.findall(r"<a:t>(.*?)</a:t>", s, re.S))
            if "/ 19" in txt and "\u3000" in txt:
                rest = txt.split("\u3000", 1)[1]
                new = f"{n:02d} / 19\u3000{rest}"
                w = tw(new, 10.5)
                nx = pt2emu(917 - w - 0.5)
                nw = pt2emu(w + 4)
                cid = int(re.search(r'<p:cNvPr id="(\d+)"', s).group(1))
                slides[n] = patch_slide(x, {cid: {"text": new, "x": nx, "w": nw}})
                print(f"slide{n} kicker -> {new!r} w={w}")
                break

    # ---------------- 写回；顺带修掉 editor_sdk 的负 ext，并把重绘后的 fig14 换进媒体
    FIG14 = Path(__file__).resolve().parent / "figures" / "fig14_shift_share.png"
    tmp = Path(dst).with_suffix(".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            m = re.fullmatch(r"ppt/slides/slide(\d+)\.xml", item.filename)
            if m:
                data = slides[int(m.group(1))].encode("utf-8")
            if data and b"-2147483648" in data:
                data = data.replace(b"-2147483648", b"0")
            if item.filename == "ppt/slides/media/image4.png" and FIG14.exists():
                data = FIG14.read_bytes()
                print("media image4.png <- fig14_shift_share.png")
            zout.writestr(item, data)
    Path(dst).write_bytes(tmp.read_bytes())
    import os
    os.replace(tmp, dst)
    print("written:", dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
