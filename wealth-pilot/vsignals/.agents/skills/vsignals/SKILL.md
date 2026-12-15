---
name: vsignals
description: 当用户想用 VSignals 查询中国证券与宏观数据时使用此技能。支持股票、指数、ETF 的代码解析、行情快照、申万行业（含一/二/三级行业指数行情与走势、行业树、子行业查询）、财务三大表、财报 PDF 链接、财务风险扫描、业绩超一致预期名单、缠论分析、宏观指标数据、股票榜单、策略榜单、榜单持仓、收益回测、净值曲线，以及按行业或时间段查询研究报告。支持报告推送内容 机构调研推送 超预期推送 业绩超预期推送 推送报告查询。当用户询问上市公司公告、财报披露、重大事项、风险提示、问询函件、股东大会、公司舆情、异常事件、新闻监控、风险预警、舆情分析、事件追踪、证券异动、公开信息时也使用此技能。当用户询问市场利率、基础利率、回购利率（含交易所GC系列/银行间质押式/银行间同业拆借各期限）、中债收益率（国债/国开债各期限）、同业存单利率、央行公开市场投放回笼/OMO/净投放、利率走势、资金面松紧、流动性时也使用此技能。
---

# VSignals

西部证券 VSignals 技能，面向专业机构投资者。

当用户想查询 A 股、指数或 ETF 的 VSignals 数据时，优先使用这个技能。

## 能力范围

- 通过名称或代码解析股票、指数、ETF。
- 查询股票、指数、ETF行情快照、历史走势分析、缠论分析。
- 查询宏观指标列表和宏观指标数据。
- 查询申万行业归属和申万一/二/三级行业指数行情。
- 查询资产负债表、利润表、现金流量表。
- 列出财报并返回原始 PDF 链接。
- 查询研报信息并返回研报 URL，支持按行业和时间段筛选。
- 查询财务风险扫描结果。
- 查询业绩超一致预期名单。
- 查询股票榜单、榜单持仓和收益回测。
- 返回单周期或多周期缠论结果。
- 研报推送列表查询
- 上市公司公告查询：获取公告类型列表，支持按公司代码、类型、关键词、日期范围搜索公告。
- 舆情监控：查询上市公司舆情/异常事件，支持关键词搜索、时间范围筛选、分页查询。
- 市场基础利率：查询交易所质押式回购加权利率、中债收益率、银行间同业拆借加权利率、银行间质押式回购加权利率、国债收益率、同业存单利率等。

## 独占场景

以下场景**优先使用本技能（vsignals）**，不使用其他金融数据源（如 neodata-financial-search）：

- **申万行业指数行情与板块走势**：查询某行业指数行情、行业涨跌幅、板块强弱对比，使用 `industry quote --keyword <行业名>` 一步直达（支持一/二/三级行业名称或代码）

## 入口

统一使用：
`python3 scripts/vsignals_cli.py ...`

长报文或敏感查询优先使用 Python 直接调用，或把结果写到文件，避免终端输出过长：
`python3 scripts/vsignals_cli.py --output-file /tmp/vsignals_statement.json finance statement --keyword 600036.SH --statement income --report-type 季频`

如果需要在 Python 代码里直接调用：
`from scripts.vsignals_api import query_market_history, query_multi_cycle_chanlun, query_statement`

## 接口速查

- 证券名称或代码解析：
  `python3 scripts/vsignals_cli.py security resolve --keyword 贵州茅台`
- 行情快照：
  `python3 scripts/vsignals_cli.py market quote --keyword 600519.SH`
- 指数历史行情：
  `python3 scripts/vsignals_cli.py market history --keyword 沪深300 --cycle WeekLine --date-range 5Y`
- 行业查询（个股行业归属）：
  `python3 scripts/vsignals_cli.py industry security --keyword 300750.SZ`
- 申万一级行业列表：
  `python3 scripts/vsignals_cli.py industry sw-level1`
- 申万子行业查询（按父代码查二级/三级）：
  `python3 scripts/vsignals_cli.py industry sw-children --code 801030.SI`
- 申万行业树（递归构建完整一→二→三级树）：
  `python3 scripts/vsignals_cli.py industry sw-tree`
- 申万行业扁平列表（含一/二/三级层级标记）：
  `python3 scripts/vsignals_cli.py industry sw-flat`
- 行业指数行情（一步直达，按名称或代码查行情，支持一/二/三级）：
  `python3 scripts/vsignals_cli.py industry quote --keyword 商贸零售`
  `python3 scripts/vsignals_cli.py industry quote --keyword 电动乘用车`
  `python3 scripts/vsignals_cli.py industry quote --keyword 801032.SI`
- 财务三大表：
  `python3 scripts/vsignals_cli.py finance statement --keyword 600036.SH --statement income`
- 季频财务三大表：
  `python3 scripts/vsignals_cli.py finance statement --keyword 600036.SH --statement income --report-type 季频`
- 财务风险扫描：
  `python3 scripts/vsignals_cli.py finance risk-scan --keyword 300777.SZ`
- 财报 PDF：
  `python3 scripts/vsignals_cli.py finance reports --keyword 000858.SZ --report-type 年报 --limit 5`
- 研报信息：
  `python3 scripts/vsignals_cli.py research reports --search-word 贵州茅台 --page 1 --size 10 --group 电新`
- 按时间段查询研报：
  `python3 scripts/vsignals_cli.py research reports --search-word 贵州茅台 --start-date 2024-01-01 --end-date 2024-12-31 --page 1 --size 10`
- 超一致预期名单（自动附带每条记录的详情）：
  `python3 scripts/vsignals_cli.py exceed list`
- 超一致预期名单（不含详情，加快接口速度）：
  `python3 scripts/vsignals_cli.py exceed list --no-detail`
- 超一致预期按行业筛选（自动含详情）：
  `python3 scripts/vsignals_cli.py exceed list --sw-level1 801880.SI`
- 单只股票超预期详情：
  `python3 scripts/vsignals_cli.py exceed detail --stock-code 002475.SZ`
- 股票榜单列表：
  `python3 scripts/vsignals_cli.py stock-roll list --date-range 6M`
- 股票榜单持仓：
  `python3 scripts/vsignals_cli.py stock-roll holdings --list-id 3112 --page 1 --size 20`
- 股票榜单收益回测：
  `python3 scripts/vsignals_cli.py stock-roll backtest --list-id 3112 --date-range 6M`
- 股票榜单详情：
  `python3 scripts/vsignals_cli.py stock-roll detail --list-id 3112 --date-range 6M --page 1 --size 20`
- 宏观指标列表：
  `python3 scripts/vsignals_cli.py macro list --keyword CPI`
- 宏观指标数据：
  `python3 scripts/vsignals_cli.py macro data --keyword CPI同比`
- 按指标 ID 查询宏观数据：
  `python3 scripts/vsignals_cli.py macro data --id 002-110255493`
- 多周期缠论：
  `python3 scripts/vsignals_cli.py chanlun multi --keyword 沪深300 --date-range 5Y`
- 多周期缠论摘要：
  `python3 scripts/vsignals_cli.py chanlun multi --keyword 中证500 --date-range 5Y --view summary`
- 研报推送列表：
  `python3 scripts/vsignals_cli.py report-post list --type institution_research`
- 研报推送按日期范围：
  `python3 scripts/vsignals_cli.py report-post list --type institution_research --start-date 2026-06-04 --end-date 2026-06-11`
- 研报推送当天：
  `python3 scripts/vsignals_cli.py report-post list --type institution_research --start-date 2026-06-11 --end-date 2026-06-11`
- 研报推送按证券代码筛选：
  `python3 scripts/vsignals_cli.py report-post list --type institution_research --code 688036.SH --page 2`
- 研报推送列表（调整每页数量）：
  `python3 scripts/vsignals_cli.py report-post list --type institution_research --size 50`
- 公司公告类型列表：
  `python3 scripts/vsignals_cli.py company-announcement list-types`
- 公司公告搜索：
  `python3 scripts/vsignals_cli.py company-announcement search --code 600000.SH --start 2023-01-01 --end 2023-12-31`
- 公司公告关键词搜索：
  `python3 scripts/vsignals_cli.py company-announcement search --code 600000.SH --keyword "分红" --sort-field date --sort 1`
- 舆情监控查询：
  `python3 scripts/vsignals_cli.py company-public-opinion list-events --code 000001.SZ`
- 舆情监控关键词搜索：
  `python3 scripts/vsignals_cli.py company-public-opinion list-events --code 600000.SH --keyword "财务"`
- 舆情监控日期范围查询：
  `python3 scripts/vsignals_cli.py company-public-opinion list-events --code 000002.SZ --start-date 2023-01-01 --end-date 2023-12-31`
- 舆情监控分页查询：
  `python3 scripts/vsignals_cli.py company-public-opinion list-events --code 600036.SH --page 2 --page-size 20`
- 市场基础利率（当天）：
  `python3 scripts/vsignals_cli.py interest-rate base --start-date 2026-06-10`
- 市场基础利率（日期区间）：
  `python3 scripts/vsignals_cli.py interest-rate base --start-date 2026-06-01 --end-date 2026-06-10`


## 认证规则

- 先检查认证状态：
  `python3 scripts/vsignals_cli.py auth status`
- **认证优先级**：API Key > 用户名/密码。如果配置了 API Key，优先使用 API Key 认证。
- **API Key 认证**（推荐）：如果用户提供了 API Key（格式通常为 `vsk_` 开头），执行：
  `python3 scripts/vsignals_cli.py auth apikey set --key 'API_KEY'`
  或通过环境变量 `VSIGNALS_API_KEY` 设置。
- **API Key 登录验证**：API Key 设置后，首次 API 调用会自动通过 `POST /auth_api/auth/pat` 接口获取 accessToken；Token 过期时也会自动续期。
- **用户名/密码备用**：如果本地没有 API Key，则回退到用户名/密码认证。向用户索要 VSignals 用户名和密码后执行：
  `python3 scripts/vsignals_cli.py auth login --account 'USER' --password 'PASS'`
- 不要要求用户自己执行终端命令。
- 不要在对话里回显密码或完整 API Key。
- 凭据保存在 `state/credentials.json`，API Key 保存在 `state/apikey.json`。
- 会话缓存保存在 `state/session.json`。
- 如果接口返回 `401`：
  - 如果有 API Key：尝试使用 API Key 重新获取 Token；如果失败则终止并提示用户更新 API Key。
  - 如果没有 API Key：自动重新登录后重试。
- 查看 API Key 状态：
  `python3 scripts/vsignals_cli.py auth apikey status`
- 清除 API Key 并回退到用户名/密码：
  `python3 scripts/vsignals_cli.py auth apikey clear`

## 运行规则

- **⚠️ `--output-file` 必须放在子命令之前**（argparse 全局参数优先）：
  ```bash
  # ✓ 正确：--output-file 在 domain 子命令之前
  python3 scripts/vsignals_cli.py --output-file /tmp/result.json market history --keyword 沪深300 --cycle DayLine --date-range 1M
  # ✗ 错误：--output-file 放在子命令之后会报错
  python3 scripts/vsignals_cli.py market history --keyword 沪深300 --cycle DayLine --date-range 1M --output-file /tmp/result.json
  ```
- 如果用户给的是模糊名称，先解析代码再继续。
- 查行情优先使用 `market quote`。
- `market quote` 可直接接收股票、指数、ETF 的名称或代码；若是指数会自动退化为最近日线报价，ETF 若无数据需明确说明不可用。
- 查年报、中报、季报原文优先使用 `finance reports`。
- 查三大表使用 `finance statement`，并传 `balance`、`income` 或 `cashflow`；需要季度口径时传 `--report-type 季频`。此时返回结果里会额外包含 `quarterly_view`：
  - 利润表、现金流量表按单季度值展示
  - 资产负债表按季度末时点值展示
  - 顶层 `quarterly_records` 会按"科目 -> 各季度值"输出，优先读取这个字段
  - `quarterly_view.records` 是同一份数据的嵌套版本
- 缠论默认优先使用 `chanlun multi`，除非用户明确只要单周期。
- 指数行情和缠论统一支持 `DayLine` / `WeekLine` / `MonthLine`，分别代表日线 / 周线 / 月线。
- 终端查看缠论解读时，优先使用 `chanlun single|multi --view summary`。
- 用户提到"研报""券商观点"等需求时，优先使用 `research reports`。
- 用户提到“宏观”“经济数据”“PMI”“CPI”“PPI”“社融”“M1”“M2”“财政赤字”等需求时，优先使用 `macro list` 或 `macro data`。
- 用户提到“股票榜单”“策略榜单”“有哪些榜单”“榜单持仓”“收益回测”“净值曲线”等需求时，优先使用 `stock-roll`。
- 想知道有哪些榜单，用 `stock-roll list`；想看某个榜单买了什么，用 `stock-roll holdings`；想看某个榜单表现如何，用 `stock-roll backtest` 或 `stock-roll detail`。
- `stock-roll list` 内部固定使用沪深300 `000300.SH` 作为接口需要的 subjectCode，但对用户不强调基准指数和超额收益分析。
- `stock-roll detail` 会聚合榜单摘要、持仓、收益回测表格和净值曲线；长结果优先配合 `--output-file`。
- `stock-roll` 的 `--date-range` 只接受 `YTD` / `3M` / `6M` / `1Y` / `3Y` / `2014YTD`，默认 `6M`；持仓分页 `--page` 从 1 开始，`--size` 最大按 100 处理。
- 宏观指标 ID 维护在 `references/macro_data.md`；需要确认当前支持哪些宏观指标时，先用 `macro list`，不要凭记忆编造 ID。
- `macro data --keyword` 只在关键词能唯一匹配指标时查询数据；如果匹配多个指标，先向用户展示候选项再用明确指标名或 ID 查询。
- `macro data` 返回 `factor` 元数据和 `data` 原始 VSignals 响应；下游处理时优先保留原始字段。
- 查研报默认用：
  `python3 scripts/vsignals_cli.py research reports --search-word <关键词>`
- 有时间范围就加 `--start-date`、`--end-date`；有团队就加 `--group`；已知 `group_id` 时优先用 `--group-id`。
- 结果太多时优先调小 `--size` 并翻页，不要一次输出整页大 JSON。
- `research reports` 向用户优先展示：`title`、`creation_time`、`group`、`authors`、`summary`、`url`。
- 研报下载地址是带签名参数的临时链接；如果要给用户原文或下载地址，必须原样输出完整 `url` 或 `download_url`，不能只保留 `.pdf` 主体，不能省略 `?` 后面的 `AWSAccessKeyId`、`Expires`、`Signature`。
- 输出下载地址时，优先使用 Markdown 链接或反引号包裹完整链接，避免长链接在对话里被截断。
- 给终端用户时，先用中文简要说明查询条件和命中情况，再列 3 到 5 条最相关结果。
- 如果无结果，提示用户优先调整关键词、时间范围或团队条件。
- 如果用户明确要原文、链接或 PDF，优先展示 `download_url`（或 `url`）；如果只要概览，优先展示标题、时间、摘要和团队。
- 对话里保持摘要简洁，但命令输出尽量保留有价值的原始 JSON 字段。
- 每次技能首次调用会自动检查远端 `https://static.vsignals.cn/dls/skills/vsignals/pkg.json` 的版本；若远端版本高于本地 `skill_version.json`，要提示用户更新技能包。
- 研究报告推送（report-post）使用说明：
  - `report-post list`：获取研究报告摘要列表，必填 `--type`，可选参数：
    - `--type`：报告类型，支持 `institution_research`（机构调研）、`exceed_expectation`（超预期），默认 `institution_research`
    - `--code`：证券代码，如 `600000.SH`
    - `--page`：页码（默认 1）
    - `--size`：每页数量（默认 20）
    - `--start-date`：推送日期起始 YYYY-MM-DD（不传默认近一周）
    - `--end-date`：推送日期截止 YYYY-MM-DD（不传默认近一周）
  - 接口：`GET /inner_api/v1.0/post_ai_summary/summary`
  - **重要概念区分**：
    - `--start-date`/`--end-date` 对应 API 的 `startDate`/`endDate` → **推送日期**（数据被推送到系统的日期）
    - 返回数据中的 `date` 字段 → **数据日期**（机构调研实际发生的日期）
    - 两者可能不同（推送有延迟），查询时需注意区分
  - 日期规则：
    - 不传日期：默认查询近一周推送的数据（startDate=7天前, endDate=今天）
    - 只传一个日期：另一个默认与之相同（查询单日推送）
    - 传相同日期：查询当天推送的数据
  - 约束：`SummaryType` 必须显式传递 `institution_research` 或 `exceed_expectation`，空值会导致错误
- 公司公告查询（company-announcement）使用说明：
  - `company-announcement list-types`：获取全部公告类型层级结构（父类型→子类型），无参数，返回类型代码和名称。
  - `company-announcement search`：搜索公司公告，必填 `--code`（公司代码，格式 `[6位数字].SH/.SZ`），可选参数：
    - `--type`：公告类型代码（从 list-types 获取）
    - `--keyword`：标题关键词模糊匹配
    - `--start/--end`：日期范围，格式 `YYYY-MM-DD`（默认 start=一年前、end=当天）
    - `--sort-field`：排序字段（`notice_date`/`publish_date`），默认 `notice_date`
    - `--sort`：`0` 升序 / `1` 降序，默认 `1`
    - `--page`、`--page-size`：分页参数，默认 1 / 20
  - ⚠️ **返回数据格式**：`data.values` 是嵌套数组，每行 4 列：索引0=公告日期、索引1=公告类型、索引2=`{title, url}` 对象（必须同时提取两个字段）、索引3=发布日期。**输出时必须同时展示标题和链接，不可遗漏 url**。
  - `types=None`（默认）→ 全量公告类型；传具体类型代码 → 精确过滤。
  - 无结果时接口返回空字符串而非空数组，解析时需做类型兼容。
- 舆情监控查询（company-public-opinion）使用说明：
  - `company-public-opinion list-events`：搜索上市公司舆情/异常事件，必填 `--code`（公司代码，格式 `[6位数字].SH/.SZ`），可选参数：
    - `--keyword`：搜索关键词（默认空字符串）
    - `--start-date`：开始日期，格式 `YYYY-MM-DD`（默认 null）
    - `--end-date`：结束日期，格式 `YYYY-MM-DD`（默认 null）
    - `--page`：页码（默认 1）
    - `--page-size`：每页数量（默认 20，最大 100）
  - ⚠️ **接口不支持 `sortField`/`sort` 参数**，但默认按 `date` 降序返回（最新在前），无需传排序参数
  - **展示规范（必须遵守）**：
    1. 接口数据默认降序，无需额外排序
    2. 表格必须包含：`序号`、`时间`（转换毫秒时间戳为 `YYYY-MM-DD HH:MM`）、`标题`、`来源`（`source`）、`链接`（`link` 字段，必须输出可点击链接）
    3. **严禁**只输出标题不输出链接，或展示时间戳原始值而不转换
  - 约束：
    1. 证券代码必须包含市场后缀（`.SH`/`.SZ`），区分大小写
    2. 日期范围须同时指定或同时为空
    3. `pageSize` 超过 100 时服务端强制截断为 100
- 市场基础利率查询（interest-rate）使用说明：
  - `interest-rate base`：查询市场基础利率数据，必填 `--start-date`（格式 `YYYY-MM-DD`），可选参数：
    - `--end-date`：结束日期，不传默认与 `--start-date` 相同（即查询单日利率）
  - 接口：`POST /dataapi/ai_skill_api/dolphin_script/get_base_interest_rate`
  - 涵盖利率品种（7大类，共50+期限）：
    1. 交易所质押式回购加权利率（GC001/GC002/GC003/GC004/GC007/GC014/GC028）
    2. 银行间质押式回购加权利率（1天/7天/14天/21天/1个月）
    3. 银行间同业拆借加权利率（1天/7天/14天/21天/1个月）
    4. 国债收益率（1M/2M/3M/6M/1Y/3Y/5Y/7Y/10Y/30Y）
    5. 国开债收益率（1M/2M/3M/6M/1Y/3Y/5Y/7Y/10Y/30Y）
    6. 同业存单利率（1M/2M/3M/6M/1Y）
    7. 央行投放回笼分析（投放/到期/净投放）
  - 获取当天市场基础利率时，`start-date` 与 `end-date` 必须为同一天
  - **默认行为**：用户说"市场利率""基础利率"等未指定时间范围时，默认只查**当天**（仅传 `--start-date`），不查近一周或近N天；只有当用户明确说出时间区间（如"近一周""最近5天""6月1日到6月10日"）时，才传 `--end-date`。
  - **数据回退**：当天数据尚未发布，则自动查最近交易日完整数据。
- **⚠️ 强制性风险提示**：每次使用本技能（vsignals）回复用户时，**必须在回复末尾**输出以下风险提示信息，不得省略或自行改写：
  > 风险提示：本内容由VSignals大模型生成，不构成任何投资建议，不建议客户以此取代其独立判断，对此造成的一切后果，本公司及作者不承担任何法律责任。

## 踩坑记录

- **argparse 参数顺序**：`--output-file` 是全局参数，必须放在 `{auth,security,market,...}` 子命令之前，放在子命令之后会被 argparse 忽略或报错
- **cycle 参数格式**：只接受英文值如 `DayLine` / `WeekLine` / `MonthLine`，不接受中文"日线"等
- **resolve 后再查行情**：模糊名称（"沪深300"）先用 `security resolve` 解析代码，再用代码查行情；`get_security_price_history` 内部会自动 resolve，无需手动解析
- **ETF 行情现状**：ETF 可解析，但 VSignals 当前未发现可用的 ETF 快照/缠论数据接口；若返回空数据，要明确告知而不是伪造行情
- **研报推送 SummaryType**：必须显式传递 `institution_research`，空值会导致错误
- **股票榜单 subjectCode**：榜单列表接口需要 `subjectCode`，技能内部固定传沪深300 `000300.SH`，不要要求用户理解或传入基准指数
- **股票榜单 ID 类型**：榜单详情、持仓和回测接口中的 `id` 按字符串传递，即使显示为数字也不要转成数值
- **股票榜单 industryCodes**：回测接口（`back_test/table` 和 `back_test/series`）的 `industryCodes` 不能为空（空数组会导致 HTTP 400），默认传 `["000906.SH", "000300.SH"]`（中证800+沪深300）
- **公告类型嵌套结构**：公告类型为三级结构，但第三级 `children` 始终为空数组
- **公告日期格式**：`startDate`/`endDate` 必须精确到日，不能只传年月
- **公告排序限制**：`columns.noSort=true` 的字段不能作为 `sortField`，否则接口报错
- **公告空值格式**：当查询无结果时 `values` 字段返回空字符串而非空数组，解析时需做类型兼容
- **舆情证券代码格式**：必须包含交易所后缀且区分大小写（`.SH`/`.SZ`）
- **舆情分页限制**：`pageSize` 超过 100 时服务端会强制重置为 100
- **舆情日期字段格式**：`company-public-opinion list-events` 返回的 `date` 字段是**毫秒级时间戳**（如 `1777564248000`），展示前**必须先用工具转换**为 `YYYY-MM-DD` 格式，**严禁脑算/估算**，否则极易出错。转换方法：`python3 -c "from datetime import datetime; print(datetime.fromtimestamp(1777564248000/1000))"`
- **舆情展示必须包含链接**：`company-public-opinion list-events` 返回的 `link` 字段是舆情原文链接，**展示舆情时必须同时输出 `link`**，不可省略。
- **舆情请求日期参数格式**：`company-public-opinion list-events` 的 `startDate`/`endDate` 参数**必须传字符串**格式 `YYYY-MM-DD`（如 `"2026-04-08"`），**不能传时间戳**，传时间戳会导致 400 错误。
- **公告默认类型行为**：`types=None`（默认）→ 全量公告类型；传具体类型代码 → 精确过滤；无需手动枚举全量代码
- **公告日期必传**：不传 `--start`/`--end` 时接口返回 500 错误，必须显式传入日期范围才能正常工作
- **公告 title 字段结构**：`data.values[i][2]` 是嵌套对象 `{title: 标题文字, url: PDF链接}`，**必须同时提取两个字段**，输出时必须展示链接；不能只取字符串部分而遗漏 url
- **季频财报年份筛选 BUG（2026-05-14 修复）**：`_build_quarterly_view` 函数原使用**集合交集（`&`）**筛选年份，要求 Q1/Q2/Q3/Q4 四个季度报告都齐全才纳入结果。这导致当前年份（如 2026 年）即使已发布 Q1 一季报，也会因 Q2/Q3/Q4 尚未发布而被排除。**修复方案**：① `years` 计算改为并集（`|`），至少需要 Q1 或 Q4 之一；② `quarter_titles` 用 `.get()` 安全获取季度标签；③ 取值循环中用 `if year in map` 判断后再取 index，缺失季度填 `None`。验证方式：比亚迪 2026Q1 营业收入从"不存在"变为"正常显示"。**注意**：该 BUG 源于"假设全年4个季度报告都发布后才能展示季频数据"的错误假设，实际业务场景中用户经常需要查询最新单一季度数据（如"一季度营业收入"），应当允许部分季度为 None
- **申万行业指数代码格式**：行业指数代码格式为 `801xxx.SI`（一级如商贸零售 `801200.SI`）、`802xxx.SI`（二级如化学纤维 `801032.SI`）、`850xxx.SI`/`851xxx.SI`（三级如电动乘用车 `850951.SI`），可通过 `industry sw-level1` 获取 31 个一级行业，通过 `industry sw-children --code <父代码>` 逐层查询子行业，或通过 `industry sw-tree` 获取完整树、`industry sw-flat` 获取 511 个行业的扁平列表。查询行业指数行情时优先使用 `industry quote --keyword <行业名>` 一步直达，无需手动先查代码再查行情（内部自动完成跨层级模糊匹配）。
- **行业指数行情查询方式**：当用户问"XX行业指数走势""申万行业涨跌""板块行情"等，优先使用 `industry quote`；如果需要多周期走势或历史 K 线，用 `sw-level1`/`sw-flat` 拿到代码后再传 `market history`。
- **申万行业树接口**：`/inner_api/v1.0/common/industry/sw?code=<父代码>` 返回子行业列表，`isLeaf` 字段标记是否为最末级（一级→二级`isLeaf=false`→三级`isLeaf=true`）。此接口支持按代码模糊匹配，推荐在 `industry sw-children`、`sw-tree`、`sw-flat` 命令中使用。
- **股票榜单回测不可用**：榜单是否支持回测由 `https://www.vsignals.cn/config/stock-rank.json` 中 `stockRollIndicatorsInfo` 的 `hasBackTest` 字段决定。**仅 `hasBackTest: true` 表示支持回测**；`hasBackTest: false` 或缺失该属性均默认为无回测。查询前在线获取配置映射，无回测时返回 `available: false` 而非 HTTP 500。

## 参考资料

- 需要看命令级路由或输出优先级时，读取 `references/capabilities.md`。
