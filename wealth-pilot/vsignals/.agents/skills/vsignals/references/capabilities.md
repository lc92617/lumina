# VSignals 接口速查

当你需要精确判断 VSignals 请求该走哪个命令时，查看这个文件。

## 能力面

- `auth status|login|logout`：本地凭据与会话管理
- `security resolve`：证券代码与名称解析
- `market quote|history`：行情快照与历史走势分析
- `industry security|sw-level1|sw-children|sw-tree|sw-flat|quote`：申万行业查询（含一/二/三级行业列表、行业树、行业指数行情）
- `finance statement|reports|risk-scan`：财务三大表、财报 PDF、财务风险扫描
- `research reports`：研报信息、研报 URL（支持按行业或时间段筛选）
- `exceed list|detail`：业绩超一致预期名单（自动附带详情）与单只股票详情
- `macro list|data`：宏观指标列表与指标数据查询
- `stock-roll list|holdings|backtest|detail`：股票榜单、榜单持仓、收益回测与净值曲线
- `chanlun single|multi`：缠论分析
- `report-post list`：研究报告推送（机构研报摘要列表）
- `company-announcement list-types|search`：上市公司公告查询（类型列表/公告搜索）
- `company-public-opinion list-events`：上市公司舆情/异常事件监控
- `interest-rate base`：市场基础利率查询（7大类：交易所GC回购/银行间质押式回购/银行间同业拆借/国债/国开债/同业存单/央行投放回笼，共50+期限）

## 命令映射

- 解析证券：
  `python3 scripts/vsignals_cli.py security resolve --keyword 宁德时代`
- 行情快照：
  `python3 scripts/vsignals_cli.py market quote --keyword 300750.SZ`
  `python3 scripts/vsignals_cli.py market quote --keyword 沪深300`
  `python3 scripts/vsignals_cli.py market quote --keyword 510300.SH`
- 历史走势分析：
  `python3 scripts/vsignals_cli.py market history --keyword 300750.SZ --cycle DayLine --date-range 1Y`
- 指数周线走势分析：
  `python3 scripts/vsignals_cli.py market history --keyword 沪深300 --cycle WeekLine --date-range 5Y`
- 申万一级行业列表：
  `python3 scripts/vsignals_cli.py industry sw-level1`
- 申万子行业查询（按父代码查二级/三级）：
  `python3 scripts/vsignals_cli.py industry sw-children --code 801030.SI`
- 申万行业树（递归构建完整一→二→三级树）：
  `python3 scripts/vsignals_cli.py industry sw-tree`
- 申万行业扁平列表（含一/二/三级层级标记）：
  `python3 scripts/vsignals_cli.py industry sw-flat`
- 行业指数行情（按行业名称或代码查询行情，支持一/二/三级）：
  `python3 scripts/vsignals_cli.py industry quote --keyword 商贸零售`
  `python3 scripts/vsignals_cli.py industry quote --keyword 电动乘用车`
  `python3 scripts/vsignals_cli.py industry quote --keyword 801032.SI`
- 个股行业归属：
  `python3 scripts/vsignals_cli.py industry security --keyword 300750.SZ`
- 资产负债表：
  `python3 scripts/vsignals_cli.py finance statement --keyword 300750.SZ --statement balance`
- 利润表：
  `python3 scripts/vsignals_cli.py finance statement --keyword 300750.SZ --statement income`
- 季频利润表：
  `python3 scripts/vsignals_cli.py finance statement --keyword 300750.SZ --statement income --report-type 季频`
- 把长报文写到文件：
  `python3 scripts/vsignals_cli.py --output-file /tmp/statement.json finance statement --keyword 300750.SZ --statement income --report-type 季频`
- 现金流量表：
  `python3 scripts/vsignals_cli.py finance statement --keyword 300750.SZ --statement cashflow`
- 财报 PDF：
  `python3 scripts/vsignals_cli.py finance reports --keyword 300750.SZ --report-type 年报 --limit 3`
- 财务风险扫描：
  `python3 scripts/vsignals_cli.py finance risk-scan --keyword 300750.SZ`
- 研报信息：
  `python3 scripts/vsignals_cli.py research reports --search-word 贵州茅台 --page 1 --size 10 --group 电新`
- 按时间段查询研报：
  `python3 scripts/vsignals_cli.py research reports --search-word 贵州茅台 --start-date 2024-01-01 --end-date 2024-12-31 --page 1 --size 10`
- 按多个团队筛选研报：
  `python3 scripts/vsignals_cli.py research reports --search-word 贵州茅台 --group 电新 --group 医药`
- 超一致预期名单（自动附带每条记录详情）：
  `python3 scripts/vsignals_cli.py exceed list`
- 超一致预期名单（不含详情，加快查询）：
  `python3 scripts/vsignals_cli.py exceed list --no-detail`
- 按申万一级行业筛选超一致预期：
  `python3 scripts/vsignals_cli.py exceed list --sw-level1 801010 --sw-level1 801750`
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
  `python3 scripts/vsignals_cli.py macro list`
- 按关键词筛选宏观指标：
  `python3 scripts/vsignals_cli.py macro list --keyword CPI`
- 宏观指标数据：
  `python3 scripts/vsignals_cli.py macro data --keyword CPI同比`
- 按指标 ID 查宏观数据：
  `python3 scripts/vsignals_cli.py macro data --id 002-110255493`
- 单周期缠论：
  `python3 scripts/vsignals_cli.py chanlun single --keyword 300750.SZ --cycle DayLine`
- 多周期缠论：
  `python3 scripts/vsignals_cli.py chanlun multi --keyword 300750.SZ --date-range 5Y`
  `python3 scripts/vsignals_cli.py chanlun multi --keyword 沪深300 --cycles DayLine WeekLine MonthLine --date-range 5Y`
- 研报推送：获取研报摘要列表（`institution_research`=机构调研，`exceed_expectation`=超预期）：
  `python3 scripts/vsignals_cli.py report-post list --type institution_research`
- 研报推送：超预期类型：
  `python3 scripts/vsignals_cli.py report-post list --type exceed_expectation`
- 研报推送：按证券代码筛选：
  `python3 scripts/vsignals_cli.py report-post list --type institution_research --code 688036.SH --page 2`
- 研报推送：调整每页数量：
  `python3 scripts/vsignals_cli.py report-post list --type institution_research --size 50`
- 公司公告：获取公告类型列表：
  `python3 scripts/vsignals_cli.py company-announcement list-types`
- 公司公告：搜索公告（按公司代码+类型+日期）：
  `python3 scripts/vsignals_cli.py company-announcement search --code 600000.SH --start 2023-01-01 --end 2023-12-31`
- 公司公告：关键词搜索并排序：
  `python3 scripts/vsignals_cli.py company-announcement search --code 600000.SH --keyword "分红" --sort-field notice_date --sort 1`
- 舆情监控：基本查询：
  `python3 scripts/vsignals_cli.py company-public-opinion list-events --code 000001.SZ`
- 舆情监控：关键词搜索：
  `python3 scripts/vsignals_cli.py company-public-opinion list-events --code 600000.SH --keyword "财务"`
- 舆情监控：时间范围查询：
  `python3 scripts/vsignals_cli.py company-public-opinion list-events --code 000002.SZ --start-date 2023-01-01 --end-date 2023-12-31`
- 舆情监控：分页查询：
  `python3 scripts/vsignals_cli.py company-public-opinion list-events --code 600036.SH --page 2 --page-size 20`
- 市场基础利率（当天）：
  `python3 scripts/vsignals_cli.py interest-rate base --start-date 2026-06-10`
- 市场基础利率（区间）：
  `python3 scripts/vsignals_cli.py interest-rate base --start-date 2026-06-01 --end-date 2026-06-10`

## 输出优先级

- 中文请求优先输出中文摘要。
- 如果下游还要继续处理，保留关键原始字段。
- 财务风险扫描优先展示风险等级、关键风险项和触发维度。
- 财报列表优先展示标题、日期、类型和 `pdf_url`。
- 研报列表优先展示 `title`、`creation_time`、`group`、`authors`、`summary`、`url`。
- 对三大表，如果用户明确要季度口径，优先使用 `--report-type 季频`。
- `--report-type 季频` 会额外返回 `quarterly_view`，其中：
  - 利润表、现金流量表是单季度值
  - 资产负债表是季度末快照
- 如果担心标题数组和数值数组不好对应，优先读取顶层 `quarterly_records`
- 宏观指标 ID 维护在 `references/macro_data.md`；`macro list` 从该文件读取本地指标元数据，`macro data` 调用 `/serv_ai/api/v1.0/data_center/data_factor`
- 宏观数据返回结构为 `factor` 元数据加 `data` 原始响应；如果关键词匹配多个指标，需要改用更明确的关键词或 `--id`
- 股票榜单优先使用 `stock-roll list` 发现榜单，再用返回的榜单 `id` 查询 `holdings`、`backtest` 或 `detail`
- 股票榜单列表重点看榜单名称、榜单 ID、持仓数量、区间收益率、综合评分；不把基准指数和超额收益作为主要展示项
- 股票榜单持仓重点看股票代码、名称、所属行业、近20日波动率、量比、股价/120日均线等原始字段
- 股票榜单回测重点看 `performance` 表格和 `netvalue` 净值曲线；长结果优先写入文件
- `cycle` 只接受 `DayLine` / `WeekLine` / `MonthLine`，分别表示日线 / 周线 / 月线
- `market quote` 对股票优先返回快照接口；指数会退化为最近日线报价；ETF 若无数据会返回 `available: false`
- 研报查询优先用 `--search-word` 缩小范围；已知团队 ID 时优先用 `--group-id`，比团队名称匹配更稳定
- 研报推送关键字段解析：
  - `exceedExpectationDetails`：超预期事件简要列表，每项含 `name`（事件名）和 `content`（简要描述）
  - `exteraContent.summary`：完整财务分析报告（Markdown 格式），包含财务变化识别、主营业务分析、资产负债表、自由现金流、重大事项扫描、变化原因拆解、持续性判断、管理层展望、资本配置分析、分析结论等章节
  - `exteraContent.files`：相关文件列表，含 `fileName`（文件名）和 `fileUrl`（下载链接）
  - `summaryType`：可为 `institution_research`（机构研究）或 `exceed_expectation`（超预期）
  - `swIndustry`：使用申万行业三级分类代码
  - `meetingType`：会议类型枚举值，需对接方提供文档
  - `exteraContent`：字段名拼写（应为 `extraContent`），实际接口使用此拼写
  - `participantCount`：可能返回 null，需做空值处理
  - `summaryFile`：返回类型不稳定，可能为数组或 unknown，需类型断言
- 研报推送常用 ID 速查：沪深300 `000300.SH`
- 公司公告 `company-announcement` 返回的 `data.values` 格式为嵌套数组，每行对应 `notice_date`、`type`、`title`、`publish_date` 四列；无结果时返回空字符串，需做类型兼容
- ⚠️ **公告 title 解析规则**：`values[i][2]` 是嵌套对象 `{title: 标题文字, url: PDF链接}`，必须同时提取 `title` 和 `url` 两个字段；输出时必须附带公告链接，**不可遗漏**
- 公司公告核心字段优先级：`title` > `url` > `date`，始终优先展示
- `types=None`（默认）→ 全量公告类型；传具体类型代码 → 精确过滤
- ⚠️ **公告日期必传**：不传 `--start`/`--end` 时接口返回 500 错误，调用时必须显式传入日期范围（实测 2026-01-01~2026-05-08 有效）
- ⚠️ **公告排序字段限制**：`columns.noSort=true` 的字段禁止作为排序字段
- 公司代码必须带交易所后缀（`.SH` / `.SZ`），否则接口无法识别
- 舆情监控核心字段优先级：`title` > `date` > `source_type` > `content` > `link`，始终优先展示
- ⚠️ **舆情 `link` 字段必须展示**：舆情原文链接（`link`）是舆情信息的重要组成部分，**展示舆情时必须同时输出 `link`**，不可省略。输出时使用 Markdown 链接格式，如 `[标题](链接地址)`。
- ⚠️ **舆情请求日期参数格式**：`company-public-opinion list-events` 请求参数中 `startDate`/`endDate` 必须传**字符串** `YYYY-MM-DD`（如 `"2026-04-08"`），**不能传时间戳**，传时间戳会触发 400 `请求参数错误`。
- ⚠️ **舆情返回日期转换**：`date` 为**毫秒级时间戳**（如 `1777564248000`），输出时**必须先用工具转换**（如 `datetime.fromtimestamp(ts/1000)`），**严禁脑算/估算**，否则极易出错。转换目标格式 `YYYY-MM-DD`
- `source_type` 可能枚举值：`news`（新闻）、`announcement`（公告）、`social`（社交）
- `content` 超过 200 字符时建议折叠显示，完整内容通过 `link` 链接访问
- `link` 字段需拼接为可点击 URL，不可截断
- 市场基础利率返回数据按日期分组，每个日期下按"品类|期限"组织，共7大品类50+期限：交易所质押式回购（GC001~GC028）、银行间质押式回购（隔夜~1M）、银行间同业拆借（隔夜~1M）、国债（1M~30Y）、国开债（1M~30Y）、同业存单（1M~1Y）、央行投放回笼（投放/到期/净投放）；展示时优先分品类制表，按期限升序排列。