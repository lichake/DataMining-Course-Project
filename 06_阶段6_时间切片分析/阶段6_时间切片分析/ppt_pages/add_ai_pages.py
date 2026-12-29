# -*- coding: utf-8 -*-
"""在「数据挖掘终期汇报_含阶段6.pptx」基础上，于第16页后新增2页 AI 与真实数据逐类核对。
纯 XML 层操作，避免 editor_sdk 卡死与负 ext 问题。
输出：数据挖掘终期汇报_含AI逐类核对.pptx（21页）
"""
import html
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # 工作区根目录
SRC = ROOT / "数据挖掘终期汇报_含阶段6.pptx"
DST = ROOT / "数据挖掘终期汇报_含AI逐类核对.pptx"
FIG = Path(__file__).resolve().parent / "figures"

SP = re.compile(r"<p:sp>.*?</p:sp>", re.S)


def escape(s):
    return html.escape(s, quote=False)


def set_shape_text(xml, cid, text):
    """把 shape cid 的正文合并为单 run（保留首个 run 的 rPr 与 endParaRPr）。"""
    def repl(m):
        s = m.group(0)
        cm = re.search(r'<p:cNvPr id="(\d+)"', s)
        if not cm or int(cm.group(1)) != cid:
            return s
        # 取第一个 run 的 rPr
        rpr = re.search(r"<a:r>(<a:rPr[^>]*>.*?</a:rPr>)", s, re.S)
        rpr = rpr.group(1) if rpr else '<a:rPr lang="zh-CN" sz="1350"/>'
        end = re.search(r"<a:endParaRPr[^>]*>.*?</a:endParaRPr>|<a:endParaRPr[^>]*/>", s, re.S)
        end = end.group(0) if end else ""
        # 保留 bodyPr 与 pPr
        bodypr = re.search(r"<a:bodyPr[^>]*>.*?</a:bodyPr>|<a:bodyPr[^>]*/>", s, re.S).group(0)
        ppr = re.search(r"<a:pPr>.*?</a:pPr>", s, re.S)
        ppr = ppr.group(0) if ppr else ""
        new_tx = (f"<p:txBody>{bodypr}<a:p>{ppr}"
                  f"<a:r>{rpr}<a:t>{escape(text)}</a:t></a:r>{end}</a:p></p:txBody>")
        return re.sub(r"<p:txBody>.*?</p:txBody>", lambda _: new_tx, s, count=1, flags=re.S)
    out, n = SP.subn(repl, xml)
    return out


def build_page(tpl, edits):
    x = tpl
    for cid, text in edits.items():
        x = set_shape_text(x, cid, text)
    return x


# 两页内容（沿用 slide16 的 shape_id 布局）
P17 = {
    121: "逐类核对：Agent 说满工具、前端漏了移动端",
    122: "17 / 21　AI 逐类核对（一）",
    125: "图 19　Agent 与前端：AI 提及词在本数据集的真实覆盖率；蓝＝说对、红＝说满、灰＝AI 漏掉的真实高频",
    126: "① Agent 骨架说对",
    127: "agent 86.5%、大模型 86.3%、rag 39.4%、prompt 31.8%。",
    128: "② 一串工具说得太满",
    129: "llamaindex 7.3%、dify 4.3%、faiss 1.0% 都不到 8%。",
    130: "③ 漏掉硬工程要求",
    131: "python 64.3%、推理 32.7%、上下文 24.9% 未提；前端漏移动端 android 27.0%、算法 33.4%。",
    133: "命中率：前端 76.9% > Agent 55.0%；真实「前端」含移动端与计算机基础，比 AI 描述更宽。",
    135: "17",
}
P18 = {
    121: "逐类核对：后端只讲框架、测试工具全不到 5%",
    122: "18 / 21　AI 逐类核对（二）",
    125: "图 20　后端与测试：AI 提及词与真实覆盖率；测试类 AI 给的 10 个工具全部 <5%",
    126: "① 后端框架全中",
    127: "spring 15.4%、spring boot 12.0%、kafka 10.1%。",
    128: "② 后端漏基础门槛",
    129: "算法 50.4%、c++ 48.5%、数据结构 38.8%、linux 27.0% 一个没提。",
    130: "③ 测试工具全夸大",
    131: "AI 给的 10 个工具（selenium 3.0%、pytest 4.3% 等）在本数据集全 <5%，却漏了 python 47.8%。",
    133: "命中率：后端 86.4% > 测试 26.3%；测试的 10 个工具名来自 AI，括注百分比是本数据集核验结果，全部 <5%。",
    135: "18",
}


def main():
    zin = zipfile.ZipFile(SRC)
    files = {n: zin.read(n) for n in zin.namelist()}
    tpl16 = files["ppt/slides/slide16.xml"].decode("utf-8")
    rels16 = files["ppt/slides/_rels/slide16.xml.rels"].decode("utf-8")

    # 1) 新增两张图
    files["ppt/media/image17.png"] = (FIG / "fig19_AI逐类_Agent前端.png").read_bytes()
    files["ppt/media/image18.png"] = (FIG / "fig20_AI逐类_后端测试.png").read_bytes()

    # 2) 新增两页 XML（slide20 / slide21，文件名避开顺序，顺序由 sldIdLst 决定）
    files["ppt/slides/slide20.xml"] = build_page(tpl16, P17).encode("utf-8")
    files["ppt/slides/slide21.xml"] = build_page(tpl16, P18).encode("utf-8")
    files["ppt/slides/_rels/slide20.xml.rels"] = rels16.replace("image16.png", "image17.png").encode("utf-8")
    files["ppt/slides/_rels/slide21.xml.rels"] = rels16.replace("image16.png", "image18.png").encode("utf-8")

    # 3) Content_Types 增加两个 Override
    ct = files["[Content_Types].xml"].decode("utf-8")
    add = "".join(
        f'<Override PartName="/ppt/slides/slide{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for n in (20, 21)
    )
    ct = ct.replace("</Types>", add + "</Types>")
    files["[Content_Types].xml"] = ct.encode("utf-8")

    # 4) presentation.xml.rels 增加 rId26、rId27
    prels = files["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    add = ('<Relationship Id="rId26" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide20.xml"/>'
           '<Relationship Id="rId27" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide21.xml"/>')
    prels = prels.replace("</Relationships>", add + "</Relationships>")
    files["ppt/_rels/presentation.xml.rels"] = prels.encode("utf-8")

    # 5) presentation.xml sldIdLst：在 rId18（第16页）之后插入 rId26、rId27
    pres = files["ppt/presentation.xml"].decode("utf-8")
    pres = pres.replace('<p:sldId id="274" r:id="rId21"/>',
                        '<p:sldId id="275" r:id="rId26"/><p:sldId id="276" r:id="rId27"/><p:sldId id="274" r:id="rId21"/>',
                        1)
    # 注意：这样 rId26/rId27 会排在 rId19..rId21 之前，正确顺序应是 rId18(第16页) 之后
    # 重新按 display 顺序精确构造 sldIdLst
    order = ([(256 + i, f"rId{3 + i}") for i in range(16)]   # 第1..16页 = rId3..rId18
             + [(275, "rId26"), (276, "rId27")]               # 新第17、18页
             + [(272, "rId19"), (273, "rId20"), (274, "rId21")])  # 原17..19页 → 19..21
    lst = "<p:sldIdLst>" + "".join(f'<p:sldId id="{i}" r:id="{r}"/>' for i, r in order) + "</p:sldIdLst>"
    pres = re.sub(r"<p:sldIdLst>.*?</p:sldIdLst>", lambda _: lst, pres, count=1, flags=re.S)
    files["ppt/presentation.xml"] = pres.encode("utf-8")

    # 6) 全篇 kicker /19 → /21；顺延页（原17/18/19 → 19/20/21）的期号与页脚
    # display 序：slide 文件号 → 新页码
    disp = {}
    for pos, (_, rid) in enumerate(order, 1):
        # rid → slideN.xml
        m = re.search(rf'Id="{rid}"[^>]*Target="slides/slide(\d+)\.xml"', prels)
        if m:
            disp[int(m.group(1))] = pos
    for n, pos in disp.items():
        p = f"ppt/slides/slide{n}.xml"
        if p not in files:
            continue
        x = files[p].decode("utf-8")
        # kicker：把 "NN / 19" 改为 "pos / 21"
        def kx(m):
            return f"{pos:02d} / 21"
        x = re.sub(r"\d{2} / 19", kx, x)
        # 页脚两位数字（sz=1125 的纯数字 shape）
        if n not in (20, 21):  # 新页已设好
            def fx(sm):
                s = sm.group(0)
                t = "".join(re.findall(r"<a:t>(.*?)</a:t>", s, re.S))
                if re.fullmatch(r"\d{2}", t.strip()) and 'sz="1125"' in s:
                    return re.sub(r"<a:t>\d{2}</a:t>", f"<a:t>{pos:02d}</a:t>", s, count=1)
                return s
            x = SP.sub(fx, x)
        files[p] = x.encode("utf-8")

    # 7) app.xml 页数 19 → 21
    app = files["docProps/app.xml"].decode("utf-8")
    app = app.replace("<Slides>19</Slides>", "<Slides>21</Slides>")
    app = app.replace("<vt:lpstr>幻灯片标题</vt:lpstr></vt:variant><vt:variant><vt:i4>19</vt:i4>",
                      "<vt:lpstr>幻灯片标题</vt:lpstr></vt:variant><vt:variant><vt:i4>21</vt:i4>")
    files["docProps/app.xml"] = app.encode("utf-8")

    # 8) 写回，保持原条目顺序并追加新条目
    with zipfile.ZipFile(DST, "w", zipfile.ZIP_DEFLATED) as zo:
        for name in zin.namelist():
            zo.writestr(name, files[name])
        for name in ["ppt/media/image17.png", "ppt/media/image18.png",
                     "ppt/slides/slide20.xml", "ppt/slides/slide21.xml",
                     "ppt/slides/_rels/slide20.xml.rels", "ppt/slides/_rels/slide21.xml.rels"]:
            zo.writestr(name, files[name])
    zin.close()
    print("written:", DST)

    # sanity
    import xml.dom.minidom as md
    z = zipfile.ZipFile(DST)
    assert z.testzip() is None
    for n in range(1, 22):
        md.parseString(z.read(f"ppt/slides/slide{n}.xml"))
    bad = any(b"-2147483648" in z.read(f"ppt/slides/slide{n}.xml") for n in range(1, 22))
    print("slides:", len([x for x in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", x)]), "neg:", bad)


if __name__ == "__main__":
    main()
