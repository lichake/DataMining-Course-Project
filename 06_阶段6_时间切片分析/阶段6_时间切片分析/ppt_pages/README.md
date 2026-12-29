# 阶段 6 → 汇报 PPT 新增页（ppt_pages）

把阶段 6（时间切片 + 四类岗位技术栈路线）的 4 页插进原《数据挖掘终期汇报.pptx》，
风格沿用原 PPT：第 7 页（双图 + 结论条）与第 6 页（左图 + 3 张 KPI 卡 + 深色结论条）作模板复制。

## 产出

- 最终交付：`../../数据挖掘终期汇报_含阶段6.pptx`（19 页）
- 新增 4 页：12 时间切片 / 13 词级变化 / 14 技术栈路线 / 15 新词与工具
- 原 12–15 页顺延为 16–19；全篇 kicker 与页脚改为 `xx / 19`
- 预览：`preview/p12.png`–`p15.png`（PowerPoint 渲染）
- 插图：`figures/fig13_类别覆盖率.png` … `fig18_新词_token.png`

## 三步流程

```bash
# 1) 重绘 PPT 尺寸的 6 张图（4090×1160 级，按 420×236pt 版面）
python make_ppt_figures.py

# 2) editor_sdk：复制模板页、换文案、换图，生成 19 页底稿
python build_ppt_pages.py <原pptx> .tmp_ppt/out2.pptx

# 3) 收尾修补：图注单行、KPI 卡第 3 张、原页期号、负 ext、替换 fig14
python fix_ppt_xml.py .tmp_ppt/out2.pptx ../../数据挖掘终期汇报_含阶段6.pptx
```

## 两个踩过的坑

1. **editor_sdk 复制页写入非法负值**：`slide_duplicate_slide` 出来的页在 `grpSpPr` 里带
   `<a:ext cx="-2147483648" cy="-2147483648"/>`，OOXML 的 `ST_PositiveCoordinate` 不接受负值，
   PowerPoint 直接报 "PowerPoint could not open the file"。`fix_ppt_xml.py` 在 zip 层改成 `0` 即正常。
2. **多 run 文本只替第一个 run**：KPI 卡数字「1.8 倍」、标签「后端与前端数量之比（2,674 : 1,476）」
   都是多 run 拼的，只改首个 `<a:t>` 会残留「倍」「2,674 : 1,476）」。需把 run 合并成一个。
