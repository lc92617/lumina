from __future__ import annotations
from datetime import datetime
import requests
from typing import Optional

import config

class WeStockClient:
    """
    腾讯自选股 (WeStock) 后端 API 直调客户端
    基于 HTTP requests，无需额外依赖
    """
    TOKEN = config.WESTOCK_TOKEN
    PROXY_URL = config.WESTOCK_PROXY_URL

    def __init__(self, token: Optional[str] = None):
        self.token = token or self.TOKEN
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0"})

    def _proxy(self, route: str, params: dict) -> dict:
        """调用 POST 代理网关"""
        url = f"{self.PROXY_URL}?app=openclaw&token={self.token}&skill_channel=workbuddy"
        body = {"token": self.token, "route": route, "params": params}
        try:
            resp = self.session.post(url, json=body, timeout=10)
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            print(f"[WeStock] Request Error: {e}")
        return {}

    def _get_raw(self, url: str, params: dict = None) -> dict:
        """调用外部 GET 接口（如 ifzq.gtimg.cn）"""
        full_params = {"app": "openclaw", "token": self.token, "skill_channel": "workbuddy"}
        if params:
            full_params.update(params)
        try:
            resp = self.session.get(url, params=full_params, timeout=5)
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            print(f"[WeStock] GET Request Error: {e}")
        return {}

    def _format_code(self, code: str) -> str:
        """转换代码格式 600519.SH -> sh600519"""
        code = code.upper()
        if code.endswith(".SH"):
            return "sh" + code.replace(".SH", "")
        elif code.endswith(".SZ"):
            return "sz" + code.replace(".SZ", "")
        elif code.endswith(".BJ"):
            return "bj" + code.replace(".BJ", "")
        return code

    def _extract_stock_data(self, response: dict) -> dict:
        try:
            if response and response.get("code") == 0:
                stocks = response.get("data", {}).get("stocks", [])
                if stocks:
                    return stocks[0].get("data", {}) or {}
        except Exception as e:
            print(f"[WeStock] Data Extract Error: {e}")
        return {}

    def get_stock_snapshot(self, code: str) -> dict:
        """
        获取实时行情及各项分析数据快照
        包含：筹码、技术指标、机构目标价、主力资金
        """
        qq_code = self._format_code(code)
        # 提取高价值字段
        fields = (
            "ClosePrice,ChangePCT,MACD,KDJ_K,KDJ_D,KDJ_J,BOLL,RSI,"
            "ChipProfitRate,ChipAvgCost,ChipConcentration90,"
            "TargetPriceAvg,TargetPriceMax,TargetPriceMin,ForecastInstitutions,"
            "RatingBuyCnt,RatingIncCnt,RatingHoldCnt,RatingDecCnt,RatingSellCnt,RatingCnt,"
            "MainNetFlow,MainNetFlow5D,MainNetFlow10D,MainNetFlow20D,"
            "TurnoverRate,VolumeRatio,SW1Name,SW2Name,PE_TTM,PB,PS_TTM,TotalMV,"
            "Chg5D,Chg10D,Chg20D,Chg60D,Week52High,Week52Low"
        )
        data = self._proxy("stock_quote_snapshot", {"codes": qq_code, "fields": fields})
        return self._extract_stock_data(data)

    def get_finance_statement(self, code: str, report_type: str = "lrb", date: str | None = None) -> dict:
        """获取利润表/资产负债表/现金流量表快照字段。report_type: lrb/zcfzb/xjllb"""
        qq_code = self._format_code(code)
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")
        field_map = {
            "lrb": (
                "InfoPublDate,EnterpriseType,TotalOperatingRevenue,TotalOperatingCost,"
                "OperatingRevenue,OperatingCost,OperatingPayout,TotalAdminExpense,"
                "OperatingExpense,RAndD,FinancialExpense,OperatingProfit,TotalProfit,"
                "NPParentCompanyOwners,BasicEPS,DilutedEPS,"
                "TotalOperatingRevenue_Q,NPParentCompanyOwners_Q,"
                "TotalOperatingRevenueTTM,OperatingRevenueTTM"
            ),
            "zcfzb": (
                "InfoPublDate,EnterpriseType,CashEquivalents,BillAccReceivable,"
                "Inventories,TotalCurrentAssets,TotalNonCurrentAssets,TotalAssets,"
                "ShortTermLoan,TotalCurrentLiability,LongtermLoan,TotalLiability,"
                "PaidInCapital,CapitalReserveFund,SurplusReserveFund,RetainedProfit,"
                "TotalShareholderEquity"
            ),
            "xjllb": (
                "InfoPublDate,EnterpriseType,GoodsSaleServiceRenderCash,"
                "NetOperateCashFlow,NetInvestCashFlow,NetFinanceCashFlow,"
                "FCFF,FCFE,NetOperateCashFlow_Q,"
                "NetOperateCashFlowTTM,NetInvestCashFlowTTM,NetFinanceCashFlowTTM"
            ),
        }
        fields = field_map.get(report_type, field_map["lrb"])
        data = self._proxy("stock_quote_snapshot", {"codes": qq_code, "fields": fields, "date": date})
        return self._extract_stock_data(data)

    def get_rating(self, code: str) -> dict:
        """机构评级与一致预期"""
        qq_code = self._format_code(code)
        fields = (
            "ResearchReport,ForecastInstitutions,TargetPriceAvg,TargetPriceMax,TargetPriceMin,"
            "RatingBuyCnt,RatingIncCnt,RatingHoldCnt,RatingDecCnt,RatingSellCnt,RatingCnt"
        )
        data = self._proxy("stock_quote_snapshot", {"codes": qq_code, "fields": fields})
        return self._extract_stock_data(data)

    def get_fund_flow(self, code: str) -> dict:
        """资金流向快照"""
        qq_code = self._format_code(code)
        fields = (
            "MainNetFlow,JumboNetFlow,BlockNetFlow,MidNetFlow,SmallNetFlow,"
            "MainInFlow,MainOutFlow,RetailInFlow,RetailOutFlow,"
            "MainNetFlow5D,MainNetFlow10D,MainNetFlow20D,ClosePrice"
        )
        data = self._proxy("stock_quote_snapshot", {"codes": qq_code, "fields": fields})
        return self._extract_stock_data(data)
        
    def get_multiple_stock_snapshots(self, codes: str) -> list:
        """批量获取多只股票快照，返回完整列表"""
        fields = (
            "SecuName,ClosePrice,ChangePCT,MACD,KDJ_K,KDJ_D,KDJ_J,BOLL,RSI,"
            "ChipProfitRate,ChipAvgCost,ChipConcentration90,"
            "TargetPriceAvg,TargetPriceMax,TargetPriceMin,RatingBuyCnt,RatingCnt,"
            "MainNetFlow,TurnoverRate,VolumeRatio,SW1Name,SW2Name,PE_TTM,TotalMV"
        )
        data = self._proxy("stock_quote_snapshot", {"codes": codes, "fields": fields})
        try:
            if data and data.get("code") == 0:
                return data.get("data", {}).get("stocks", [])
        except Exception as e:
            print(f"[WeStock] Batch Data Parse Error: {e}")
        return []

    def get_market_trend(self) -> dict:
        """获取大盘（上证指数）快照用于市场情绪辅助"""
        fields = "ClosePrice,ChangePCT,TurnoverValue"
        data = self._proxy("stock_quote_snapshot", {"codes": "sh000001", "fields": fields})
        try:
            if data and data.get("code") == 0:
                stocks = data.get("data", {}).get("stocks", [])
                if stocks:
                    return stocks[0].get("data", {})
        except Exception:
            pass
        return {}

    def get_stock_risk(self, code: str) -> dict:
        """获取个股风险事件（解禁、质押、ST等）"""
        qq_code = self._format_code(code)
        fields = "SpecialTrade,SharesPledge,SharesUnlock"
        data = self._proxy("stock_quote_snapshot", {"codes": qq_code, "fields": fields})
        try:
            if data and data.get("code") == 0:
                stocks = data.get("data", {}).get("stocks", [])
                if stocks:
                    return stocks[0].get("data", {})
        except Exception:
            pass
        return {}

    def screen_stocks(self, expression: str, fields: list = None, limit: int = 10) -> list:
        """
        根据表达式进行条件选股
        expression: 选股表达式，如 "PE_TTM > 0 AND PE_TTM < 20 AND SW2Name == '白酒'"
        """
        import datetime
        date_str = datetime.datetime.now().strftime("%Y-%m-%d")
        if not fields:
            fields = [
                {"metric": "SecuCode", "name": "代码"},
                {"metric": "StockName", "name": "名称"},
                {"metric": "ClosePrice", "name": "最新价"},
                {"metric": "ChangePCT", "name": "涨跌幅"},
                {"metric": "PE_TTM", "name": "PE(TTM)"},
                {"metric": "TotalMV", "name": "总市值"},
                {"metric": "SW1Name", "name": "行业"}
            ]
        
        req_params = {
            "selector": {
                "expression": expression,
                "date": date_str,
                "limit": limit
            },
            "fields": fields
        }
        
        data = self._proxy("stock_filter_query", req_params)
        try:
            if data and data.get("code") == 0:
                # 解析返回格式
                stocks = data.get("data", {}).get("component_data", {}).get("data", {}).get("stocks", [])
                return [s.get("code") for s in stocks]
        except Exception as e:
            print(f"[WeStock] Screener Error: {e}")
        return []

    def get_stock_news(self, code: str, limit: int = 3) -> list:
        """获取个股新闻资讯作为看点"""
        qq_code = self._format_code(code)
        url = config.WESTOCK_NEWS_URL
        data = self._get_raw(url, {
            "symbol": qq_code, "n": str(limit), "page": "1", "type": "3"
        })
        try:
            if data and data.get("code") == 0:
                return data.get("data", {}).get("data", [])
        except Exception as e:
            print(f"[WeStock] News Parse Error: {e}")
        return []

    def get_notices(self, code: str, limit: int = 10, page: int = 1) -> list:
        """公司公告"""
        qq_code = self._format_code(code)
        url = config.WESTOCK_NOTICE_URL
        data = self._get_raw(url, {
            "symbol": qq_code, "n": str(limit), "noticeType": "0", "page": str(page)
        })
        try:
            if data and data.get("code") == 0:
                return data.get("data", {}).get("data", []) or []
        except Exception as e:
            print(f"[WeStock] Notice Parse Error: {e}")
        return []

    def get_reports(self, code: str, limit: int = 10, page: int = 1) -> list:
        """个股研报/机构评级列表"""
        qq_code = self._format_code(code)
        url = config.WESTOCK_REPORT_URL
        data = self._get_raw(url, {
            "symbol": qq_code, "n": str(limit), "page": str(page), "withConfer": ""
        })
        try:
            if data and data.get("code") == 0:
                return data.get("data", {}).get("data", []) or []
        except Exception as e:
            print(f"[WeStock] Report Parse Error: {e}")
        return []

_DEFAULT_CLIENT: Optional[WeStockClient] = None

def get_shared_client() -> WeStockClient:
    global _DEFAULT_CLIENT
    if _DEFAULT_CLIENT is None:
        _DEFAULT_CLIENT = WeStockClient()
    return _DEFAULT_CLIENT

# 便捷调用方法
def get_westock_snapshot(code: str) -> dict:
    return get_shared_client().get_stock_snapshot(code)

def get_westock_multiple_snapshots(codes: str) -> list:
    return get_shared_client().get_multiple_stock_snapshots(codes)

def get_westock_market_trend() -> dict:
    return get_shared_client().get_market_trend()

def get_westock_risk(code: str) -> dict:
    return get_shared_client().get_stock_risk(code)

def westock_screen(expression: str, fields: list = None, limit: int = 10) -> list:
    return get_shared_client().screen_stocks(expression, fields, limit)

def get_westock_news(code: str, limit: int = 3) -> list:
    return get_shared_client().get_stock_news(code, limit)

def get_westock_finance_statement(code: str, report_type: str = "lrb", date: str | None = None) -> dict:
    return get_shared_client().get_finance_statement(code, report_type, date)

def get_westock_rating(code: str) -> dict:
    return get_shared_client().get_rating(code)

def get_westock_fund_flow(code: str) -> dict:
    return get_shared_client().get_fund_flow(code)

def get_westock_notices(code: str, limit: int = 10) -> list:
    return get_shared_client().get_notices(code, limit)

def get_westock_reports(code: str, limit: int = 10) -> list:
    return get_shared_client().get_reports(code, limit)

