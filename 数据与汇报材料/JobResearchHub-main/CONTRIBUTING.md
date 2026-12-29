# 贡献指南

感谢提交解析器、数据工具、测试或文档改进。请将改动限制在一个明确的数据源、解析规则、数据契约或分析行为内。

## 开发环境

```powershell
python -m pip install -e ".[dev]"
python -m compileall -q src scripts tests
python -m pytest
```

修改浏览器采集行为时，另外安装 `.[browser]` 并在目标公开页面上验证。

## 代码要求

- 使用 Python 3.11+ 和 UTF-8。
- 路径必须相对项目根目录，不能提交本机绝对路径。
- 解析器改动应保留 `full_jd`、`source.url`、`source.platform` 和采集时间。
- 新增或修改解析规则时补充聚焦测试。
- 不提交 Cookie、Token、浏览器配置、账号信息或私有投递数据。
- 采集器必须尊重 robots.txt、访问频率和来源网站条款。
- 不接受验证码绕过、风控规避或隐藏自动化行为的实现。

## 数据改动

主库是唯一完整数据副本。不要提交来源镜像、逐公司 Markdown、原始 API 响应或解压后的 JSONL。

重建主库后必须检查：

```powershell
python scripts/data/query_dataset.py --summary
python scripts/data/query_dataset.py --source official --limit 1
python scripts/data/verify_dataset.py
```

更新 `data/main/manifest.json` 中的来源计数、分片哈希和数据质量订正。任何删除或归属修正都应在清单和相关分析报告中说明。

## 提交前检查

```powershell
python -m compileall -q src scripts tests
python -m pytest
python scripts/data/query_dataset.py --category "RoboMaster" --limit 1
```

Markdown 链接应使用相对路径，命令必须可运行，文档中不能保留占位 URL、未完成标记或个人信息。
