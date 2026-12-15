# -*- coding: utf-8 -*-
"""VSignals 客户端包 —— 西部证券专业机构量化数据接口。

按能力域通过 Mixin 模式组织：

  基建模块：
    _base.py         — 常量、HTTP 工具、JSON 读写、宏因子加载、版本检查

  Mixin 模块（挂载到 VSignalsClient）：
    _auth.py         — 登录/凭据/Token/API Key 管理
    _industry.py     — 申万行业查询（一/二/三级、行业树、指数行情）
    _roll.py         — 股票策略榜单（持仓、回测、净值、65榜单+特殊处理）
    _research.py     — 研报搜索（关键词/行业/时间）
    _exceed.py       — 业绩超预期（名单+详情）
    _finance.py      — 财务三大表、风险扫描、财报 PDF、价格历史
    _announce.py     — 上市公司公告（类型列表/条件搜索）
    _post.py         — 研报推送（机构调研/超预期）
    _opinion.py      — 舆情监控（异常事件查询）
    _macro.py        — 宏观指标列表/数据查询
    _interest_rate.py — 市场基础利率（交易所/银行间质押式回购、中债、国债、同业存单等）

  模块级函数模块（独立导入，不依赖实例）：
    _chanlun.py      — 缠论解析引擎（K线、笔、线段、中枢、多周期解读）
    _market.py       — 行情查询聚合（快照、历史、缠论）
"""

from typing import Any, Optional

# _base 中所有公共符号（BASE_URL、CYCLE_LABELS、SessionState 等）通过 import * 重导出
from ._base import *
# 补充 _ 前缀的私有符号（Python import * 默认不导出）
from ._base import _http_json, _ensure_state_dir, _utc_now, _read_json, _write_json
from ._base import _find_first_jwt, _extract_token, _decode_jwt_exp
from ._base import _parse_markdown_table_row, load_macro_factors, find_macro_factors
from ._base import _load_local_skill_version, _parse_version, _compare_versions
from ._base import _extract_remote_version_info, check_skill_update

from ._auth import AuthMixin
from ._industry import IndustryMixin
from ._roll import RollMixin, get_stock_roll_backtest_map
from ._research import ResearchMixin
from ._exceed import ExceedMixin
from ._finance import FinanceMixin
from ._announce import AnnounceMixin
from ._post import PostMixin
from ._opinion import OpinionMixin
from ._macro import MacroMixin
from ._interest_rate import InterestRateMixin

from ._chanlun import (
    _to_float, _record_at, _parse_note_text, _build_chan_kline_records,
    _parse_chan_signal, _map_point_patterns, _map_center_patterns,
    _build_cycle_interpretation, _overall_bias,
    build_multi_cycle_interpretation, parse_chanlun_payload,
)
from ._market import get_market_quote_data, get_market_history_data, get_chanlun_data, get_multi_cycle_chanlun_data

class VSignalsClient(AuthMixin, IndustryMixin, RollMixin, ResearchMixin, ExceedMixin, FinanceMixin, AnnounceMixin, PostMixin, OpinionMixin, MacroMixin, InterestRateMixin):
    _skill_update_cache = None

    def __init__(self) -> None:
        pass


    def get_skill_update_info(self, *, force: bool = False) -> dict[str, Any]:
        if force or self.__class__._skill_update_cache is None:
            self.__class__._skill_update_cache = check_skill_update()
        return dict(self.__class__._skill_update_cache)


    def get_skill_update_notice(self, *, force: bool = False) -> str:
        info = self.get_skill_update_info(force=force)
        if not info.get("has_update"):
            return ""
        local_version = str(info.get("local_version") or "")
        remote_version = str(info.get("remote_version") or "")
        package_url = str(info.get("package_url") or info.get("source_url") or "").strip()
        return (
            f"检测到技能新版本：本地 {local_version}，远端 {remote_version}。"
            f"请更新技能包：{package_url}"
        )


    def _request(self, method: str, path: str, *, params: Optional[dict[str, Any]] = None, json_payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        url = f"{BASE_URL}{path}"
        headers = self.auth_headers()
        try:
            return _http_json(
                method,
                url,
                params=params,
                json_payload=json_payload,
                headers=headers,
                timeout=DEFAULT_TIMEOUT,
            )
        except HTTPError as exc:
            if exc.code != 401:
                raise
            # 401：优先尝试 API Key 重新认证
            api_key = self.load_apikey()
            if api_key:
                self.login_with_apikey(api_key)
                return _http_json(
                    method,
                    url,
                    params=params,
                    json_payload=json_payload,
                    headers=self.auth_headers(),
                    timeout=DEFAULT_TIMEOUT,
                )
            # 无 API Key：沿用原有用户名/密码重新登录逻辑
            self.login()
            return _http_json(
                method,
                url,
                params=params,
                json_payload=json_payload,
                headers=self.auth_headers(),
                timeout=DEFAULT_TIMEOUT,
            )


    def get(self, path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        return self._request("GET", path, params=params)


    def post(self, path: str, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        return self._request("POST", path, json_payload=payload)


    def global_search(self, keyword: str) -> dict[str, Any]:
        return self.get("/inner_api/v1.0/common/globalSearch", {"keyword": keyword})


    def resolve_security(self, keyword: str) -> dict[str, Any]:
        payload = self.global_search(keyword)
        data = payload.get("data")
        if not isinstance(data, list) or not data:
            raise ValueError(f"VSignals returned no search results for {keyword}")
        keyword_norm = keyword.strip().lower()
        for item in data:
            if not isinstance(item, dict):
                continue
            code = str(item.get("code") or "").strip().lower()
            name = str(item.get("name") or "").strip().lower()
            if keyword_norm and keyword_norm in {code, name}:
                return dict(item)
        return dict(data[0])


    def resolve_macro_factor(self, keyword: str) -> dict[str, Any]:
        normalized = keyword.strip().casefold()
        if not normalized:
            raise ValueError("macro factor keyword is required")

        factors = load_macro_factors()
        for factor in factors:
            factor_id = str(factor.get("id") or "").casefold()
            factor_name = str(factor.get("name") or "").casefold()
            if normalized in {factor_id, factor_name}:
                return dict(factor)

        matches = find_macro_factors(keyword, factors=factors)
        if len(matches) == 1:
            return dict(matches[0])
        if not matches:
            raise ValueError(f"VSignals macro factor not found: {keyword}")
        names = ", ".join(f"{item.get('name')}({item.get('id')})" for item in matches[:10])
        raise ValueError(f"multiple macro factors matched {keyword}: {names}")


# ── 以下符号从子模块导入，此处仅做重导出以保证向后兼容 ──