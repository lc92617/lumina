# -*- coding: utf-8 -*-
from __future__ import annotations
from typing import Any, Optional

class InterestRateMixin:
    """市场基础利率 Mixin —— 交易所质押式回购加权利率、中债收益率、银行间同业拆借加权利率、银行间质押式回购加权利率、国债、同业存单等。"""

    def get_base_interest_rate(
        self,
        *,
        start_date: str,
        end_date: str,
    ) -> dict[str, Any]:
        """获取市场基础利率数据。

        Args:
            start_date: 起始日期，格式 YYYY-MM-DD。
            end_date: 结束日期，格式 YYYY-MM-DD。

        Returns:
            包含各类市场基础利率时间序列数据的字典。
            涵盖：交易所质押式回购加权利率、中债收益率、银行间同业拆借加权利率、
            银行间质押式回购加权利率、国债收益率、同业存单利率等。
        """
        return self.post(
            "/dataapi/ai_skill_api/dolphin_script/get_base_interest_rate",
            {
                "start_date": start_date,
                "end_date": end_date,
            },
        )
