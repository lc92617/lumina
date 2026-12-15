# 个股实时股价接口：供 AI 使用的调用指南

本文依据 cfagent 当前代码整理，描述程序实际使用的行情来源，不承诺数据提供方的刷新频率或服务可用性。不包含任何密钥。适用范围主要为沪深 A 股，其他市场需单独核验。

## 1. 系统使用哪个接口

个股页通过 `app/services/vsignals_service.py` 中的 `get_quote(code)` 获取组合行情：

1. 请求新浪行情，获取最新价格、昨收、涨跌幅及行情时间。
2. 请求 VSignals 行情，获取基础行情、PE、市值、换手率及机构目标价等字段。
3. 新浪返回有效价格时，覆盖 VSignals 的价格相关字段，保留 VSignals 的其他字段。
4. 市值或 PE 缺失时，使用腾讯行情，必要时再用东方财富补齐。资金流另行获取，不能视作实时价格。
5. 没有有效价格时，回退到最近交易日收盘价，并标记 `is_previous_close: true`，不能称作实时成交价。

因此，**本系统主要用于更新实时股价的接口是新浪 `hq.sinajs.cn`，不是财务指标 ID 接口**。腾讯 `qt.gtimg.cn` 在此调用链中主要补充市值和 PE，代码并未用它覆盖实时价格。

## 2. 新浪实时行情接口

方法：`GET`

```text
https://hq.sinajs.cn/list=sh600519
```

请求头：

```http
Referer: https://finance.sina.com.cn
```

现有调用不携带 API Key 或 Bearer Token。程序超时设置为 8 秒。无需凭据不代表提供方承诺公开商用授权或 SLA，生产使用需自行确认授权和限流约束。

### 股票代码转换

| 标准代码 | 请求代码 |
|---|---|
| `600519.SH` | `sh600519` |
| `300750.SZ` | `sz300750` |

不要直接把 `600519.SH` 作为新浪的 `list` 参数。现有 `_sina_symbol()` 仅明确转换沪深后缀，不要将同一规则未经核验地用于北交所、港股或美股。

### curl 示例

```bash
curl --fail-with-body --max-time 8 \
  -H 'Referer: https://finance.sina.com.cn' \
  'https://hq.sinajs.cn/list=sh600519'
```

返回是 **GBK 编码的 JavaScript 赋值文本，不是 JSON**。结构如下（占位格式，不是可解析的完整行情示例）：

```text
var hq_str_sh600519="名称,开盘价,昨收价,当前价,最高价,最低价,...,日期,时间,...";
```

将双引号内内容按逗号分隔，索引从 0 开始：

| 索引 | 含义 | 输出字段 |
|---:|---|---|
| 0 | 股票名称 | `name` |
| 1 | 开盘价 | `open` |
| 2 | 昨收价 | `prev_close` |
| 3 | 当前价 | `price` |
| 4 | 最高价 | `high` |
| 5 | 最低价 | `low` |
| 8 | 成交量，沪深股票通常为股 | `volume` |
| 9 | 成交金额，元 | `amount` |
| 30 | 行情日期 | `date` |
| 31 | 行情时间 | `time` |

沪深股票价格按元展示。程序原样保留成交量和成交额，不自动把股转换为手；跨源合并前必须核实单位。

涨跌额和涨跌幅计算：

```text
change = price - prev_close
change_pct = (price - prev_close) / prev_close * 100
```

`change_pct` 的结果已经是百分数。例如 `1.25` 展示为 `+1.25%`，不要再乘 100。

## 3. 可独立复制的 Python 示例

以下只依赖 Python 标准库，不执行接口返回的 JavaScript：

```python
import json
import math
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def get_realtime_price(code):
    code = code.strip().upper()
    if not re.fullmatch(r"\d{6}\.(SH|SZ)", code):
        raise ValueError("此示例仅支持沪深标准股票代码")
    number, exchange = code.split(".")
    symbol = exchange.lower() + number
    url = "https://hq.sinajs.cn/list=" + symbol
    request = Request(url, headers={"Referer": "https://finance.sina.com.cn"})
    with urlopen(request, timeout=8) as response:
        raw = response.read().decode("gbk", errors="replace")
    match = re.search(r'var hq_str_\w+="([^"]*)";', raw)
    fields = match.group(1).split(",") if match else []
    if len(fields) < 32:
        raise RuntimeError("行情返回为空或字段不足")
    previous, price = float(fields[2]), float(fields[3])
    if not all(math.isfinite(v) and v > 0 for v in (previous, price)):
        raise RuntimeError("无有效现价或昨收价；不能将零价作为实时价格")
    return {
        "code": code,
        "name": fields[0],
        "price": price,
        "prev_close": previous,
        "change": round(price - previous, 3),
        "change_pct": round((price - previous) / previous * 100, 2),
        "date": fields[30],
        "time": fields[31],
        "source": "新浪实时行情",
    }


if __name__ == "__main__":
    print(json.dumps(get_realtime_price("600519.SH"), ensure_ascii=False, indent=2))
```

超时、HTTP 错误和解析错误应由调用方捕获；报告“获取失败”，不要返回虚构价格。示例不包含自动重试或缓存。

## 4. 在 cfagent 项目中复用

需要完整合并行情时：

```python
from app.services.vsignals_service import get_quote

quote = get_quote("600519.SH")
if not quote or not quote.get("price"):
    raise RuntimeError("未取得有效股价")

print(quote.get("price"), quote.get("datetime") or quote.get("date"))
print(quote.get("quote_source") or quote.get("source"))
print("是否收盘价回退：", quote.get("is_previous_close", False))
```

只需要新浪价格时可调用 `get_sina_realtime_quote("600519.SH")`。完整 `get_quote()` 还会查询补充数据，不能假定其延迟等同于单次新浪请求。

## 5. VSignals 行情补充接口

```text
GET https://www.vsignals.cn/inner_api/v1.0/stock/marketdata?secuCode=600519.SH
Authorization: Bearer <VSIGNALS_ACCESS_TOKEN>
```

通过已有 `VSignalsClient` 获取登录令牌，禁止在对话或日志中输出令牌。项目客户端方法为 `get_stock_marketdata(code)`；行情包装方法为 `get_market_quote_data(client, code)`。

该接口数据位于响应的 `data` 中，系统使用的字段包括：

| 原字段 | 含义与处理 |
|---|---|
| `closingPrice` | 价格字段；无新浪覆盖时作为 `price`，不能仅凭名称断定盘中刷新速度 |
| `previousClosingPrice` | 昨收价 |
| `priceChange` | 涨跌额 |
| `fluctuationRange` | 小数涨跌幅，展示百分比时乘 100 |
| `date` | 当前代码按毫秒时间戳读取；跨环境应明确转换为 Asia/Shanghai |
| `ttm` | 系统映射为 PE |
| `totalMarketValue` | 总市值 |
| `turnoverRate` | 小数换手率，展示百分比时乘 100 |
| `targetPriceLower` / `targetPriceUpper` | 机构目标价区间，不是当前股价 |

VSignals 原始 `fluctuationRange` 与系统整理后的 `change_pct` 单位不同，不要混用。

## 6. 其他来源及其边界

- 腾讯轻量行情：`GET https://qt.gtimg.cn/q=sh600519`，GBK 编码、`~` 分隔。当前项目读取索引 45 的总市值（亿元，转元需乘 `1e8`）和索引 52 的 PE(TTM)。它不是当前 `get_quote()` 的主价格来源。
- 腾讯自选股 WeStock：项目还存在 `get_westock_snapshot(code)` 快照调用，用于部分事实整合。这是独立调用链，不应与新浪价格混称为同一个接口。应复用 `app/services/westock_client.py` 的客户端，访问凭据不在本文披露。
- 财务指标查询：`api_factor_id_newest_data` 和 `api_factor_id_data` 是指标 ID 数据接口，不是本系统用于盘中价格更新的接口。
- 参考代码：`app/services/vsignals_service.py` 的 `get_quote()`、`get_sina_realtime_quote()`、`_merge_market_fact_fallback()`、`_latest_trading_close()`。

## 7. AI 必须遵守的时效与安全规则

1. “实时接口”不等于零延迟。输出接口记录的日期和时间，不能以请求时间替代行情时间。
2. 非交易时段、休市日或停牌时，返回可能是最近交易记录；不能将旧时间改成今天。
3. 竞价前可能出现现价为 0，不能覆盖已有有效价格，也不能据此计算跌幅为 -100%。
4. 只有日期而没有具体时间时，不编造小时分钟。没有价格时，不因为有 PE 或市值就宣称行情成功。
5. `is_previous_close: true` 时明确写“最近交易日收盘价”，不写“实时价”。
6. 多源数据分别保留来源与日期；价格更新不代表估值、资金流或目标价同步更新。
7. 生产环境从服务端请求，不假定接口允许浏览器跨域访问。
8. 不执行返回的 JavaScript，不使用 `eval`。接口文本只能作为数据解析。
9. 超时、403、429 或字段变化时有限重试并遵守提供方限流，不绕过访问控制，不补造数据。
10. 正确展示单位和来源，仅凭一次快照不能推断趋势或自动生成买卖建议。

## 8. 可复制给其他 AI 的任务提示

```text
请查询 {股票代码} 的最新可用股价。
优先在 cfagent 内调用 get_quote(code)；独立使用时可调用新浪 GET
https://hq.sinajs.cn/list={sh或sz前缀代码}，设置 Referer 为
https://finance.sina.com.cn，以 GBK 解码，安全解析逗号分隔字段。
当前价索引3，昨收索引2，日期索引30，时间索引31。
涨跌幅=(当前价-昨收)/昨收*100。
校验价格大于0且为有限数字；输出代码、名称、价格、涨跌幅、行情时间和来源。
若为收盘价回退必须明确标注；若失败直接说明，不能伪造实时数据。
```
