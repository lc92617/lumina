"""VSignals 集成 — 股票搜索 + 行情 + 风控服务"""
from __future__ import annotations
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

# 优先加载项目内客户端，避免服务器上的旧 Skill 覆盖当前版本。
PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_CLIENT = PROJECT_ROOT / "vsignals_client.py"
SKILL_DIR = Path.home() / ".workbuddy/skills/vsignals/scripts"
CLIENT_DIR = PROJECT_ROOT if LOCAL_CLIENT.exists() else SKILL_DIR

client_dir = str(CLIENT_DIR)
if client_dir in sys.path:
    sys.path.remove(client_dir)
sys.path.insert(0, client_dir)

from vsignals_client import VSignalsClient, get_market_quote_data
import config

MCP_QUERY_URL = config.VSIGNALS_MCP_QUERY_URL
SEARCH_TOOL_URL = config.VSIGNALS_SEARCH_TOOL_URL
_EASTMONEY_FACT_CACHE: dict[str, tuple[float, dict]] = {}
_EASTMONEY_FACT_CACHE_SECONDS = 60
_LATEST_CLOSE_CACHE: dict[str, tuple[float, dict]] = {}
_LATEST_CLOSE_CACHE_SECONDS = 300


def _sina_symbol(code: str) -> str:
    """把 A 股标准代码转换为新浪行情代码。"""
    raw = (code or "").strip().upper()
    if raw.endswith(".SZ"):
        return "sz" + raw.split(".")[0]
    if raw.endswith(".SH"):
        return "sh" + raw.split(".")[0]
    if raw.startswith(("SZ", "SH")):
        return raw.lower()
    return raw.lower()


def get_sina_realtime_quote(code: str) -> dict | None:
    """获取新浪实时行情，主要用于昨收、当前价、涨跌幅和行情时间。"""
    symbol = _sina_symbol(code)
    if not symbol:
        return None
    try:
        url = f"{config.SINA_QUOTE_URL}{urllib.parse.quote(symbol)}"
        req = urllib.request.Request(url, headers={"Referer": config.SINA_REFERER})
        raw = urllib.request.urlopen(req, timeout=8).read().decode("gbk", errors="ignore")
        match = re.search(r'var hq_str_\w+="([^"]*)";', raw)
        if not match:
            return None
        fields = match.group(1).split(",")
        if len(fields) < 32:
            return None
        prev_close = _safe_float(fields[2])
        price = _safe_float(fields[3])
        # 集合竞价前新浪常返回现价 0；不能让它覆盖上一交易日有效收盘价。
        if prev_close in (None, 0) or price is None or price <= 0:
            return None
        change = price - prev_close
        return {
            "code": code,
            "name": fields[0] or "",
            "open": _safe_float(fields[1]),
            "prev_close": prev_close,
            "price": round(price, 3),
            "high": _safe_float(fields[4]),
            "low": _safe_float(fields[5]),
            "volume": _safe_float(fields[8]),
            "amount": _safe_float(fields[9]),
            "change": round(change, 3),
            "change_pct": round(change / prev_close * 100, 2),
            "date": fields[30] or "",
            "time": fields[31] or "",
            "datetime": f"{fields[30]} {fields[31]}".strip(),
            "source": "新浪实时行情",
        }
    except Exception as e:
        print(f"[Sina] 获取实时行情失败: {e}")
        return None


def _safe_float(value):
    """宽松转换新浪/VSignals 数值字段。"""
    try:
        if value in (None, ""):
            return None
        return float(value)
    except Exception:
        return None


_new_search_client = None


def _get_search_client():
    """搜索专用客户端：项目内新版支持 API Key 登录，规避后台服务无账号密码的问题。"""
    global _new_search_client
    if _new_search_client is None:
        import importlib.util
        scripts_dir = Path(__file__).resolve().parents[2] / "vsignals" / ".agents" / "skills" / "vsignals" / "scripts"
        init_file = scripts_dir / "vsignals_client" / "__init__.py"
        spec = importlib.util.spec_from_file_location(
            "vsignals_client_v2", init_file, submodule_search_locations=[str(init_file.parent)]
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules["vsignals_client_v2"] = module
        spec.loader.exec_module(module)
        api_key = config.VSIGNALS_API_KEY.strip()
        client = module.VSignalsClient()
        if api_key:
            client.login_with_apikey(api_key=api_key)
        _new_search_client = client
    return _new_search_client


def search_stocks(keyword: str) -> list[dict]:
    """搜索股票，返回列表 [{code, name, type, typeName}]"""
    if not keyword or len(keyword.strip()) < 1:
        return []

    try:
        result = _get_search_client().global_search(keyword.strip())
        data = result.get("data", [])
        if not isinstance(data, list):
            return []
        # 只返回 A 股和港股
        return [
            {
                "code": item.get("code", ""),
                "name": item.get("name", ""),
                "type": item.get("type"),
                "type_name": item.get("typeName", ""),
            }
            for item in data
            if isinstance(item, dict) and item.get("type") in (11, 12)  # 11=A股 12=港股
        ]
    except Exception as e:
        print(f"[VSignals] 搜索失败: {e}")
        return []


def get_valuation_table(code: str) -> dict | None:
    """获取个股估值表数据"""
    client = VSignalsClient()
    try:
        res = client.post(
            "/inner_api/v1.0/stock/analysis_list/valuation/table",
            {"code": code, "unitKey": "table_valuation_hq_compare_value"}
        )
        if res.get("code") == 200 and res.get("data"):
            return res["data"]
        return None
    except Exception as e:
        print(f"[VSignals] 获取估值表失败: {e}")
        return None


def get_stock_info(code: str) -> dict | None:
    """获取单只股票信息，包含申万行业及估值指标 (PE, PB, 股息率等)"""
    client = VSignalsClient()
    try:
        security = client.resolve_security(code)
        name = security.get("name", "")
        secu_type = security.get("type")

        # 获取行业信息
        industry = ""
        try:
            ind = client.get_security_industry(code)
            industry = ind.get("level1", "") or ind.get("level2", "") or ""
        except Exception:
            pass

        info = {
            "code": code,
            "name": name,
            "type": secu_type,
            "type_name": security.get("typeName", ""),
            "industry": industry,
            "sector": industry,  # A股行业映射为 sector
            "trailingPE": None,
            "forwardPE": None,
            "priceToBook": None,
            "dividendYield": None,
            "revenueGrowth": None,
            "earningsGrowth": None,
            "returnOnEquity": None,
            "profitMargins": None,
            "grossMargins": None,
            "debtToEquity": None,
        }

        # 1. 尝试获取实时行情作为 PE 垫底
        try:
            quote = get_quote(code)
            if quote and quote.get("pe"):
                info["trailingPE"] = quote["pe"]
                info["forwardPE"] = quote["pe"]
        except Exception as e:
            print(f"[VSignals] get_stock_info 获取实时行情 PE 失败: {e}")

        # 2. 尝试获取估值表数据
        try:
            v_data = get_valuation_table(code)
            if v_data:
                rows = v_data.get("rows", [])
                values = v_data.get("values", [])
                
                # 遍历 rows，根据 metric name 匹配
                for r_idx, row in enumerate(rows):
                    name_str = row.get("name", "")
                    if not name_str or r_idx >= len(values):
                        continue
                    
                    val_cell = values[r_idx][0] if len(values[r_idx]) > 0 else {}
                    val_num = val_cell.get("value") if isinstance(val_cell, dict) else None
                    if val_num is not None:
                        try:
                            val_num = float(val_num)
                        except (ValueError, TypeError):
                            val_num = None
                        
                    if val_num is not None:
                        if "P/E" in name_str or "市盈率" in name_str:
                            info["trailingPE"] = val_num
                            info["forwardPE"] = val_num
                        elif "P/B" in name_str or "市净率" in name_str:
                            info["priceToBook"] = val_num
                        elif "股息率" in name_str:
                            info["dividendYield"] = val_num
                        elif "P/S" in name_str or "市销率" in name_str:
                            info["priceToSalesTrailing12Months"] = val_num
        except Exception as e:
            print(f"[VSignals] get_stock_info 解析估值表失败: {e}")

        return info
    except Exception as e:
        print(f"[VSignals] 获取股票信息失败: {e}")
        return None


def get_company_briefing(code: str) -> dict | None:
    """获取上市公司简介与工商注册基本信息"""
    client = VSignalsClient()
    try:
        res = client.get('/inner_api/v1.0/stock/briefing/info', {'code': code})
        if res.get("code") == 200 and res.get("data"):
            return res["data"]
        return None
    except Exception as e:
        print(f"[VSignals] 获取公司简介失败: {e}")
        return None


def get_wealth_rating(code: str) -> dict | None:
    """获取自选股雷达评分与财富评级数据"""
    client = VSignalsClient()
    try:
        from datetime import datetime
        # 获取当前时间并取当天 0 点的毫秒级时间戳
        today_ts = int(datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
        
        # 循环往前最多试 7 天，以防当天或周末没有完整计算出的数据
        for i in range(7):
            target_ts = today_ts - i * 24 * 3600 * 1000
            payload = {
                "page": 1,
                "size": 10,
                "sort": 1,
                "sortField": "600002000000",
                "positionCode": code,
                "date": target_ts,
                "type": 1,
                "sw": []
            }
            res = client.post("/inner_api/v1.0/wealth_stock/list", payload)
            if res.get("code") == 200:
                data = res.get("data", {})
                rows = data.get("rows", [])
                columns = data.get("columns", [])
                values = data.get("values", [])
                
                target_idx = -1
                for idx, r in enumerate(rows):
                    if r.get("code") == code:
                        target_idx = idx
                        break
                        
                if target_idx != -1 and target_idx < len(values):
                    row_vals = values[target_idx]
                    result = {}
                    for col_idx, col in enumerate(columns):
                        val = row_vals[col_idx]
                        if isinstance(val, dict):
                            result[col.get("name")] = val.get("name")
                        else:
                            result[col.get("name")] = val
                            
                    # 检查是否包含有效的非零综合评分
                    score = result.get("综合评分")
                    growth = result.get("成长因子")
                    quality = result.get("质量因子")
                    if score is not None and score != "0" and growth is not None and quality is not None:
                        return result
        return None
    except Exception as e:
        print(f"[VSignals] 获取财富评级失败: {e}")
        return None



def _eastmoney_secid(code: str) -> str:
    raw = (code or "").strip().upper()
    stock_code = raw.split(".")[0].removeprefix("SH").removeprefix("SZ")
    market = "1" if raw.endswith(".SH") or raw.startswith("SH") else "0"
    return f"{market}.{stock_code}"


def _fmt_money(value) -> str:
    number = _safe_float(value)
    if number is None:
        return "--"
    absolute = abs(number)
    if absolute >= 1e8:
        return f"{number / 1e8:.2f}亿"
    if absolute >= 1e4:
        return f"{number / 1e4:.2f}万"
    return f"{number:.0f}"


def get_eastmoney_market_facts(code: str) -> dict:
    """获取无需 LLM 的市值与资金流客观字段，多源降级避免单点反爬失效。"""
    cache_key = (code or "").strip().upper()
    cached = _EASTMONEY_FACT_CACHE.get(cache_key)
    now = time.monotonic()
    if cached and now - cached[0] < _EASTMONEY_FACT_CACHE_SECONDS:
        return dict(cached[1])

    secid = _eastmoney_secid(cache_key)
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Referer": config.EASTMONEY_REFERER,
    }
    facts = {}

    # 腾讯实时行情的 44/45 字段分别为流通/总市值（亿元），52 为 PE(TTM)。
    try:
        tencent_url = f"{config.TENCENT_QUOTE_URL}{urllib.parse.quote(_sina_symbol(cache_key))}"
        request = urllib.request.Request(
            tencent_url,
            headers={"User-Agent": "Mozilla/5.0", "Referer": config.TENCENT_STOCKAPP_REFERER},
        )
        raw = urllib.request.urlopen(request, timeout=4).read().decode("gbk", errors="ignore")
        match = re.search(r'="([^"]*)"', raw)
        columns = match.group(1).split("~") if match else []
        total_market_cap_yi = _safe_float(columns[45] if len(columns) > 45 else None)
        if total_market_cap_yi is not None and total_market_cap_yi > 0:
            market_cap_value = total_market_cap_yi * 1e8
            facts["market_cap_value"] = market_cap_value
            facts["market_cap"] = _fmt_cap(market_cap_value)
        pe_ttm = _safe_float(columns[52] if len(columns) > 52 else None)
        if pe_ttm is not None and pe_ttm > 0:
            facts["pe"] = round(pe_ttm, 1)
    except Exception as exc:
        print(f"[Tencent] 获取市值失败: {exc}")

    # 新浪资金流直接返回最近交易日主力净流入额，累计最近 20 条。
    try:
        flow_query = urllib.parse.urlencode({
            "page": 1,
            "num": 20,
            "sort": "opendate",
            "asc": 0,
            "daima": _sina_symbol(cache_key),
        })
        sina_flow_url = f"{config.SINA_MONEY_FLOW_URL}{flow_query}"
        request = urllib.request.Request(
            sina_flow_url,
            headers={"User-Agent": "Mozilla/5.0", "Referer": config.SINA_REFERER},
        )
        rows = json.loads(urllib.request.urlopen(request, timeout=4).read().decode("utf-8"))
        values = [_safe_float(item.get("netamount")) for item in rows if isinstance(item, dict)]
        values = [value for value in values if value is not None]
        if values:
            main_net_flow_20d = round(sum(values[:20]), 2)
            facts["main_net_flow_20d"] = main_net_flow_20d
            facts["main_net_flow_20d_text"] = _fmt_money(main_net_flow_20d)
    except Exception as exc:
        print(f"[Sina] 获取20日资金流失败: {exc}")

    # 东方财富只作为末级兜底；其公网接口偶尔会主动断开连接。
    if "market_cap" not in facts:
        try:
            quote_url = (
                config.EASTMONEY_QUOTE_URL
                + urllib.parse.urlencode({"secid": secid, "fields": "f57,f58,f116,f117,f162"})
            )
            request = urllib.request.Request(quote_url, headers=headers)
            payload = json.loads(urllib.request.urlopen(request, timeout=4).read().decode("utf-8"))
            data = payload.get("data") or {}
            market_cap_value = _safe_float(data.get("f116"))
            if market_cap_value is not None:
                facts["market_cap_value"] = market_cap_value
                facts["market_cap"] = _fmt_cap(market_cap_value)
            pe_ttm_raw = _safe_float(data.get("f162"))
            if pe_ttm_raw is not None and pe_ttm_raw > 0:
                facts["pe"] = round(pe_ttm_raw / 100, 1)
        except Exception as exc:
            print(f"[Eastmoney] 获取市值失败: {exc}")

    if "main_net_flow_20d" not in facts:
        try:
            flow_url = (
                config.EASTMONEY_FLOW_URL
                + urllib.parse.urlencode({
                    "lmt": 20,
                    "klt": 101,
                    "secid": secid,
                    "fields1": "f1,f2,f3,f7",
                    "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63",
                })
            )
            request = urllib.request.Request(flow_url, headers=headers)
            payload = json.loads(urllib.request.urlopen(request, timeout=4).read().decode("utf-8"))
            klines = (payload.get("data") or {}).get("klines") or []
            values = []
            for row in klines[-20:]:
                columns = str(row).split(",")
                value = _safe_float(columns[1] if len(columns) > 1 else None)
                if value is not None:
                    values.append(value)
            if values:
                main_net_flow_20d = round(sum(values), 2)
                facts["main_net_flow_20d"] = main_net_flow_20d
                facts["main_net_flow_20d_text"] = _fmt_money(main_net_flow_20d)
        except Exception as exc:
            print(f"[Eastmoney] 获取20日资金流失败: {exc}")

    if facts:
        _EASTMONEY_FACT_CACHE[cache_key] = (now, dict(facts))
    return facts


def _merge_market_fact_fallback(quote: dict | None, code: str) -> dict | None:
    facts = get_eastmoney_market_facts(code)
    if not quote and not facts:
        return None
    merged = dict(quote or {"code": code})
    if merged.get("market_cap") in (None, "", "--") and facts.get("market_cap"):
        merged["market_cap"] = facts["market_cap"]
        merged["market_cap_value"] = facts.get("market_cap_value")
    if merged.get("pe") in (None, "", "--") and facts.get("pe") is not None:
        merged["pe"] = facts["pe"]
    if facts.get("main_net_flow_20d") is not None:
        merged["main_net_flow_20d"] = facts["main_net_flow_20d"]
        merged["main_net_flow_20d_text"] = facts["main_net_flow_20d_text"]
    if _safe_float(merged.get("price")) in (None, 0):
        latest_close = _latest_trading_close(code)
        if latest_close:
            merged.update(latest_close)
    return merged


def _latest_trading_close(code: str) -> dict:
    """实时行情缺失时回退最近交易日K线收盘价。"""
    cache_key = (code or "").strip().upper()
    cached = _LATEST_CLOSE_CACHE.get(cache_key)
    now = time.monotonic()
    if cached and now - cached[0] < _LATEST_CLOSE_CACHE_SECONDS:
        return dict(cached[1])
    try:
        result = get_kline_data(cache_key, period="day", count=5)
        rows = result.get("chart_data") or []
        if not result.get("available") or not rows:
            return {}
        latest = rows[-1]
        previous = rows[-2] if len(rows) > 1 else None
        close = _safe_float(latest[2] if len(latest) > 2 else None)
        previous_close = _safe_float(previous[2] if previous and len(previous) > 2 else None)
        if close in (None, 0):
            return {}
        change = close - previous_close if previous_close not in (None, 0) else 0
        fallback = {
            "date": str(latest[0]),
            "time": "15:00:00",
            "datetime": f"{latest[0]} 15:00:00",
            "price": round(close, 3),
            "prev_close": previous_close,
            "change": round(change, 3),
            "change_pct": round(change / previous_close * 100, 2) if previous_close not in (None, 0) else 0,
            "open": _safe_float(latest[1] if len(latest) > 1 else None),
            "low": _safe_float(latest[3] if len(latest) > 3 else None),
            "high": _safe_float(latest[4] if len(latest) > 4 else None),
            "volume": _safe_float(latest[5] if len(latest) > 5 else None),
            "quote_source": "最近交易日收盘价",
            "is_previous_close": True,
        }
        _LATEST_CLOSE_CACHE[cache_key] = (now, dict(fallback))
        return fallback
    except Exception as exc:
        print(f"[VSignals] 最近交易日收盘价兜底失败: {exc}")
        return {}


def get_quote(code: str) -> dict | None:
    """获取行情：VSignals 提供估值字段，新浪覆盖实时价格字段。"""
    client = VSignalsClient()
    sina_quote = get_sina_realtime_quote(code)
    try:
        result = get_market_quote_data(client, code)
        if not result.get("available"):
            return _merge_market_fact_fallback(sina_quote, code)
        q = result.get("quote", {})
        quote = {
            "code": q.get("code", code),
            "name": q.get("name", ""),
            "date": __import__('datetime').datetime.fromtimestamp(q.get("date", 0)/1000).strftime('%Y-%m-%d') if q.get("date") else "",
            "price": q.get("closingPrice"),
            "prev_close": q.get("previousClosingPrice"),
            "change": q.get("priceChange"),
            "change_pct": round(float(q.get("fluctuationRange", 0)) * 100, 2) if q.get("fluctuationRange") else 0,
            "pe": round(float(q.get("ttm")), 1) if q.get("ttm") else None,
            "market_cap": _fmt_cap(q.get("totalMarketValue")),
            "volume": q.get("volume"),
            "turnover_rate": round(float(q.get("turnoverRate", 0)) * 100, 2) if q.get("turnoverRate") else None,
            "target_low": q.get("targetPriceLower"),
            "target_high": q.get("targetPriceUpper"),
        }
        if sina_quote:
            # 新浪字段更新频率更高，只覆盖与实时行情直接相关的字段。
            quote.update({
                "name": sina_quote.get("name") or quote.get("name"),
                "date": sina_quote.get("date") or quote.get("date"),
                "time": sina_quote.get("time"),
                "datetime": sina_quote.get("datetime"),
                "price": sina_quote.get("price"),
                "prev_close": sina_quote.get("prev_close"),
                "change": sina_quote.get("change"),
                "change_pct": sina_quote.get("change_pct"),
                "open": sina_quote.get("open"),
                "high": sina_quote.get("high"),
                "low": sina_quote.get("low"),
                "volume": sina_quote.get("volume") or quote.get("volume"),
                "amount": sina_quote.get("amount"),
                "quote_source": sina_quote.get("source"),
            })
        else:
            quote["quote_source"] = "VSignals行情"
        return _merge_market_fact_fallback(quote, code)
    except Exception as e:
        print(f"[VSignals] 获取行情失败: {e}")
        return _merge_market_fact_fallback(sina_quote, code)


def _fmt_cap(cap) -> str:
    """格式化市值"""
    if not cap:
        return "--"
    cap = float(cap)
    if cap >= 1e12:
        return f"{cap/1e12:.2f}万亿"
    elif cap >= 1e8:
        return f"{cap/1e8:.0f}亿"
    else:
        return f"{cap/1e4:.0f}万"


# ═══════════════════════════════════════════
# K 线数据 — 技术分析引擎
# ═══════════════════════════════════════════

def get_kline_data(code: str, period: str = "day", count: int = 250) -> dict:
    """
    获取个股/指数 K 线数据用于技术分析。
    返回: {dates, opens, highs, lows, closes, volumes, chart_data}
    chart_data 格式: [[date, open, close, low, high, volume], ...] (ECharts candlestick 格式)
    """
    client = VSignalsClient()
    try:
        cycle_map = {"day": "DayLine", "week": "WeekLine", "month": "MonthLine"}
        cycle = cycle_map.get(period, "DayLine")
        date_range = f"{count}D" if period == "day" else f"{max(count, 100)}D"

        # 尝试获取股票行情
        result = client.get_stock_price_history(code, cycle=cycle, date_range=date_range)
        data = result.get("data", {})
        rows = data.get("rows", [])
        values = data.get("values", [])
        
        # 如果获取不到，尝试作为指数获取
        if not rows or not values:
            result = client.get_index_price_history(code, cycle=cycle, date_range=date_range)
            data = result.get("data", {})
            rows = data.get("rows", [])
            values = data.get("values", [])

        if not rows or not values:
            return {"available": False, "chart_data": [], "dates": [], "opens": [], "highs": [], "lows": [], "closes": [], "volumes": []}

        records = []
        for idx, row_values in enumerate(values):
            if not isinstance(row_values, list) or not row_values:
                continue
            kline = row_values[0]
            if not isinstance(kline, list) or len(kline) < 5:
                continue
            date_str = str(rows[idx])[:10] if idx < len(rows) else ""
            high = float(kline[0]) if kline[0] is not None else 0
            low = float(kline[1]) if kline[1] is not None else 0
            open_p = float(kline[2]) if kline[2] is not None else 0
            close = float(kline[3]) if kline[3] is not None else 0
            vol = float(kline[4]) if len(kline) > 4 and kline[4] is not None else 0
            if all(v == 0 for v in [open_p, close, high, low]):
                continue
            records.append({
                "date": date_str,
                "open": open_p,
                "close": close,
                "high": high,
                "low": low,
                "volume": vol,
            })

        if not records:
            return {"available": False, "chart_data": [], "dates": [], "opens": [], "highs": [], "lows": [], "closes": [], "volumes": []}

        if period == "day":
            records = _merge_sina_realtime_kline(code, records)

        # 输出两种格式
        chart_data = [[r["date"], r["open"], r["close"], r["low"], r["high"], r["volume"]] for r in records]
        return {
            "available": True,
            "chart_data": chart_data,
            "dates": [r["date"] for r in records],
            "opens": [r["open"] for r in records],
            "highs": [r["high"] for r in records],
            "lows": [r["low"] for r in records],
            "closes": [r["close"] for r in records],
            "volumes": [r["volume"] for r in records],
            "count": len(records),
        }
    except Exception as e:
        print(f"[VSignals] K线获取失败: {e}")
        return {"available": False, "chart_data": [], "dates": [], "opens": [], "highs": [], "lows": [], "closes": [], "volumes": []}


def _merge_sina_realtime_kline(code: str, records: list[dict]) -> list[dict]:
    """用新浪实时行情修正日 K 最后一根，保证技术判断使用当前交易日价格。"""
    quote = get_sina_realtime_quote(code)
    if not quote or not quote.get("date") or quote.get("price") is None:
        return records
    date = str(quote.get("date"))
    price = float(quote["price"])
    open_p = float(quote.get("open") or price)
    high = max(_safe_float(quote.get("high")) or price, price, open_p)
    low = min(_safe_float(quote.get("low")) or price, price, open_p)
    volume = _safe_float(quote.get("volume")) or 0
    if records and str(records[-1].get("date")) == date:
        latest = dict(records[-1])
        latest["open"] = open_p or latest.get("open") or price
        latest["close"] = price
        latest["high"] = max(_safe_float(latest.get("high")) or high, high, price)
        latest["low"] = min(_safe_float(latest.get("low")) or low, low, price)
        latest["volume"] = volume or latest.get("volume") or 0
        return records[:-1] + [latest]
    return records + [{
        "date": date,
        "open": open_p,
        "close": price,
        "high": high,
        "low": low,
        "volume": volume,
    }]


# ═══════════════════════════════════════════
# 首席风控官 — 三大数据源
# ═══════════════════════════════════════════

def recent_risk_perspectives(perspectives: list, year: int | None = None) -> list:
    """只保留上一年度年报和本年度已披露报告，不把历史告警视为当前风险。"""
    import re
    year = year or __import__('datetime').datetime.now().year
    result = []
    for perspective in perspectives:
        details = []
        for item in perspective.get("details") or []:
            period = str(item.get("year") or item.get("date") or "").strip().upper()
            match = re.search(r"20\d{2}", period)
            if match:
                report_year = int(match.group())
            else:
                match = re.search(r"(?:[1-4][HQ]|[HQ][1-4])(\d{2})", period)
                report_year = 2000 + int(match.group(1)) if match else None
            previous_annual = period in {str(year - 1), f"{year-1}年", f"{year-1}年报", f"{year-1}-12-31", f"{year-1}12-31"}
            if report_year == year or (report_year == year - 1 and previous_annual):
                details.append(dict(item))
        if details:
            result.append({**perspective, "details": details})
    return result


def get_financial_risk(code: str) -> dict:
    """VSignals 财务风险扫描"""
    client = VSignalsClient()
    try:
        result = client.get_financial_risk_scan(code)
        if result.get("code") != 200:
            return {"score": 50, "label": "无数据", "items": [], "perspectives": []}

        data = result.get("data", {})
        overview = data.get("overview", {})
        perspectives = recent_risk_perspectives(data.get("perspective", []))

        # 统计风险等级分布
        total_risk = 0
        risk_count = 0
        items = []
        for p in perspectives:
            name = p.get("name", "未知风险")
            details = p.get("details", [])
            for d in details:
                level = d.get("level", 3)
                year = d.get("year", "")
                desc = d.get("description", "")[:120]
                risk_count += 1
                total_risk += level
                emoji = "🔴" if level >= 4 else "🟡" if level >= 3 else "🟢"
                items.append(f"{emoji} [{year}] {name}: {desc}...")

        # 评分：风险等级越高分越低
        if risk_count > 0:
            avg_level = total_risk / risk_count
            score = max(10, 90 - avg_level * 10)
        else:
            score = 75

        label = "🟢 财务健康" if score >= 70 else "🟡 需关注" if score >= 45 else "🔴 风险较高"
        return {"score": round(score, 1), "label": label, "items": items[:10], "risk_count": risk_count, "perspectives": perspectives}
    except Exception as e:
        print(f"[VSignals] 财务扫描失败: {e}")
        return {"score": 50, "label": "无数据", "items": [], "risk_count": 0}


def get_opinion_events(code: str, name: str = "") -> dict:
    """VSignals 重大公告/财务报告"""
    client = VSignalsClient()
    try:
        # 使用官方公告作为核心风险来源
        result = client.get_company_announcements(code, page_size=10)
        data = result.get("data", {})
        values = data.get("values", [])
        
        items = []
        negative = 0
        for row in values[:10]:
            # row 格式: [日期, 类型, {title, url}, 发布时间]
            if not isinstance(row, list) or len(row) < 3:
                continue
            date = row[0]
            info = row[2]
            title = info.get("title", "") if isinstance(info, dict) else str(info)
            url = info.get("url", "") if isinstance(info, dict) else ""
            
            # 风险关键词判断
            is_risk = any(k in title for k in ["减持", "违规", "立案", "处罚", "诉讼", "警示", "亏损", "下调"])
            emoji = "⚠" if is_risk else "📋"
            if is_risk:
                negative += 1
            
            # 链接在新窗口打开，样式保持继承
            item_text = f"{emoji} [{date}] {title[:80]}"
            if url:
                item_text = f'<a href="{url}" target="_blank" style="color:inherit;text-decoration:none;display:block;">{item_text}</a>'
            items.append(item_text)

        if not items:
            items.append("✅ 近期无重大公告记录")

        score = max(20, 70 - negative * 10)
        label = "🟢 状态稳健" if score >= 60 else "🟡 需关注公告" if score >= 40 else "🔴 风险预警"
        return {"score": round(score, 1), "label": label, "items": items, "negative_count": negative}
    except Exception as e:
        print(f"[VSignals] 公告获取失败: {e}")
        return {"score": 50, "label": "无数据", "items": ["⚠ 数据获取异常"], "negative_count": 0}


def get_stock_news(code: str) -> dict:
    """获取个股舆情新闻 (VSignals 内部接口)"""
    client = VSignalsClient()
    try:
        # 使用用户提供的内部 API 路径
        path = "/inner_api/v1.0/ai_abnormal_stock/event_list"
        payload = {"code": code, "page": 1, "pageSize": 10}
        result = client.post(path, payload=payload)
        
        if result.get("code") != 200:
            return {"score": 50, "items": []}
            
        datas = result.get("data", {}).get("datas", [])
        items = []
        for d in datas:
            title = d.get("title", "")
            date_ts = d.get("date")
            date_str = ""
            if date_ts:
                # 转换毫秒时间戳
                from datetime import datetime
                date_str = datetime.fromtimestamp(date_ts/1000).strftime('%Y-%m-%d')
            
            link = d.get("link", "")
            source = d.get("source", "")
            
            item_text = f"📰 [{date_str}] {title}"
            if source:
                item_text += f" ({source})"
            
            if link:
                item_text = f'<a href="{link}" target="_blank" style="color:inherit;text-decoration:none;">{item_text}</a>'
            items.append(item_text)
            
        # 简单情绪打分 (这里可以根据 datas 中的字段进一步优化)
        score = 65 if len(items) > 0 else 50
        return {"score": score, "items": items}
    except Exception as e:
        print(f"[VSignals] 个股新闻获取失败: {e}")
        return {"score": 50, "items": []}


def search_news(query: str) -> dict:
    """VSignals search-tool 舆情搜索（行业动态）"""
    try:
        req = urllib.request.Request(
            SEARCH_TOOL_URL,
            data=json.dumps({"query": query}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        if not data.get("success"):
            return {"score": 50, "label": "无数据", "items": []}

        # 解析 Markdown 表格
        table_text = data.get("data", "")
        lines = [r.strip() for r in table_text.split("\n") if r.strip().startswith("|")]
        
        items = []
        for row in lines:
            # 改进过滤逻辑：跳过表头和分隔线 (|--|--|)
            if "日期" in row or "|-" in row or "|--" in row:
                continue
            
            cols = [c.strip() for c in row.split("|")]
            # 过滤掉首尾的空列
            cols = [c for idx, c in enumerate(cols) if idx != 0 and idx != len(cols)-1]
            
            if len(cols) >= 2 and len(cols[0]) > 2: # 确保日期列不是 "--"
                date = cols[0]
                title = cols[1][:100]
                # 溯源地址通常在最后一列
                url = cols[-1] if len(cols) >= 5 and cols[-1].startswith("http") else ""
                
                item_text = f"📰 [{date}] {title}"
                if url:
                    item_text = f'<a href="{url}" target="_blank" style="color:inherit;text-decoration:none;display:block;">{item_text}</a>'
                items.append(item_text)

        if not items:
            items.append("📭 未找到相关新闻")

        # 基于新闻数量和关键词做简单情绪判断
        full_text = " ".join(items).lower()
        pos_words = ["利好", "增长", "突破", "合作", "签署", "上升", "盈利", "增持"]
        neg_words = ["下跌", "风险", "调查", "处罚", "违规", "减持", "亏损", "危机", "诉讼"]
        pos_cnt = sum(1 for w in pos_words if w in full_text)
        neg_cnt = sum(1 for w in neg_words if w in full_text)

        if neg_cnt > pos_cnt + 1:
            score, label = 35, "🔴 负面情绪"
        elif pos_cnt > neg_cnt + 1:
            score, label = 72, "🟢 正面情绪"
        else:
            score, label = 55, "🟡 中性"

        return {"score": score, "label": label, "items": items[:8], "total": len(items)}
    except Exception as e:
        print(f"[VSignals] 舆情搜索失败: {e}")
        return {"score": 50, "label": "无数据", "items": []}


def query_vsignals_mcp(query_text: str) -> dict:
    """VSignals mcp_query 查询自然语言接口"""
    client = VSignalsClient()
    try:
        # 直接调用 client.post，底层会自动附加 Token 并处理 401 重试
        res = client.post('/dataapi/ai_skill_api/gildata/mcp_query', payload={"query": query_text})
        return res
    except Exception as e:
        print(f"[VSignals] MCP Query 失败: {e}")
        return {}


def get_eastmoney_company_info(code: str) -> dict | None:
    """从东方财富获取公司简介、主营业务和概念"""
    try:
        # code 可能是 688580.SH，提取 688580
        symbol_code = code.split('.')[0] if '.' in code else code
        url = f"{config.EASTMONEY_COMPANY_SEARCH_URL}?st=CHANGE_PERCENT&sr=-1&ps=20&p=1&keyWord={symbol_code}&mainPoint=ALL"
        req = urllib.request.Request(
            url,
            headers={
                'Accept': 'application/json',
                'User-Agent': 'Mozilla/5.0'
            }
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        
        if data.get("code") == 0 and data.get("result"):
            company_list = data["result"].get("companyInfo", [])
            for info in company_list:
                if info.get("securityCode") == symbol_code:
                    return {
                        "securityCode": info.get("securityCode", ""),
                        "securityName": info.get("securityName", "") or info.get("shortName", ""),
                        "concepts": info.get("bk", "").split(",") if info.get("bk") else [],
                        "businessScope": info.get("businessScope", ""),
                        "introduction": info.get("companyProfile", "")
                    }
        return None
    except Exception as e:
        print(f"[Eastmoney] 获取公司信息失败: {e}")
        return None


def get_stock_concepts(code: str, limit: int = 12) -> list[str]:
    """获取个股概念题材，只返回概念分组，不混入申万行业。"""
    try:
        symbol_code = code.split(".")[0] if "." in code else code
        params = {
            "stock": json.dumps({"market": "ab", "type": "stock", "code": symbol_code}, ensure_ascii=False),
            "finClientType": "pc",
        }
        url = config.BAIDU_RELATED_BLOCK_URL + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Mozilla/5.0",
            },
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if str(data.get("ResultCode")) != "0":
            return []
        groups = (data.get("Result") or {}).get(symbol_code) or []
        concepts: list[str] = []
        for group in groups:
            if group.get("name") != "概念":
                continue
            for item in group.get("list") or []:
                name = str(item.get("name") or "").strip()
                if name and name not in concepts:
                    concepts.append(name)
                if len(concepts) >= limit:
                    return concepts
        return concepts
    except Exception as e:
        print(f"[Baidu] 获取概念题材失败: {e}")
        return []
