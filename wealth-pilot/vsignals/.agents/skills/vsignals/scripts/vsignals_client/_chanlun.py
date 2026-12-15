# -*- coding: utf-8 -*-
from __future__ import annotations

"""缠论技术分析解析引擎 —— K线记录构建、笔/线段/中枢解析、多周期信号解读，全部为纯模块级函数。"""

from typing import Any, Optional
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import ssl
import re
from ._base import CYCLE_LABELS
# _to_float, get_cycle_label, _build_security_meta, _build_quote_from_history defined here

def _to_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None



def get_cycle_label(cycle: str) -> str:
    return CYCLE_LABELS.get(cycle, cycle)



def _build_security_meta(security: dict[str, Any], keyword: str) -> dict[str, Any]:
    return {
        "code": security.get("code") or keyword,
        "name": security.get("name"),
        "type": security.get("type"),
        "type_name": security.get("typeName"),
    }



def _build_quote_from_history(records: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not records:
        return None
    latest = records[-1]
    previous = records[-2] if len(records) > 1 else None
    close = _to_float(latest.get("close"))
    previous_close = _to_float(previous.get("close")) if previous else None
    price_change = None
    fluctuation_range = None
    if close is not None and previous_close is not None:
        price_change = close - previous_close
        if previous_close:
            fluctuation_range = price_change / previous_close
    return {
        "date": latest.get("date"),
        "open": _to_float(latest.get("open")),
        "high": _to_float(latest.get("high")),
        "low": _to_float(latest.get("low")),
        "close": close,
        "previous_close": previous_close,
        "price_change": price_change,
        "fluctuation_range": fluctuation_range,
        "volume": _to_float(latest.get("volume")),
    }



def _record_at(records: list[dict[str, Any]], index: int) -> Optional[dict[str, Any]]:
    if 0 <= index < len(records):
        return dict(records[index])
    return None



def _parse_note_text(note: Any) -> str:
    text = str(note or "").strip()
    match = re.search(r"\{(.+?)\}", text)
    return match.group(1) if match else text



def _build_chan_kline_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    rows = data.get("rows")
    values = data.get("values")
    columns = data.get("columns")
    if not isinstance(rows, list) or not isinstance(values, list):
        return []
    indicator_names: list[str] = []
    if isinstance(columns, list):
        for column in columns[2:]:
            if isinstance(column, dict):
                indicator_names.append(str(column.get("type") or column.get("name") or "indicator"))
            else:
                indicator_names.append("indicator")
    records: list[dict[str, Any]] = []
    count = min(len(rows), len(values))
    for index in range(count):
        row_values = values[index]
        if not isinstance(row_values, list) or not row_values:
            continue
        kline = row_values[0]
        if not isinstance(kline, list) or len(kline) < 4:
            continue
        record = {
            "index": index,
            "date": str(rows[index]),
            "high": _to_float(kline[0]),
            "low": _to_float(kline[1]),
            "open": _to_float(kline[2]),
            "close": _to_float(kline[3]),
            "volume": _to_float(row_values[1]) if len(row_values) > 1 else None,
            "indicators": {},
        }
        for indicator_index, indicator_name in enumerate(indicator_names, start=2):
            if indicator_index >= len(row_values):
                break
            record["indicators"][indicator_name] = _to_float(row_values[indicator_index])
        records.append(record)
    return records



def _parse_chan_signal(signal_code: str) -> dict[str, Any]:
    match = re.fullmatch(r"([bs])(\d(?:,\d)*)([a-z]*)", signal_code)
    if not match:
        return {
            "signal_code": signal_code,
            "signal_side": None,
            "signal_classes": [],
            "signal_label": signal_code,
            "signal_type_label": signal_code,
            "signal_variant": "",
        }
    side_code, class_part, variant = match.groups()
    classes = [int(item) for item in class_part.split(",") if item.isdigit()]
    numerals = {1: "一", 2: "二", 3: "三"}
    side_label = "买" if side_code == "b" else "卖"
    short_class_label = "".join(numerals.get(item, str(item)) for item in classes)
    short_label = f"{short_class_label}{side_label}" if short_class_label else side_label
    if classes == [1] and variant == "p":
        type_label = f"盘整背驰一类{side_label}点"
    elif classes == [2] and variant == "s":
        type_label = f"类二{side_label}点"
    elif classes == [3] and variant == "a":
        type_label = f"后置三类{side_label}点"
    elif classes == [3] and variant == "b":
        type_label = f"前置三类{side_label}点"
    elif classes == [2, 3] and variant == "b":
        type_label = f"二类+前置三类{side_label}点"
    elif short_class_label:
        type_label = f"{short_class_label}类{side_label}点"
    else:
        type_label = short_label
    variant_labels = {
        "p": "盘整背驰",
        "s": "类二",
        "a": "后置",
        "b": "前置",
    }
    return {
        "signal_code": signal_code,
        "signal_side": "buy" if side_code == "b" else "sell",
        "signal_classes": classes,
        "signal_label": short_label,
        "signal_type_label": type_label,
        "signal_variant": variant,
        "signal_variant_label": variant_labels.get(variant, ""),
    }



def _map_point_patterns(points: list[Any], records: list[dict[str, Any]], *, include_signal: bool = False) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in points or []:
        if not isinstance(item, list) or len(item) < 2:
            continue
        point_index = int(item[0])
        record = _record_at(records, point_index)
        point = {
            "index": point_index,
            "date": records[point_index]["date"] if 0 <= point_index < len(records) else None,
            "value": _to_float(item[1]),
            "record": record,
        }
        if include_signal and len(item) > 2:
            point.update(_parse_chan_signal(str(item[2])))
        result.append(point)
    for index, point in enumerate(result):
        previous_value = result[index - 1]["value"] if index > 0 else None
        next_value = result[index + 1]["value"] if index + 1 < len(result) else None
        point["previous_value"] = previous_value
        point["next_value"] = next_value
        if previous_value is not None and next_value is not None and point["value"] is not None:
            if point["value"] >= previous_value and point["value"] >= next_value:
                point["extreme_type"] = "top"
            elif point["value"] <= previous_value and point["value"] <= next_value:
                point["extreme_type"] = "bottom"
            else:
                point["extreme_type"] = "unknown"
        else:
            point["extreme_type"] = None
    return result



def _map_center_patterns(centers: list[Any], records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in centers or []:
        if not isinstance(item, list) or len(item) < 4:
            continue
        start_index = int(item[0])
        end_index = int(item[1])
        result.append(
            {
                "start_index": start_index,
                "end_index": end_index,
                "start_date": records[start_index]["date"] if 0 <= start_index < len(records) else None,
                "end_date": records[end_index]["date"] if 0 <= end_index < len(records) else None,
                "low": _to_float(item[2]),
                "high": _to_float(item[3]),
                "start_record": _record_at(records, start_index),
                "end_record": _record_at(records, end_index),
                "span": end_index - start_index + 1 if end_index >= start_index else None,
                "mid": (_to_float(item[2]) + _to_float(item[3])) / 2 if _to_float(item[2]) is not None and _to_float(item[3]) is not None else None,
                "height": _to_float(item[3]) - _to_float(item[2]) if _to_float(item[2]) is not None and _to_float(item[3]) is not None else None,
            }
        )
    return result



def _last_item(items: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    return dict(items[-1]) if items else None



def _safe_date_key(value: Any) -> str:
    return str(value or "")



def _signal_rank(signal: Optional[dict[str, Any]]) -> tuple[int, str]:
    if not isinstance(signal, dict):
        return (-1, "")
    index = signal.get("index")
    return (int(index) if isinstance(index, int) else -1, _safe_date_key(signal.get("date")))



def _pick_latest_signal(summary: dict[str, Any]) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    latest_buy = summary.get("latest_buy_point") if isinstance(summary, dict) else None
    latest_sell = summary.get("latest_sell_point") if isinstance(summary, dict) else None
    if _signal_rank(latest_buy) >= _signal_rank(latest_sell):
        return (latest_buy, "buy") if isinstance(latest_buy, dict) else (latest_sell, "sell") if isinstance(latest_sell, dict) else (None, None)
    return (latest_sell, "sell") if isinstance(latest_sell, dict) else (latest_buy, "buy") if isinstance(latest_buy, dict) else (None, None)



def _find_latest_center(summary: dict[str, Any]) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    segment_center = summary.get("latest_segment_center") if isinstance(summary, dict) else None
    fenbi_center = summary.get("latest_fenbi_center") if isinstance(summary, dict) else None
    if isinstance(segment_center, dict):
        return segment_center, "segment_center"
    if isinstance(fenbi_center, dict):
        return fenbi_center, "fenbi_center"
    return None, None



def _center_position(latest_close: Optional[float], center: Optional[dict[str, Any]], center_type: Optional[str]) -> dict[str, Any]:
    if latest_close is None:
        return {
            "reference_type": center_type,
            "status": "unknown",
            "status_label": "缺少最新价格，无法判断中枢位置",
            "reference_center": center,
        }
    if not isinstance(center, dict):
        return {
            "reference_type": center_type,
            "status": "no_center",
            "status_label": "无最近中枢可参考",
            "reference_center": None,
        }
    low = _to_float(center.get("low"))
    high = _to_float(center.get("high"))
    if low is None or high is None:
        return {
            "reference_type": center_type,
            "status": "unknown",
            "status_label": "中枢边界不完整，无法判断位置",
            "reference_center": center,
        }
    if latest_close > high:
        status = "above"
        label = "价格位于最近中枢上沿之上，强于中枢震荡区"
    elif latest_close < low:
        status = "below"
        label = "价格位于最近中枢下沿之下，弱于中枢震荡区"
    else:
        status = "inside"
        label = "价格仍在最近中枢区间内，方向未完全展开"
    return {
        "reference_type": center_type,
        "status": status,
        "status_label": label,
        "reference_center": center,
    }



def _signal_sentence(latest_signal: Optional[dict[str, Any]]) -> str:
    if not isinstance(latest_signal, dict):
        return "最近未识别到明确买卖点，当前以段和中枢结构为主。"
    signal_type_label = str(latest_signal.get("signal_type_label") or latest_signal.get("signal_label") or "买卖点")
    signal_date = str(latest_signal.get("date") or "")
    signal_value = latest_signal.get("value")
    return f"最近信号为{signal_date}出现的{signal_type_label}，对应点位约{signal_value}。"



def _segment_sentence(latest_segment: Optional[dict[str, Any]], latest_fenbi: Optional[dict[str, Any]]) -> str:
    parts: list[str] = []
    if isinstance(latest_segment, dict):
        parts.append(f"最近一段拐点在{latest_segment.get('date')}，段位点约{latest_segment.get('value')}。")
    if isinstance(latest_fenbi, dict):
        parts.append(f"最近一笔拐点在{latest_fenbi.get('date')}，笔位点约{latest_fenbi.get('value')}。")
    if parts:
        return " ".join(parts)
    return "当前无足够的分笔或段结构可供判断。"



def _indicator_sentence(latest_record: Optional[dict[str, Any]]) -> str:
    if not isinstance(latest_record, dict):
        return "缺少最新K线，无法补充指标状态。"
    close = latest_record.get("close")
    date = latest_record.get("date")
    return f"最新K线为{date}，收盘约{close}。"



def _cycle_bias_and_state(summary: dict[str, Any], center_position: dict[str, Any]) -> tuple[str, str, str]:
    latest_signal, signal_side = _pick_latest_signal(summary)
    signal_label = str(latest_signal.get("signal_type_label") or latest_signal.get("signal_label") or "") if isinstance(latest_signal, dict) else ""
    center_status = str(center_position.get("status") or "")
    if signal_side == "buy":
        if center_status == "above":
            return "bullish", "买点后延续偏强", f"最近出现{signal_label}，且价格位于最近中枢上方，结构上偏强。"
        if center_status == "inside":
            return "neutral_bullish", "买点后中枢内修复", f"最近出现{signal_label}，价格仍在最近中枢内，结构处于修复确认阶段。"
        return "neutral_bullish", "买点后修复观察", f"最近出现{signal_label}，结构处于修复观察阶段。"
    if signal_side == "sell":
        if center_status == "below":
            return "bearish", "卖点后回撤承压", f"最近出现{signal_label}，且价格回到最近中枢下方，结构上偏弱。"
        if center_status == "inside":
            return "neutral_bearish", "卖点后中枢震荡", f"最近出现{signal_label}，价格仍在最近中枢内，短期进入震荡消化阶段。"
        return "neutral_bearish", "卖点后压力观察", f"最近出现{signal_label}，当前仍需观察卖点后的结构压力。"
    if center_status == "above":
        return "neutral_bullish", "中枢上方运行", "当前未见明确新买卖点，价格位于最近中枢上方，结构略偏强。"
    if center_status == "below":
        return "neutral_bearish", "中枢下方运行", "当前未见明确新买卖点，价格位于最近中枢下方，结构略偏弱。"
    if center_status == "inside":
        return "neutral", "中枢震荡中", "当前未见明确新买卖点，价格仍在最近中枢区间内震荡。"
    return "insufficient", "结构依据不足", "当前缺少足够的买卖点或中枢信息，暂不宜给出明确结构倾向。"



def _build_cycle_interpretation(cycle: str, chanlun: dict[str, Any]) -> dict[str, Any]:
    summary = chanlun.get("summary") if isinstance(chanlun, dict) else {}
    latest_record = summary.get("latest_record") if isinstance(summary, dict) else None
    latest_close = _to_float(latest_record.get("close")) if isinstance(latest_record, dict) else None
    latest_signal, signal_side = _pick_latest_signal(summary if isinstance(summary, dict) else {})
    center, center_type = _find_latest_center(summary if isinstance(summary, dict) else {})
    center_position = _center_position(latest_close, center, center_type)
    bias, trend_state, basis_sentence = _cycle_bias_and_state(summary if isinstance(summary, dict) else {}, center_position)
    structure_basis = {
        "latest_signal": latest_signal,
        "latest_signal_side": signal_side,
        "latest_segment": summary.get("latest_segment") if isinstance(summary, dict) else None,
        "latest_fenbi": summary.get("latest_fenbi") if isinstance(summary, dict) else None,
        "latest_segment_center": summary.get("latest_segment_center") if isinstance(summary, dict) else None,
        "latest_fenbi_center": summary.get("latest_fenbi_center") if isinstance(summary, dict) else None,
        "latest_record": latest_record,
    }
    narrative = " ".join(
        [
            basis_sentence,
            center_position["status_label"],
            _signal_sentence(latest_signal),
            _segment_sentence(structure_basis["latest_segment"], structure_basis["latest_fenbi"]),
            _indicator_sentence(latest_record),
        ]
    ).strip()
    return {
        "cycle": cycle,
        "cycle_label": get_cycle_label(cycle),
        "trend_state": trend_state,
        "bias": bias,
        "latest_signal": latest_signal,
        "center_position": center_position,
        "structure_basis": structure_basis,
        "narrative": narrative,
    }



def _overall_bias(cycle_interpretations: dict[str, dict[str, Any]]) -> dict[str, str]:
    bias_scores = {
        "bullish": 2,
        "neutral_bullish": 1,
        "neutral": 0,
        "neutral_bearish": -1,
        "bearish": -2,
        "insufficient": 0,
    }
    ordered_cycles = ["DayLine", "WeekLine", "MonthLine"]
    scores = {
        cycle: bias_scores.get(str(item.get("bias") or ""), 0)
        for cycle, item in cycle_interpretations.items()
        if isinstance(item, dict)
    }
    cycle_count = len(scores)
    cycle_scope_label = "单周期" if cycle_count <= 1 else "多周期"
    non_zero = [score for score in scores.values() if score != 0]
    if not non_zero:
        return {
            "bias": "中性",
            "alignment": "依据不足",
            "key_observation": f"当前{cycle_scope_label}可用结构依据有限，暂以中性观察为主。",
        }
    positive = all(score > 0 for score in non_zero)
    negative = all(score < 0 for score in non_zero)
    if positive:
        bias = "短中期偏强" if cycle_count > 1 else "单周期偏强"
        alignment = "多周期基本同向" if cycle_count > 1 else "单周期"
        key_observation = "日周月结构整体偏多，当前以强势延续或修复后的上行观察为主。" if cycle_count > 1 else "当前周期结构偏多，以强势延续或修复后的上行观察为主。"
    elif negative:
        bias = "中长期承压" if cycle_count > 1 else "单周期承压"
        alignment = "多周期基本同向" if cycle_count > 1 else "单周期"
        key_observation = "日周月结构整体偏空，当前以卖点后的压力与回撤观察为主。" if cycle_count > 1 else "当前周期结构偏空，以卖点后的压力与回撤观察为主。"
    else:
        day_score = scores.get("DayLine", 0)
        week_score = scores.get("WeekLine", 0)
        month_score = scores.get("MonthLine", 0)
        if day_score > 0 and week_score <= 0:
            bias = "短线修复，中周期待确认"
            alignment = "多周期分化"
            key_observation = "日线修复强于周线，短线有改善，但中周期尚未完全转强。"
        elif month_score < 0:
            bias = "短强长压"
            alignment = "多周期分化"
            key_observation = "短周期存在修复，但月线仍保留较强压力，需防范中长期反复。"
        else:
            bias = "多周期分化"
            alignment = "多周期分化"
            strongest_cycle = next((cycle for cycle in ordered_cycles if scores.get(cycle, 0) > 0), None)
            weakest_cycle = next((cycle for cycle in reversed(ordered_cycles) if scores.get(cycle, 0) < 0), None)
            strongest_label = get_cycle_label(strongest_cycle) if strongest_cycle else "短周期"
            weakest_label = get_cycle_label(weakest_cycle) if weakest_cycle else "长周期"
            key_observation = f"{strongest_label}与{weakest_label}结论不完全一致，当前更接近多周期分化格局。"
    return {
        "bias": bias,
        "alignment": alignment,
        "key_observation": key_observation,
    }



def build_multi_cycle_interpretation(cycle_payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    cycle_interpretations = {
        cycle: _build_cycle_interpretation(cycle, payload)
        for cycle, payload in cycle_payloads.items()
        if isinstance(payload, dict)
    }
    return {
        "cycles": cycle_interpretations,
        "overall": _overall_bias(cycle_interpretations),
        "disclaimer": "该解读仅基于 VSignals 返回的缠论结构与价格数据做中性技术分析，不构成收益承诺或确定性交易建议。",
    }



def parse_chanlun_payload(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise ValueError("invalid chanlun payload")
    records = _build_chan_kline_records(payload)
    patterns = data.get("patterns") if isinstance(data.get("patterns"), dict) else {}
    parsed_notes = [_parse_note_text(note) for note in list(data.get("notes") or [])]
    indicator_columns = []
    for column in data.get("columns") or []:
        if not isinstance(column, dict):
            continue
        column_type = str(column.get("type") or "")
        if column_type.startswith("entanglement_"):
            indicator_columns.append(
                {
                    "type": column_type,
                    "name": str(column.get("name") or ""),
                    "unit": str(column.get("unit") or ""),
                }
            )
    fenbi = _map_point_patterns(patterns.get("fb") or [], records)
    fenbi_centers = _map_center_patterns(patterns.get("fbZs") or [], records)
    segments = _map_point_patterns(patterns.get("seg") or [], records)
    segment_centers = _map_center_patterns(patterns.get("segZs") or [], records)
    buy_points = _map_point_patterns(patterns.get("buy") or [], records, include_signal=True)
    sell_points = _map_point_patterns(patterns.get("sell") or [], records, include_signal=True)
    parsed = {
        "notes": list(data.get("notes") or []),
        "note_texts": parsed_notes,
        "columns": [dict(column) for column in data.get("columns") or [] if isinstance(column, dict)],
        "indicators": indicator_columns,
        "records": records,
        "patterns": {
            "fenbi": fenbi,
            "fenbi_centers": fenbi_centers,
            "segments": segments,
            "segment_centers": segment_centers,
            "buy_points": buy_points,
            "sell_points": sell_points,
        },
        "pattern_aliases": {
            "fb": fenbi,
            "fb_zs": fenbi_centers,
            "seg": segments,
            "seg_zs": segment_centers,
            "buy": buy_points,
            "sell": sell_points,
        },
        "pattern_metadata": {
            "fb": {"name": "分笔", "normalized_key": "fenbi"},
            "fbZs": {"name": "分笔中枢", "normalized_key": "fenbi_centers"},
            "seg": {"name": "段", "normalized_key": "segments"},
            "segZs": {"name": "段中枢", "normalized_key": "segment_centers"},
            "buy": {"name": "买点", "normalized_key": "buy_points"},
            "sell": {"name": "卖点", "normalized_key": "sell_points"},
        },
        "raw_patterns": patterns,
    }
    latest_record = records[-1] if records else None
    parsed["summary"] = {
        "latest_record": {
            "date": latest_record.get("date"),
            "close": latest_record.get("close"),
            "high": latest_record.get("high"),
            "low": latest_record.get("low"),
        } if latest_record else None,
        "latest_buy_point": _last_item(parsed["patterns"]["buy_points"]),
        "latest_sell_point": _last_item(parsed["patterns"]["sell_points"]),
        "latest_fenbi_center": _last_item(parsed["patterns"]["fenbi_centers"]),
        "latest_segment_center": _last_item(parsed["patterns"]["segment_centers"]),
        "latest_fenbi": _last_item(parsed["patterns"]["fenbi"]),
        "latest_segment": _last_item(parsed["patterns"]["segments"]),
        "counts": {
            "records": len(records),
            "fenbi": len(parsed["patterns"]["fenbi"]),
            "fenbi_centers": len(parsed["patterns"]["fenbi_centers"]),
            "segments": len(parsed["patterns"]["segments"]),
            "segment_centers": len(parsed["patterns"]["segment_centers"]),
            "buy_points": len(parsed["patterns"]["buy_points"]),
            "sell_points": len(parsed["patterns"]["sell_points"]),
        },
    }
    return parsed


