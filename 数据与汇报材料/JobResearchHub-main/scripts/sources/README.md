# Collectors

采集器只面向公开招聘信息。浏览器配置、登录态和运行结果统一写入被 Git 忽略的 `output/`，不得提交 Cookie、Token 或个人投递信息。

> [!IMPORTANT]
> 使用前确认来源网站允许访问，保持低并发，并遵守 robots.txt、平台条款和适用法律。脚本不会绕过验证码或安全验证；检测到验证页时会保存进度并暂停当前任务。

## 安装浏览器依赖

```powershell
python -m pip install -e ".[browser]"
python -m playwright install chromium
```

## 公司官网

官网采集器支持通用 HTML、JSON API、飞书招聘及部分 ATS 结构：

```powershell
python scripts/sources/official/crawl_official.py check
python scripts/sources/official/crawl_official.py --config path/to/companies.json run
```

脚本默认读取 `config/companies.example.json`，也可使用安装后提供的等价命令 `official-jobs`。先修改示例配置，再对允许访问的公司招聘页执行采集。

## BOSS

第一次运行建议显示浏览器并预留手工登录时间：

```powershell
python scripts/sources/boss/crawl_boss.py `
  --query "机器人算法" `
  --max-pages 1 `
  --max-details 10 `
  --login-wait-seconds 60
```

登录配置保存在 `output/.profiles/boss`。后续可使用同一配置继续运行；只有确认现有登录状态可用时才加 `--headless`。

## 猎聘

推荐入口捕获网站前端自身发出的搜索请求，并复用同一浏览器会话：

```powershell
python scripts/sources/liepin/crawl_liepin_api.py `
  --mode national `
  --max-pages 1 `
  --max-details 10 `
  --headed `
  --user-data-dir output/.profiles/liepin
```

当接口结构变化时，可使用纯页面解析入口：

```powershell
python scripts/sources/liepin/crawl_liepin_search.py `
  --mode national `
  --max-pages 1 `
  --max-details 3 `
  --headful
```

按公司采集时，向 API 入口传入 `--mode companies --company-file path/to/companies.json`。文件格式为 `{"companies": [{"name": "公司名"}]}`。

## 牛客

先小范围验证校招日程与公司岗位接口：

```powershell
python scripts/sources/nowcoder/crawl_nowcoder.py `
  --output output/nowcoder `
  --max-companies 5 `
  --requests-per-second 2
```

只采集校招日程时使用 `--schedule-only`；运行中断后再次执行会复用已经完成的公司文件。

## 输出与合并

| 来源 | 默认输出 |
|---|---|
| 官网脚本 | `output/official` |
| BOSS | `output/boss` |
| 猎聘 API | `output/liepin` |
| 猎聘页面 | `output/liepin-browser` |
| 牛客 | `output/nowcoder` |

采集结果是待审核的运行产物，不会自动修改 `data/main`。确认来源、完整 JD、公司归属和去重键后，再通过受控的数据更新流程重建压缩主库。
