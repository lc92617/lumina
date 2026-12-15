import json
from langchain_core.tools import tool

try:
    from vsignals_api import query_market_history, query_market_quote, resolve_security
    _SDK_IMPORT_ERROR = ""
except ImportError as exc:
    query_market_history = None
    query_market_quote = None
    resolve_security = None
    _SDK_IMPORT_ERROR = str(exc)


def _extract_kline_records(res: dict) -> list:
    """提取标准化 K 线数据记录列表 [{date, open, close, low, high, volume}]。"""
    if not isinstance(res, dict) or "history" not in res:
        return []
    records = res["history"].get("records", [])
    result = []
    for r in records:
        if not isinstance(r, dict) or not r.get("date"):
            continue
        try:
            item = {
                "date": str(r["date"])[:10],
                "open": round(float(r.get("open", 0)), 2),
                "close": round(float(r.get("close", 0)), 2),
                "low": round(float(r.get("low", 0)), 2),
                "high": round(float(r.get("high", 0)), 2),
                "volume": round(float(r.get("volume", 0) or 0), 0),
            }
        except (TypeError, ValueError):
            continue
        if not all(item[field] > 0 for field in ("open", "close", "low", "high")):
            continue
        result.append(item)
    return result


@tool
def get_kline_chart(keyword: str) -> str:
    """快速获取并绘制股票、指数或 ETF 的日 K 线、周 K 线与月 K 线交互式行情图表。默认展示日 K 线。keyword 传股票名称或代码，如'药明康德'、'宁德时代'、'600519.SH'。"""
    if not all((query_market_history, query_market_quote, resolve_security)):
        return json.dumps({
            "type": "kline_chart_error",
            "error": "VSignals SDK 导入失败",
            "detail": _SDK_IMPORT_ERROR,
        }, ensure_ascii=False)

    try:
        security = resolve_security(keyword)
        symbol = str(security.get("code") or keyword)
        sec_name = str(security.get("name") or keyword)

        # 行情名称补充失败不影响 K 线主流程。
        try:
            quote_res = query_market_quote(symbol)
            quote_security = quote_res.get("security") if isinstance(quote_res, dict) else None
            if isinstance(quote_security, dict):
                sec_name = str(quote_security.get("name") or sec_name)
        except Exception:
            pass

        periods = {
            "day": ("DayLine", "6M"),
            "week": ("WeekLine", "1Y"),
            "month": ("MonthLine", "3Y"),
        }
        series: dict[str, list] = {}
        errors: dict[str, str] = {}
        for period, (cycle, date_range) in periods.items():
            try:
                response = query_market_history(symbol, cycle=cycle, date_range=date_range)
                series[period] = _extract_kline_records(response)
                if not series[period]:
                    errors[period] = "VSignals 未返回有效记录"
            except Exception as exc:
                series[period] = []
                errors[period] = f"{type(exc).__name__}: {str(exc)[:180]}"

        available_periods = [period for period in periods if series[period]]
        if not available_periods:
            return json.dumps({
                "type": "kline_chart_error",
                "symbol": symbol,
                "name": sec_name,
                "error": "日线、周线和月线均未取得有效数据",
                "period_errors": errors,
            }, ensure_ascii=False)

        payload = {
            "type": "kline_chart",
            "symbol": symbol,
            "name": sec_name,
            "default_tab": "day" if series["day"] else available_periods[0],
            "available_periods": available_periods,
            "day": series["day"],
            "week": series["week"],
            "month": series["month"],
        }
        if errors:
            payload["period_errors"] = errors
        return json.dumps(payload, ensure_ascii=False)
    except Exception as e:
        return json.dumps({
            "type": "kline_chart_error",
            "error": "绘制 K 线图表失败",
            "detail": f"{type(e).__name__}: {str(e)[:240]}",
        }, ensure_ascii=False)


KLINE_TOOLS = [
    get_kline_chart
]
