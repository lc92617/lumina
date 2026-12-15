"""行业配置服务：封装 hypz 行业推荐，并基于 VSignals 找相关推荐标的。"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from typing import Any

from app.config import INDUSTRY_STRATEGY_URL


VSIGNAL_SCORE_FIELDS = {
    1: ("综合评分", "508400000000"),
    2: ("EPS成长评分", "501200000000"),
    3: ("收入回报评分", "501800000000"),
    4: ("技术分析评分", "503300000000"),
    5: ("资金持仓评分", "505900000000"),
    6: ("估值分析评分", "512400000000"),
}

_CACHE: dict[str, tuple[float, Any]] = {}


def _cached_value(key: str, ttl: int, loader):
    """简单内存缓存，避免报告切换时反复拉取行业配置页面。"""
    now = time.time()
    cached = _CACHE.get(key)
    if cached and now - cached[0] < ttl:
        return cached[1]
    value = loader()
    _CACHE[key] = (now, value)
    return value


def _num(value: Any, default: float | None = None) -> float | None:
    """转成数值，兼容 VSignals 表格单元格对象。"""
    if isinstance(value, dict):
        value = value.get("value") if "value" in value else value.get("v")
    if value in (None, "", "--"):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _metric(value: Any, digits: int = 1) -> str:
    """格式化数值，供前端卡片展示。"""
    number = _num(value)
    if number is None:
        return "--"
    return f"{number:.{digits}f}"


def _pct(value: float | None, digits: int = 1) -> str:
    """格式化百分比。"""
    if value is None:
        return "--"
    return f"{value:+.{digits}f}%"


def _money(value: Any) -> str:
    """格式化市值。"""
    number = _num(value)
    if number is None:
        return "--"
    if number >= 1e12:
        return f"{number / 1e12:.2f}万亿"
    if number >= 1e8:
        return f"{number / 1e8:.0f}亿"
    return f"{number / 1e4:.0f}万"


def _cell_value(cell: Any) -> Any:
    """提取 VSignals 表格单元格值。"""
    if isinstance(cell, dict):
        if "value" in cell:
            return cell.get("value")
        if "v" in cell:
            return cell.get("v")
        return cell.get("name")
    return cell


def _fetch_hypz_industry_rows() -> list[dict]:
    """从 hypz 页面脚本中提取 DATA 行业配置数据。"""
    req = urllib.request.Request(INDUSTRY_STRATEGY_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        html = resp.read().decode("utf-8")
    match = re.search(r"const DATA = (\[.*?\]);", html, re.DOTALL)
    if not match:
        raise ValueError("无法从行业配置页面提取 DATA 数据")
    data = json.loads(match.group(1))
    return data if isinstance(data, list) else []


def _allocation_total_score(row: dict) -> float:
    """复刻 hypz 推荐排序：战略分与战术分综合。"""
    return 0.55 * (_num(row.get("ss"), 0) or 0) / 5 + 0.45 * (_num(row.get("qs"), 0) or 0)


def _is_recommended_row(row: dict) -> bool:
    """复刻 hypz 推荐行业筛选条件。"""
    rating_ok = row.get("r") in ("超配", "中性偏积极")
    tactic_ok = row.get("qt") != "Q-"
    active_ok = (_num(row.get("at"), 0) or 0) >= -0.001 or (_num(row.get("fw"), 0) or 0) >= (_num(row.get("bw"), 0) or 0)
    base_ok = (_num(row.get("pros"), 0) or 0) >= 2.5 and (_num(row.get("val"), 0) or 0) >= 2.5
    investable_ok = (_num(row.get("bw"), 0) or 0) >= 0.05 and (_num(row.get("fw"), 0) or 0) >= 0.05
    return bool(rating_ok and tactic_ok and active_ok and base_ok and investable_ok)


def fetch_market_recommended_industries(limit: int = 8, refresh: bool = False) -> dict:
    from app.services.industry_allocation_live import fetch_allocation
    return fetch_allocation(limit, refresh)


def _legacy_fetch_market_recommended_industries(limit: int = 8) -> dict:
    """查询当前市场推荐行业。"""
    rows = _cached_value("hypz:industry_rows", 300, _fetch_hypz_industry_rows)
    recommended = [dict(row, total_score=_allocation_total_score(row)) for row in rows if _is_recommended_row(row)]
    if len(recommended) < 3:
        recommended = [
            dict(row, total_score=_allocation_total_score(row))
            for row in rows
            if row.get("r") in ("超配", "中性偏积极") and row.get("qt") != "Q-"
        ]
    recommended.sort(key=lambda x: x.get("total_score") or 0, reverse=True)
    items = []
    for row in recommended[:limit]:
        items.append({
            "name": row.get("n") or "",
            "rating": row.get("r") or "",
            "tactic": row.get("qt") or "",
            "strategy_score": _num(row.get("ss")),
            "tactic_score": _num(row.get("qs")),
            "total_score": round(row.get("total_score") or 0, 4),
            "prosperity": _num(row.get("pros")),
            "valuation": _num(row.get("val")),
            "base_weight": _num(row.get("bw")),
            "target_weight": _num(row.get("fw")),
            "active_weight": _num(row.get("at")),
            "opinion": row.get("op") or row.get("headline") or "",
            "headline": row.get("headline") or row.get("op") or "",
        })
    return {
        "source": INDUSTRY_STRATEGY_URL,
        "url": INDUSTRY_STRATEGY_URL,
        "total": len(rows),
        "recommended": items,
    }


def _sw_level1_code_map(client) -> dict[str, str]:
    """获取申万一级行业名称到代码映射。"""
    items = _cached_value("vsignals:sw_level1", 3600, client.get_sw_industry_level1_list)
    return {str(item.get("name") or ""): str(item.get("code") or "") for item in items if item.get("name") and item.get("code")}


def _ranking_candidates_by_sw(client, sw_code: str, page_size: int = 12) -> list[dict]:
    """按申万行业代码查询行业内评分靠前股票。"""
    payload = {
        "page": 1,
        "size": page_size,
        "sort": None,
        "indicators": ["180000001"],
        "category": 1,
        "stockTypes": [],
        "publicFundType": None,
        "sw": [sw_code],
        "styleIndex": None,
        "marketIndex": None,
        "sortField": VSIGNAL_SCORE_FIELDS[1][1],
        "positionCode": "",
        "tabType": "1",
    }
    rank_table = _cached_value(
        f"hypz:stock_ranking:{sw_code}:{page_size}",
        300,
        lambda: client.post("/inner_api/v1.0/stock/ranking", payload).get("data") or {},
    )
    columns = rank_table.get("columns") or []
    rows = rank_table.get("rows") or []
    values = rank_table.get("values") or []
    field_to_dim = {field: dim for dim, (_, field) in VSIGNAL_SCORE_FIELDS.items()}
    col_dim_by_idx = {
        idx: field_to_dim.get(str(col.get("id")))
        for idx, col in enumerate(columns)
        if isinstance(col, dict) and field_to_dim.get(str(col.get("id")))
    }
    candidates = []
    for row_idx, row in enumerate(rows):
        if not isinstance(row, dict) or not row.get("code"):
            continue
        row_values = values[row_idx] if row_idx < len(values) and isinstance(values[row_idx], list) else []
        scores = {}
        for col_idx, dim in col_dim_by_idx.items():
            if col_idx < len(row_values):
                scores[dim] = _num(_cell_value(row_values[col_idx]))
        candidates.append({
            "code": row.get("code"),
            "name": row.get("name") or row.get("code"),
            "scores": scores,
            "overall_rank": row_idx + 1,
        })
    return candidates


def _weighted_stock_score(candidate: dict) -> float:
    """综合股票评分，兼顾综合、技术、资金、估值和成长。"""
    scores = candidate.get("scores") or {}
    weights = {1: 0.30, 2: 0.15, 3: 0.10, 4: 0.20, 5: 0.15, 6: 0.10}
    return sum((scores.get(k) or 0) * w for k, w in weights.items())


def _marketdata(client, code: str) -> dict:
    """读取个股行情快照。"""
    data = _cached_value(
        f"hypz:marketdata:{code}",
        180,
        lambda: client.get_stock_marketdata(code).get("data") or {},
    )
    return data if isinstance(data, dict) else {}


def _target_upside_from_marketdata(md: dict) -> float | None:
    """根据目标价区间计算目标空间。"""
    price = _num(md.get("closingPrice"))
    low = _num(md.get("targetPriceLower"))
    high = _num(md.get("targetPriceUpper"))
    if price in (None, 0):
        return None
    target = (low + high) / 2 if low is not None and high is not None else high or low
    if target is None:
        return None
    return (target - price) / price


def build_market_allocation_targets(symbol: str, current_target_upside: float | None = None, limit: int = 5) -> tuple[list[dict], dict]:
    """根据 hypz 推荐行业生成调优标的（并发拉取提升性能）。"""
    from vsignals_client import VSignalsClient
    from concurrent.futures import ThreadPoolExecutor

    client = VSignalsClient()
    industry_view = fetch_market_recommended_industries(limit=8)
    code_map = _sw_level1_code_map(client)
    candidate_map: dict[str, dict] = {}

    recommended_industries = industry_view.get("recommended") or []
    valid_tasks = []
    for industry in recommended_industries:
        sw_code = code_map.get(industry.get("name") or "")
        if sw_code:
            valid_tasks.append((industry, sw_code))

    if valid_tasks:
        with ThreadPoolExecutor(max_workers=min(10, len(valid_tasks))) as pool:
            futures = {
                pool.submit(_ranking_candidates_by_sw, client, sw_code, page_size=10): (industry, sw_code)
                for industry, sw_code in valid_tasks
            }
            for fut in futures:
                industry, sw_code = futures[fut]
                try:
                    cands = fut.result() or []
                    for cand in cands:
                        code = cand.get("code")
                        if not code or code == symbol:
                            continue
                        item = candidate_map.setdefault(code, cand)
                        item["allocation_industry"] = industry
                        item["allocation_sw_code"] = sw_code
                except Exception as exc:
                    print(f"[MarketAllocation] ranking fetch error ({sw_code}): {exc}")

    ranked = sorted(
        candidate_map.values(),
        key=lambda x: (_weighted_stock_score(x) * 0.65 + (x.get("allocation_industry") or {}).get("total_score", 0) * 100 * 0.35),
        reverse=True,
    )

    rows = []
    target_cands = ranked[:min(10, len(ranked))]
    cand_md_map: dict[str, dict] = {}
    if target_cands:
        with ThreadPoolExecutor(max_workers=min(10, len(target_cands))) as pool:
            futures = {pool.submit(_marketdata, client, c["code"]): c["code"] for c in target_cands}
            for fut in futures:
                code = futures[fut]
                try:
                    cand_md_map[code] = fut.result() or {}
                except Exception as exc:
                    print(f"[MarketAllocation] marketdata fetch error ({code}): {exc}")
                    cand_md_map[code] = {}

    for cand in target_cands:
        md = cand_md_map.get(cand["code"]) or {}
        scores = cand.get("scores") or {}
        industry = cand.get("allocation_industry") or {}
        target_upside = _target_upside_from_marketdata(md)
        relative_upside = (
            target_upside - current_target_upside
            if target_upside is not None and current_target_upside is not None
            else None
        )
        rows.append({
            "name": cand.get("name"),
            "code": cand.get("code"),
            "industry": industry.get("name") or "--",
            "badge": industry.get("rating") or "行业推荐",
            "allocation_url": INDUSTRY_STRATEGY_URL,
            "allocation_reason": industry.get("opinion") or industry.get("headline") or "",
            "allocation_tactic": industry.get("tactic") or "",
            "allocation_score": industry.get("total_score"),
            "score": _metric(_weighted_stock_score(cand), 0),
            "tech_score": _metric(scores.get(4), 0),
            "pe": f"{_metric(md.get('ttm'))}x" if _num(md.get("ttm")) is not None else "--",
            "growth": f"EPS预测{_metric(md.get('epsForecast'), 2)} / EPS评分{_metric(scores.get(2), 0)}",
            "target_return": _pct(target_upside * 100 if target_upside is not None else None),
            "relative_return": _pct(relative_upside * 100 if relative_upside is not None else None),
            "fund_score": _metric(scores.get(5), 0),
            "valuation_score": _metric(scores.get(6), 0),
            "reason": (
                f"行业配置推荐「{industry.get('name')}」为{industry.get('rating')}、战术{industry.get('tactic')}；"
                f"{industry.get('opinion') or industry.get('headline') or '行业景气、估值和交易确认较优'}。"
                f"标的在该行业内综合评分{_metric(_weighted_stock_score(cand), 0)}、技术评分{_metric(scores.get(4), 0)}，用于替代原市场风格候选观察。"
            ),
            "allocation": industry,
        })
        if len(rows) >= limit:
            break

    return rows, {
        "source": "hypz_industry_allocation",
        "industry_view": industry_view,
        "matched_industry_count": len([x for x in industry_view.get("recommended") or [] if code_map.get(x.get("name") or "")]),
    }
