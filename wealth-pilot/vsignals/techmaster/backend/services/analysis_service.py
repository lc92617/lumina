import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from backend.data import fetch_market_ohlcv
from backend.llm_client import make_advisor_summary, stream_advisor_report
from backend.masters import run_master_strategy_views
from backend.masters.base import StrategyContext
from backend.scorer import compute_final_verdict, run_sector_analysis
from backend.technical_engine import analyze_full_stock


def _analysis_key(symbol: str, sector_code: str, period: str) -> str:
    return f"{symbol.strip().upper()}|{sector_code.strip().upper()}|{period}"


def _chart_data(stock_df) -> List[List[Any]]:
    return [
        [
            row["Date"].strftime("%Y-%m-%d"),
            float(row["Open"]),
            float(row["Close"]),
            float(row["Low"]),
            float(row["High"]),
            int(row["Volume"]),
        ]
        for _, row in stock_df.iterrows()
    ]


def _parse_advisor_summary(symbol: str, name: str, data: Dict[str, Any], verdict: Dict[str, Any]) -> Dict[str, Any]:
    summary_str = make_advisor_summary(symbol, name, data, verdict)
    try:
        if "__ADVISOR_SUMMARY_START__" in summary_str:
            start_idx = summary_str.index("__ADVISOR_SUMMARY_START__") + len("__ADVISOR_SUMMARY_START__")
            end_idx = summary_str.index("__ADVISOR_SUMMARY_END__")
            return json.loads(summary_str[start_idx:end_idx].strip())
    except Exception as exc:
        print(f"Error parsing advisor summary in analyze service: {exc}")
    return {}


@dataclass
class AnalysisTask:
    key: str
    events: List[Dict[str, Any]] = field(default_factory=list)
    done: bool = False
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)

    async def add_event(self, event_type: str, payload: Dict[str, Any]) -> None:
        async with self.condition:
            self.events.append({"type": event_type, "payload": payload})
            self.condition.notify_all()

    async def finish(self) -> None:
        async with self.condition:
            self.done = True
            self.condition.notify_all()

    async def wait_for_result(self, timeout: float = 15.0) -> Optional[Dict[str, Any]]:
        deadline = time.monotonic() + timeout
        async with self.condition:
            while self.result is None and not self.done:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    await asyncio.wait_for(self.condition.wait(), timeout=remaining)
                except asyncio.TimeoutError:
                    break
            return self.result


class AnalysisService:
    """Application service used by FastAPI endpoints and future frontends."""

    def __init__(self) -> None:
        self._in_flight: Dict[str, AnalysisTask] = {}
        self._result_cache: Dict[str, Tuple[float, Dict[str, Any], List[Dict[str, Any]]]] = {}
        self._lock = asyncio.Lock()
        self._cache_ttl_seconds = 5.0

    def _build_analysis_payload(
        self,
        *,
        symbol: str,
        name: str,
        sector_code: str,
        sector_name: str,
        chart_data: List[List[Any]],
        stock_df,
        sector_df,
        stock_results: Dict[str, Any],
        verdict: Dict[str, Any],
    ) -> Dict[str, Any]:
        data_dict = {
            "layer1": stock_results["layer1"],
            "layer2": stock_results["layer2"],
            "layer3": stock_results["layer3"],
        }
        master_views = run_master_strategy_views(
            StrategyContext(
                stock_df=stock_df,
                sector_df=sector_df,
                full_analysis=stock_results,
                verdict=verdict,
            )
        )
        advisor_summary = _parse_advisor_summary(symbol, name, data_dict, verdict)
        return {
            "success": True,
            "symbol": symbol,
            "name": name,
            "sector_code": sector_code,
            "sector_name": sector_name,
            "chart_data": chart_data,
            "indicators": data_dict,
            "master_views": master_views,
            "verdict": verdict,
            "advisor_summary": advisor_summary,
        }

    def analyze(
        self,
        *,
        symbol: str,
        name: str,
        sector_code: str,
        sector_name: str,
        period: str = "day",
    ) -> Dict[str, Any]:
        stock_df = fetch_market_ohlcv(symbol, is_sector=False, period=period)
        sector_df = fetch_market_ohlcv(sector_code, is_sector=True, period=period)

        if stock_df.empty or len(stock_df) < 50:
            return {"success": False, "error": "Insufficient stock data (need at least 50 days)."}

        stock_results = analyze_full_stock(stock_df, sector_df)
        sector_results = run_sector_analysis(sector_df)
        verdict = compute_final_verdict(stock_results, sector_results, sector_name)
        return self._build_analysis_payload(
            symbol=symbol,
            name=name,
            sector_code=sector_code,
            sector_name=sector_name,
            chart_data=_chart_data(stock_df),
            stock_df=stock_df,
            sector_df=sector_df,
            stock_results=stock_results,
            verdict=verdict,
        )

    async def _get_or_create_task(
        self,
        *,
        symbol: str,
        name: str,
        sector_code: str,
        sector_name: str,
        period: str,
    ) -> Tuple[AnalysisTask, Optional[List[Dict[str, Any]]]]:
        key = _analysis_key(symbol, sector_code, period)
        now = time.monotonic()
        async with self._lock:
            cached = self._result_cache.get(key)
            if cached and cached[0] > now:
                return AnalysisTask(key=key, events=list(cached[2]), done=True, result=cached[1]), list(cached[2])
            if cached:
                self._result_cache.pop(key, None)

            task = self._in_flight.get(key)
            if task:
                return task, None

            task = AnalysisTask(key=key)
            self._in_flight[key] = task
            asyncio.create_task(
                self._run_stream_task(
                    task,
                    symbol=symbol,
                    name=name,
                    sector_code=sector_code,
                    sector_name=sector_name,
                    period=period,
                )
            )
            return task, None

    async def _run_stream_task(
        self,
        task: AnalysisTask,
        *,
        symbol: str,
        name: str,
        sector_code: str,
        sector_name: str,
        period: str,
    ) -> None:
        try:
            stock_future = asyncio.create_task(
                asyncio.to_thread(fetch_market_ohlcv, symbol, is_sector=False, period=period)
            )
            sector_future = asyncio.create_task(
                asyncio.to_thread(fetch_market_ohlcv, sector_code, is_sector=True, period=period)
            )

            stock_df = await stock_future
            if stock_df.empty or len(stock_df) < 50:
                task.error = "Insufficient stock data (need at least 50 days)."
                await task.add_event("error", {"success": False, "error": task.error})
                return

            chart_data = _chart_data(stock_df)
            await task.add_event(
                "market_data",
                {
                    "success": True,
                    "symbol": symbol,
                    "name": name,
                    "sector_code": sector_code,
                    "sector_name": sector_name,
                    "chart_data": chart_data,
                    "latest": chart_data[-1] if chart_data else None,
                },
            )

            sector_df = await sector_future
            stock_results = await asyncio.to_thread(analyze_full_stock, stock_df, sector_df)
            sector_results = await asyncio.to_thread(run_sector_analysis, sector_df)
            verdict = compute_final_verdict(stock_results, sector_results, sector_name)
            payload = self._build_analysis_payload(
                symbol=symbol,
                name=name,
                sector_code=sector_code,
                sector_name=sector_name,
                chart_data=chart_data,
                stock_df=stock_df,
                sector_df=sector_df,
                stock_results=stock_results,
                verdict=verdict,
            )
            task.result = {
                "stock_results": stock_results,
                "verdict": verdict,
                "analysis_payload": payload,
                "symbol": symbol,
                "name": name,
            }
            await task.add_event("analysis_panel", payload)
            await task.add_event("report_start", {"success": True})

            async for chunk in stream_advisor_report(symbol, name, stock_results, verdict):
                await task.add_event("report_chunk", {"chunk": chunk})
            await task.add_event("report_done", {"success": True})
        except Exception as exc:
            task.error = str(exc)
            await task.add_event("error", {"success": False, "error": str(exc)})
        finally:
            await task.finish()
            async with self._lock:
                self._in_flight.pop(task.key, None)
                if task.result:
                    self._result_cache[task.key] = (
                        time.monotonic() + self._cache_ttl_seconds,
                        task.result,
                        list(task.events),
                    )

    async def analyze_stream(
        self,
        *,
        symbol: str,
        name: str,
        sector_code: str,
        sector_name: str,
        period: str = "day",
    ):
        task, cached_events = await self._get_or_create_task(
            symbol=symbol,
            name=name,
            sector_code=sector_code,
            sector_name=sector_name,
            period=period,
        )
        if cached_events is not None:
            for event in cached_events:
                yield self._sse(event["type"], event["payload"])
            return

        index = 0
        while True:
            async with task.condition:
                while index >= len(task.events) and not task.done:
                    await task.condition.wait()
                new_events = task.events[index:]
                index = len(task.events)
                is_done = task.done
            for event in new_events:
                yield self._sse(event["type"], event["payload"])
            if is_done and index >= len(task.events):
                break

    @staticmethod
    def _sse(event_type: str, payload: Dict[str, Any]) -> str:
        return f"event: {event_type}\ndata: {json.dumps({'type': event_type, 'payload': payload}, ensure_ascii=False)}\n\n"

    async def stream_report(
        self,
        *,
        symbol: str,
        name: str,
        sector_code: str,
        sector_name: str,
        skip_llm: bool = False,
        period: str = "day",
    ):
        key = _analysis_key(symbol, sector_code, period)
        now = time.monotonic()
        cached = self._result_cache.get(key)
        if cached and cached[0] > now:
            result = cached[1]
            stock_results = result["stock_results"]
            verdict = result["verdict"]
        else:
            stock_df = fetch_market_ohlcv(symbol, is_sector=False, period=period)
            sector_df = fetch_market_ohlcv(sector_code, is_sector=True, period=period)

            if stock_df.empty or len(stock_df) < 50:
                yield "错误：数据不足，无法生成报告。"
                return

            stock_results = analyze_full_stock(stock_df, sector_df)
            sector_results = run_sector_analysis(sector_df)
            verdict = compute_final_verdict(stock_results, sector_results, sector_name)

        if skip_llm:
            yield make_advisor_summary(symbol, name, stock_results, verdict)
            yield "\n\n*(已跳过 LLM 报告生成)*"
            return

        async for chunk in stream_advisor_report(symbol, name, stock_results, verdict):
            yield chunk
