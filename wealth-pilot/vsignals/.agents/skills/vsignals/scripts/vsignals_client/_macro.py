# -*- coding: utf-8 -*-
from __future__ import annotations

"""宏观指标 Mixin —— 宏观因子列表搜索、宏观指标数据查询。"""

from typing import Any, Optional
from datetime import datetime, timedelta, timezone
from ._base import load_macro_factors, find_macro_factors
class MacroMixin:
    """宏观指标 Mixin —— 宏观因子列表搜索、宏观指标数据查询。"""

    def list_macro_factors(self, keyword: str = "") -> list[dict[str, Any]]:
        return find_macro_factors(keyword)


    def get_macro_factor_data(self, factor_id: str) -> dict[str, Any]:
        factor_id = factor_id.strip()
        if not factor_id:
            raise ValueError("factor_id is required")
        return self.post(
            "/serv_ai/api/v1.0/data_center/data_factor",
            {"id": factor_id},
        )


    def query_macro_factor(self, factor_id: str) -> dict[str, Any]:
        factors = load_macro_factors()
        factor = next((item for item in factors if str(item.get("id") or "") == factor_id.strip()), None)
        return {
            "factor": factor or {"id": factor_id.strip()},
            "data": self.get_macro_factor_data(factor_id),
        }


    def query_macro_indicator(self, keyword: str) -> dict[str, Any]:
        factor = self.resolve_macro_factor(keyword)
        return {
            "factor": factor,
            "data": self.get_macro_factor_data(str(factor.get("id") or "")),
        }
    
    