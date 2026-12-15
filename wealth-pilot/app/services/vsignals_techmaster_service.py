"""Proxy the same SSE analysis and report used by the VSignals tech-master page."""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from vsignals_client import BASE_URL, COMMON_HEADERS, VSignalsClient

STREAM_PATH = '/tech_api/v1/analyze/stream'
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix='vsignals-techmaster')
_lock = threading.Lock()
_jobs: dict[tuple[str, str], 'AnalysisJob'] = {}


@dataclass
class AnalysisJob:
    created: float = field(default_factory=time.monotonic)
    panel_ready: threading.Event = field(default_factory=threading.Event)
    core_ready: threading.Event = field(default_factory=threading.Event)
    done: threading.Event = field(default_factory=threading.Event)
    panel: dict = field(default_factory=dict)
    report: str = ''
    error: str = ''


def extract_conclusion(report: str) -> str:
    clean = re.sub(r'__ADVISOR_SUMMARY_START__[\s\S]*?__ADVISOR_SUMMARY_END__', '', report).strip()
    core = re.search(r'<core>([\s\S]*?)</core>', clean)
    return core.group(1).strip() if core else clean.replace('<core>', '').replace('</core>', '').strip()


def iter_events(response):
    """Parse SSE packets, including multiline data and a final packet without a blank line."""
    lines = []
    for raw in response:
        line = raw.decode('utf-8').rstrip('\r\n')
        if line.startswith('data:'):
            lines.append(line[5:].lstrip())
        elif not line and lines:
            yield json.loads('\n'.join(lines))
            lines = []
    if lines:
        yield json.loads('\n'.join(lines))


def _run(job: AnalysisJob, symbol: str, period: str, name: str, sector_code: str, sector_name: str):
    try:
        # The website uses SW level 2, with level 1 as fallback. Empty sector codes fail upstream.
        if not sector_code:
            from app.services.report_data_service import _vsignals_industry_context
            ctx = _vsignals_industry_context(symbol)
            sector = ctx.get('sw2') or ctx.get('sw1') or {}
            sector_code, sector_name = sector.get('code') or '', sector.get('name') or ''
        params = dict(symbol=symbol, period=period, name=name, sector_code=sector_code, sector_name=sector_name)
        client = VSignalsClient()
        headers = {**COMMON_HEADERS, **client.auth_headers(), 'Accept': 'text/event-stream'}
        url = BASE_URL + STREAM_PATH + '?' + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=45) as response:
            if 'text/event-stream' not in response.headers.get('Content-Type', ''):
                raise RuntimeError('VSignals 大师分析未返回流式数据，请检查账号权限')
            for event in iter_events(response):
                kind, payload = event.get('type'), event.get('payload') or {}
                if kind == 'analysis_panel':
                    if payload.get('success') is False:
                        raise RuntimeError(payload.get('error') or 'VSignals 大师分析失败')
                    job.panel = {**payload, 'symbol': symbol, 'period': period,
                                 'sector_code': sector_code, 'sector_name': sector_name}
                    job.panel_ready.set()
                elif kind == 'report_chunk':
                    job.report += payload.get('chunk') or ''
                    if re.search(r'<core>[\s\S]*?</core>', job.report):
                        job.core_ready.set()
                elif kind == 'error':
                    raise RuntimeError(payload.get('error') or 'VSignals 大师分析返回错误')
        if not job.panel:
            raise RuntimeError('VSignals 未返回大师分析数据')
        summary = re.search(r'__ADVISOR_SUMMARY_START__([\s\S]*?)__ADVISOR_SUMMARY_END__', job.report)
        if summary:
            try:
                advisor = json.loads(summary.group(1).strip())
                if isinstance(advisor, dict):
                    job.panel = {**job.panel, 'advisor_summary': advisor}
            except json.JSONDecodeError:
                pass
    except Exception as exc:
        job.error = str(exc)
    finally:
        job.panel_ready.set()
        job.core_ready.set()
        job.done.set()


def _job(symbol: str, period: str = 'day', refresh: bool = False, **context) -> AnalysisJob:
    symbol = symbol.strip().upper()
    if period not in ('day', 'week', 'month'):
        raise ValueError('不支持的技术分析周期')
    key = (symbol, period)
    with _lock:
        job = _jobs.get(key)
        if job is None or (job.done.is_set() and (refresh or time.monotonic() - job.created >= 300 or job.error)):
            for stale in list(_jobs):
                if _jobs[stale].done.is_set() and time.monotonic() - _jobs[stale].created >= 300:
                    _jobs.pop(stale)
            job = AnalysisJob()
            _jobs[key] = job
            _pool.submit(_run, job, symbol, period, context.get('name') or '',
                         context.get('sector_code') or '', context.get('sector_name') or '')
        return job


def get_panel(symbol: str, period='day', refresh=False, **context) -> dict:
    job = _job(symbol, period, refresh, **context)
    if not job.panel_ready.wait(45):
        raise RuntimeError('VSignals 大师分析数据请求超时')
    if not job.panel:
        raise RuntimeError(job.error or 'VSignals 大师分析暂无数据')
    conclusion = extract_conclusion(job.report) if job.core_ready.is_set() and (not job.error or '</core>' in job.report) else ''
    return {**job.panel, 'conclusion': conclusion, 'llm_conclusion_pending': not bool(conclusion)}


def get_conclusion(symbol: str, period='day', **context) -> str:
    job = _job(symbol, period, **context)
    if not job.core_ready.wait(25):
        raise RuntimeError('VSignals 原始研判仍在生成，请稍后重试')
    if job.error and '</core>' not in job.report:
        raise RuntimeError(job.error)
    conclusion = extract_conclusion(job.report)
    if not conclusion:
        raise RuntimeError('VSignals 尚未返回原始研判结论')
    return conclusion
