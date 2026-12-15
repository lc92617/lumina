# StockPit — 投顾赋能智能诊断 H5 工具

> 面向财富条线投顾的一页式个股分析工具：行情快照 · 财务风险扫描 · 结构化亮点风险 · 行业配置研判 · 换股调优 · 慧投AI问答

## 项目概述

StockPit 当前重点定位为投顾赋能工具。系统以股票代码为入口，自动整合 VSignals、行情、财务、新闻、研报和行业配置数据，生成适合投顾内部研判和客户沟通前复核的一页式个股报告。

报告页重点解决三个问题：提升单股分析效率、统一投顾分析框架、把市场行业配置和换股调优建议转成可执行的观察清单。

## 核心能力

| 能力 | 说明 |
|------|------|
| 基础概览 | 行情快照、估值、市值、申万行业、概念题材、公司简介和主营业务 |
| 财务风险扫描 | 读取 VSignals 财务风险扫描，展示风险标签、风险分、风险项数量和明细 |
| 结构化亮点风险 | 按消息政策、业绩基本面、技术资金面、机构看法、财务风险输出近期亮点和风险 |
| 投顾评分 | 展示六维评分、关注事项 Top5 和主要拖累项 |
| 市场风格研判 | 以行业配置网站推荐行业为主口径，输出推荐行业、理由和调优方向 |
| 换股调优 | 申万同行业内换股参考、行业配置推荐标的，以及本标的与候选标的一年收益曲线对比 |
| 慧投AI问答 | 结合当前报告上下文、VSignals 能力、联网资料和商汤 LLM，回答投顾追问 |

## 可扩展能力

| 方向 | 扩展方式 |
|------|----------|
| 客户持仓批量诊断 | 对客户组合内多只股票批量生成风险摘要、换股候选和仓位复核项 |
| 股票池动态筛选 | 基于六维评分、财务风险、行业配置和收益曲线，形成可维护的投顾股票池 |
| 投顾沟通口径生成 | 将结构化报告转为客户可读摘要，保留数据日期、来源和合规边界 |
| 工作台/API 嵌入 | 将单股报告、问答和行业配置能力封装为接口，接入投顾工作台、企微或 APP |

## 技术栈

| 层级 | 技术 |
|------|------|
| 架构 | Python 单体应用 (FastAPI + Jinja2 SSR) |
| UI | Vant 4 (CDN) + ECharts 5 (CDN) + 原生 CSS |
| 数据库 | MySQL（业务数据） + Redis（读缓存，失败降级进程内存） |
| 认证 | JWT + bcrypt |
| 数据源 | VSignals API / yfinance / smartmoneyconcepts / SearXNG |
| 部署 | Docker 容器 + ngrok 公网穿透 |

## 项目结构

```
stockpit-h5/
├── 产品策划方案.md
├── README.md
├── .gitignore
├── requirements.txt
├── main.py                  # FastAPI 入口
├── app/
│   ├── __init__.py
│   ├── config.py            # 配置
│   ├── cache.py             # Redis 读缓存（失败降级进程内存）
│   ├── auth.py              # JWT 认证
│   ├── models.py            # 数据模型
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── auth_router.py   # 注册/登录
│   │   ├── portfolio.py     # 自选股池 CRUD
│   │   └── diagnosis.py     # 诊断 API
│   ├── engines/
│   │   ├── __init__.py
│   │   ├── trend.py         # 趋势大师(道氏)
│   │   ├── position.py      # 位置大师(ICT+波浪)
│   │   ├── momentum.py      # 势能大师(威科夫)
│   │   ├── fundamental.py   # 基本面诊断
│   │   └── risk.py          # 消息面风控
│   └── templates/
│       ├── base.html        # 基础布局
│       ├── login.html       # 登录/注册
│       ├── index.html       # 自选股池首页
│       ├── diagnosis.html   # 诊断详情
│       └── optimize.html    # 资产调优
└── static/
    └── style.css
```

## 快速启动

### 环境要求
- Python 3.11+
- pip

### 启动

```bash
cd stockpit-h5
pip install -r requirements.txt
python main.py
# 访问 http://localhost:8000
```

### 公网访问

```bash
# 先停掉测试服务，在新端口启动
python main.py --port 8000
# ngrok 穿透
ngrok http 8000
```

## 当前环境

| 项目 | 值 |
|------|-----|
| 公网 URL | https://amid-dropbox-mustang.ngrok-free.dev |
| 容器内服务 | 0.0.0.0:8888 |
| 穿透工具 | ngrok v3.39.6 |

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| v0.2 | 2026-06-06 | 位置大师叠加波浪理论；用户系统方案；ECharts 方案 |
| v0.1 | 2026-06-06 | 初始策划方案 |

## 诊断报告页（一页纸）依赖的数据接口与 Schema

诊断报告页面（`/diagnosis/report/{symbol}`）包含前端直接渲染的数据与后端异步计算的数据，数据完全对接西部证券 VSignals 系统。

### 1. 页面初始化直接渲染数据 (FastAPI Jinja2 SSR Context)

路由 `GET /diagnosis/report/{symbol}` 在首屏渲染时直接传入以下上下文变量：
- **`quote`**: 行情数据字典，字段如下：
  - `code` (str): 股票代码
  - `name` (str): 股票名称
  - `price` (float): 最新现价
  - `prev_close` (float): 前收盘价
  - `change` (float): 价格涨跌值
  - `change_pct` (float): 涨跌幅 %
  - `pe` (float/None): P/E(TTM) 估值（若亏损则为 None）
  - `market_cap` (str): 总市值（如 `"115亿"`）
  - `turnover_rate` (float/None): 换手率 %
  - `target_low` (float/None): 机构一致预期目标价下限
  - `target_high` (float/None): 机构一致预期目标价上限
- **`industry_levels`**: 申万行业分类字典：
  - `level1` (str): 一级行业名称
  - `level2` (str): 二级行业名称
  - `level3` (str): 三级行业名称
- **`wealth_rating`**: VSignals 官方自选股财富版 6 维评分字典：
  - `综合评分` (str/int)
  - `估值因子` (str/int)
  - `质量因子` (str/int)
  - `安全因子` (str/int)（原数据范围为 -100 到 100，负值代表杠杆较高或安全性较弱）
  - `成长因子` (str/int)
  - `预期因子` (str/int)
  - `趋势因子` (str/int)
- **`radar_scores`**: 前端雷达图渲染直接使用的 6 维评分数组 `[估值, 质量, 安全, 成长, 预期, 趋势]`。

---

### 2. 页面异步计算报告接口 (AJAX POST)

- **接口地址**: `POST /diagnosis/api/calc-report/{symbol}`
- **鉴权方式**: Header 携带 `Authorization: Bearer <JWT>`
- **返回结果 Schema**:
```json
{
  "ok": true,
  "data": {
    "company_intro": "公司官方真实工商介绍与简介摘要...",
    "concepts": ["概念标签1", "概念标签2", "概念标签3"],
    "highlights": [
      {
        "title": "亮点小标题",
        "desc": "详细的亮点分析说明",
        "icon": "🚀"
      }
    ],
    "risks": [
      {
        "title": "风险小标题",
        "desc": "详细的风险分析说明",
        "icon": "📉"
      }
    ],
    "radar": [83, 57, 45, 43, 66, 26], // 对应雷达图 6 维评分数组
    "top5": [
      {
        "title": "重点/中等关注风险项 — 详细文字",
        "level": "重点关注" // 或 "中等关注"
      }
    ],
    "strategy": {
      "short": {
        "eval": "短期综合研判文本...",
        "dir": "偏空 / 震荡 / 偏多",
        "support": "¥89.72",
        "resistance": "¥104.11",
        "signal": "技术信号说明",
        "warning": "⚠️ 避险提示或操作提醒"
      },
      "long": {
        "eval": "中长期综合研判文本...",
        "dir": "震荡偏多 / 谨慎看多 / 偏空",
        "logic": "投资主线或成长逻辑支撑",
        "anchor": "估值锚点说明 (如净资产/PB)",
        "target": "目标价参考文本"
      },
      "band": {
        "buy": "¥85 – 90",
        "target1": "¥129.72",
        "target2": "¥150.0",
        "stop": "¥80.0",
        "pos": "初始仓位比例说明 (如 10%)",
        "rhythm": "建仓/加仓节奏描述"
      }
    },
    "market": {
      "trend": "市场大盘成交与景气判断...",
      "main1": "主线核心题材①",
      "main2": "主线核心题材②",
      "defense": "防御方向/高股息资产",
      "position_control": "建议总仓位比例",
      "position_ai": "建议主攻仓位比例",
      "position_dividend": "建议防御仓位比例",
      "add_condition": "⚠️ 明确的加仓宏观条件"
    },
    "swap": [
      {
        "name": "标的名称",
        "code": "股票代码 (如 688111.SH)",
        "pe": "估值描述 (如 ~65x 或 --)",
        "growth": "增速预测 (如 ~15%)",
        "cap": "市值 (如 ~1300亿)",
        "logic": "同板块换股调仓逻辑"
      }
    ],
    "optimize": [
      {
        "name": "首选推荐标的",
        "badge": "首推 / 增配 / 关注 / 备选",
        "code": "代码",
        "industry": "行业",
        "score": 84, // 智选50评分
        "tech_score": 68, // 技术面得分
        "pe": "~35x",
        "growth": "+20%",
        "reason": "推荐理由与攻守兼备逻辑"
      }
    ],
    "wealth_rating": {
      "所属申万一级行业": "医药生物",
      "综合评分": "45",
      "成长因子": "43",
      "质量因子": "57",
      "安全因子": "-5",
      "估值因子": "83",
      "预期因子": "66",
      "趋势因子": "26"
    }
  }
}
```

---

### 3. VSignals 底层依赖 API 列表

后台计算与诊断流程调用的 VSignals 官方 API 接口列表：

1. **个股行情查询**
   - **Endpoint**: `GET /inner_api/v1.0/stock/marketdata`
   - **Params**: `{"secuCode": symbol}`
   - **Usage**: 获取最新价、涨跌幅、换手率、TTM PE，以及机构预期上下限（`targetPriceLower` / `targetPriceUpper`）。

2. **自选股财富评级**
   - **Endpoint**: `POST /inner_api/v1.0/wealth_stock/list`
   - **Params**: `{"page": 1, "size": 10, "positionCode": symbol, "date": timestamp, "type": 1, ...}`
   - **Usage**: 倒序前溯 7 天查询获取最新 6 维度量因子评分。

3. **估值指标明细表**
   - **Endpoint**: `POST /inner_api/v1.0/stock/analysis_list/valuation/table`
   - **Params**: `{"code": symbol, "unitKey": "table_valuation_hq_compare_value"}`
   - **Usage**: 提取 P/E(TTM)、P/B(MRQ)、股息率以及 P/S 等指标的当前值与历史中位数。

4. **公司基本工商信息**
   - **Endpoint**: `GET /inner_api/v1.0/stock/briefing/info`
   - **Params**: `{"code": symbol}`
   - **Usage**: 获取上市公司工商背景及主营简介。

5. **申万行业归属**
   - **Endpoint**: `GET /inner_api/v1.0/common/industry/sw`
   - **Params**: `{"code": symbol}`
   - **Usage**: 解析出个股所处的申万一级、二级和三级细分行业。

6. **K线历史行情**
   - **Endpoint**: `GET /inner_api/v1.0/stock/price/history` (指数使用 `/inner_api/v1.0/index/price/history`)
   - **Params**: `{"code": symbol, "cycle": "DayLine", "date_range": "250D"}`
   - **Usage**: 计算均线（MA）、趋势、阻力位支撑位（ICT）和动能。

7. **财务风险智能扫描**
   - **Endpoint**: `GET /inner_api/v1.0/finance/risk-scan`
   - **Params**: `{"code": symbol}`
   - **Usage**: 扫描资产负债率、存货周转率、应收账款等十余项核心科目异常，并打分。

8. **重大公告与舆情**
   - **Endpoint**: `GET /inner_api/v1.0/company-announcement/search`
   - **Params**: `{"code": symbol, "pageSize": 10}`
   - **Usage**: 获取近期负面/重大公告（减持、亏损、问询等），识别潜在爆雷风险。


### 4. WeStock (西牛数据) 依赖 API 列表

后台通过西牛数据接口获取更专业的盘面快照、资金流与模型诊断信号：

1. **个股技术面与资金面快照**
   - **Method**: `get_westock_snapshot(code)`
   - **Usage**: 获取个股涨跌、MACD/RSI技术指标、市盈率/总市值等因子以及系统信号。

2. **批量个股快照**
   - **Method**: `get_westock_multiple_snapshots(codes)`
   - **Usage**: 批量获取多只股票的基础面和技术面快照数据，常用于同业对比或选股策略。

3. **大盘环境与趋势**
   - **Method**: `get_westock_market_trend()`
   - **Usage**: 获取全市场大盘的综合情绪、技术评分，并提供相应的建议仓位比例。

4. **个股风险提示**
   - **Method**: `get_westock_risk(code)`
   - **Usage**: 抓取西牛系统的短线技术风险预警（如跌破支撑、资金流出等）。

5. **量化策略选股 (Screener)**
   - **Method**: `westock_screen(expression, fields, limit)`
   - **Usage**: 通过表达式（如 `intersect([PE_TTM > 0, PE_TTM < 20, TotalMV > 5000000000])`）进行条件选股，用于自动推荐低估值平替标的。

6. **个股新闻与资讯**
   - **Method**: `get_westock_news(code, limit)`
   - **Usage**: 获取腾讯新闻看点等相关实时深度研报与重大资讯。

---

### 5. LLM 与 MCP 工具能力列表

系统依赖大型语言模型（Gemini / DeepSeek）进行深层文本解析与逻辑推理，并结合 MCP 工具流：

1. **深度逻辑推理与报告生成**
   - **Service**: `LLMService.call_llm(prompt)`
   - **Usage**: 接收所有外部接口（vSignals、WeStock）的量化结构化数据，通过复杂的 Prompt 工程，自动生成专业投顾级别的短期/中长期策略分析、大盘研判以及重点关注事项。

2. **vSignals MCP 工具集成**
   - **Usage**: 在需要更深层次数据（如特殊财务扫描、高频监控）时，系统可透过大模型自动调用 `vsignals_mcp` 插件，获取专业机构数据并进行解读。

## Lumina Vue 客户端与 JSON API

新版客户端位于 Lumina 前端工程。浏览器通过同域 Gateway 访问，统一前缀为 `/wealth-advisor/api/wealth-pilot`。Gateway 验证 Lumina Bearer 令牌与 wealth-pilot 权限，传递租户和用户身份。以下路径为后端收到的相对路径。

| 方法 | 路径 | 行为 |
|---|---|---|
| GET | `/api/v1/workspace` | 客户画像、账户汇总和持仓明细，含行情、诊断摘要和影子计划 |
| POST | `/api/v1/holdings` | 新增持仓，重复标的返回 409 |
| PUT | `/api/v1/holdings/{id}` | 更新本人的数量、成本、标签与日期，日期为 null 时清空 |
| DELETE | `/api/v1/holdings/{id}` | 删除本人持仓，找不到记录或记录归其他用户所有时返回 404 |
| GET | `/api/v1/reports/{symbol}` | 获取个股快照与缓存。可选 init=1 重新初始化评分，needs_calc 为 true 时调用现有 POST /diagnosis/api/calc-report/{symbol} |

新增请求使用 JSON，必填 symbol、quantity、cost_price。可选 name、industry、tags 和 YYYY-MM-DD 格式的 buy_date。更新请求只接受 quantity、cost_price、tags、buy_date。调用方须检查 HTTP 状态和返回体的 ok 字段。新路由只允许通过 API 通道访问，不接受嵌入页面会话。

其他功能沿用现有接口。组合诊断使用 POST /portfolio/diagnosis/quick 和 /portfolio/diagnosis。报告分栏使用 /diagnosis/api/report-ai/ 下的资源。慧投 AI 和报告追问使用 /chat/api/send_stream 和 /diagnosis/api/report-ai/ask-stream/{symbol}，按 NDJSON 逐行读取。策略、反馈和影子计划部分写接口继续接受表单参数，返回 JSON。

原版 Jinja 模板、静态资源、表单入口和 Gateway 的 /ui/ 通道继续保留。新旧页面共用持仓表和报告缓存，无需迁移表结构。先更新本服务再发布 Lumina 前端。仅使用新版无需启动 React 服务。服务启动前确保 REDIS_PORT 为有效整数。
