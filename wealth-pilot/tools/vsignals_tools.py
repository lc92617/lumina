import sys
import json
from datetime import datetime
from typing import Optional
from langchain_core.tools import tool
import config

# Add VSignals skill directory to sys.path to import vsignals_api
sys.path.insert(0, f"{config.VSIGNALS_SKILL_DIR}/scripts")

try:
    from vsignals_api import invoke
except ImportError:
    invoke = None


def resolve_code(symbol_or_name: str) -> str:
    """如果给的是中文公司名（如'宁德时代'/'贵州茅台'），自动解析为精准证券代码（如'300750.SZ'）。"""
    if not symbol_or_name or not invoke:
        return symbol_or_name
    s = symbol_or_name.strip()
    if s.endswith((".SH", ".SZ", ".SI")) or (s.isdigit() and len(s) == 6):
        return s
    try:
        res = invoke("security", "resolve", keyword=s)
        if isinstance(res, dict):
            if "code" in res:
                return res["code"]
            elif "security" in res and isinstance(res["security"], dict) and "code" in res["security"]:
                return res["security"]["code"]
    except Exception:
        pass
    return s


def _format_res(res: dict, max_len: int = 4000) -> str:
    """按结构精简 JSON 响应，绝不断开 JSON 语法，防止破坏数据格式导致智能体卡死。"""
    try:
        if not isinstance(res, dict):
            return str(res)[:max_len]

        import copy
        c_res = copy.deepcopy(res)

        # 1. 处理 market_history 的 history.records (只留最新 10 个交易日)
        if "history" in c_res and isinstance(c_res["history"], dict):
            h = c_res["history"]
            if "records" in h and isinstance(h["records"], list) and len(h["records"]) > 10:
                total = len(h["records"])
                h["records"] = h["records"][-10:]
                h["_note"] = f"历史K线记录较多，已精简保留最新10个交易日（共{total}天）"

        # 2. 处理 data.values / data.rows / data.datas
        data = c_res.get("data")
        if isinstance(data, dict):
            for k in ["values", "rows", "datas", "records", "list"]:
                if k in data and isinstance(data[k], list) and len(data[k]) > 5:
                    total = len(data[k])
                    data[k] = data[k][:5]
                    c_res["_note"] = f"列表数据较多，已精简保留前5条（共{total}条）"
                    break

        # 3. 处理根节点的 values / rows / datas / records / list
        for k in ["values", "rows", "datas", "records", "list"]:
            if k in c_res and isinstance(c_res[k], list) and len(c_res[k]) > 5:
                total = len(c_res[k])
                c_res[k] = c_res[k][:5]
                c_res["_note"] = f"列表数据较多，已精简保留前5条（共{total}条）"
                break

        return json.dumps(c_res, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"raw_preview": str(res)[:1000], "error": str(e)}, ensure_ascii=False)


@tool
def vsignals_security_resolve(keyword: str) -> str:
    """通过名称或模糊代码解析证券代码（股票、指数、ETF），例如传入'贵州茅台'返回'600519.SH'，传入'宁德时代'返回'300750.SZ'。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        res = invoke("security", "resolve", keyword=keyword)
        return _format_res(res)
    except Exception as e:
        return f"查询代码失败: {str(e)}"


@tool
def vsignals_market_quote(keyword: str) -> str:
    """获取股票、指数、ETF的最新行情快照，包含最新收盘价、涨跌幅、市盈率TTM、总市值、换手率及所属行业。keyword可传代码或公司名称。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        symbol = resolve_code(keyword)
        res = invoke("market", "quote", keyword=symbol)
        return _format_res(res)
    except Exception as e:
        return f"查询行情快照失败: {str(e)}"


@tool
def vsignals_market_history(keyword: str, cycle: str = "DayLine", date_range: str = "1Y") -> str:
    """获取股票或指数的历史走势行情。cycle可选: DayLine (日线), WeekLine (周线), MonthLine (月线)。date_range可选: 1M, 3M, 6M, 1Y, 3Y, 5Y。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        symbol = resolve_code(keyword)
        res = invoke("market", "history", keyword=symbol, cycle=cycle, date_range=date_range)
        return _format_res(res)
    except Exception as e:
        return f"查询历史行情失败: {str(e)}"


@tool
def vsignals_finance_statement(keyword: str, statement: str = "income", report_type: str = "年报", period: int = 5) -> str:
    """查询上市公司财务三大表。statement可选: income (利润表), balance (资产负债表), cashflow (现金流量表)。report_type可选: 年报, 季频。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        symbol = resolve_code(keyword)
        res = invoke("finance", "statement", keyword=symbol, statement=statement, report_type=report_type, period=period)
        return _format_res(res)
    except Exception as e:
        return f"查询财务报表失败: {str(e)}"


@tool
def vsignals_finance_risk_scan(keyword: str) -> str:
    """查询上市公司的财务风险扫描结果，识别是否存在财务操纵或财务风险。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        symbol = resolve_code(keyword)
        res = invoke("finance", "risk-scan", keyword=symbol)
        return _format_res(res)
    except Exception as e:
        return f"查询财务风险失败: {str(e)}"


@tool
def vsignals_research_reports(search_word: str, page: int = 1, size: int = 5, group: Optional[str] = None) -> str:
    """搜索券商研究报告信息，包含报告标题、发表时间、研究团队、摘要及原文PDF下载链接。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        kwargs = {
            "search_word": search_word,
            "page": page,
            "size": min(size, 5),
            "group": group,
            "start_date": None,
            "end_date": None,
            "group_id": None,
        }
        res = invoke("research", "reports", **kwargs)
        return _format_res(res)
    except Exception as e:
        return f"查询研究报告失败: {str(e)}"


@tool
def vsignals_exceed_expectation(action: str = "list", stock_code: Optional[str] = None) -> str:
    """查询业绩超一致调高的股票名单或某只股票的具体超预期详情。action可选: list (看名单), detail (看单只股票详情)。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        if action == "detail" and stock_code:
            symbol = resolve_code(stock_code)
            res = invoke("exceed", "detail", stock_code=symbol)
        else:
            res = invoke("exceed", "list", no_detail=False, sw_level1=None)
        return _format_res(res)
    except Exception as e:
        return f"查询超预调名单失败: {str(e)}"


@tool
def vsignals_sw_industry_quote(keyword: str) -> str:
    """一步直达查询申万一/二/三级行业指数行情与涨跌幅。keyword可以传行业名称如'商贸零售'或代码如'801032.SI'。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        res = invoke("industry", "quote", keyword=keyword)
        return _format_res(res)
    except Exception as e:
        return f"查询申万行业行情失败: {str(e)}"


@tool
def vsignals_macro_data(action: str = "list", keyword: Optional[str] = None) -> str:
    """查询宏观经济指标列表或具体指标数据。action可选: list (搜索指标名如'CPI'/'PMI'), data (获取具体指标最新历史数据)。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        if action == "data" and keyword:
            res = invoke("macro", "data", keyword=keyword)
        else:
            res = invoke("macro", "list", keyword=keyword or "")
        return _format_res(res)
    except Exception as e:
        return f"查询宏观数据失败: {str(e)}"


@tool
def vsignals_chanlun_analysis(keyword: str, cycle: str = "DayLine", date_range: str = "1Y") -> str:
    """查询股票或大盘指数的缠论形态分析（分笔、线段、枢纽及买卖点结构）。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        symbol = resolve_code(keyword)
        res = invoke("chanlun", "single", keyword=symbol, cycle=cycle, date_range=date_range)
        return _format_res(res)
    except Exception as e:
        return f"查询缠论分析失败: {str(e)}"


@tool
def vsignals_stock_roll(action: str = "list", list_id: Optional[str] = None) -> str:
    """查询 A 股精选股票榜单。action可选: list (列出所有策略榜单), holdings (看具体榜单的最新持仓明细, 需传 list_id)。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        if action == "holdings" and list_id:
            res = invoke("stock-roll", "holdings", list_id=str(list_id), page=1, size=20)
        else:
            res = invoke("stock-roll", "list", date_range="6M")
        return _format_res(res)
    except Exception as e:
        return f"查询股票榜单失败: {str(e)}"


@tool
def vsignals_company_announcements(code: str, keyword: Optional[str] = None, start_date: Optional[str] = None, end_date: Optional[str] = None) -> str:
    """查询上市公司官方公告。code必填 (可传 '300750.SZ' 或中文公司名如'宁德时代'), 可选 keyword 模糊搜索标题。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        symbol = resolve_code(code)
        today = datetime.now()
        default_end = today.strftime("%Y-%m-%d")
        default_start = today.replace(year=today.year - 1).strftime("%Y-%m-%d")

        kwargs = {
            "code": symbol,
            "type": None,
            "keyword": keyword or "",
            "start": start_date or default_start,
            "end": end_date or default_end,
            "sort_field": "notice_date",
            "sort": 1,
            "page": 1,
            "page_size": 10,
        }
        res = invoke("company-announcement", "search", **kwargs)
        return _format_res(res)
    except Exception as e:
        return f"查询上市公司公告失败: {str(e)}"


@tool
def vsignals_company_public_opinion(code: str, keyword: Optional[str] = None) -> str:
    """查询上市公司的舆情事件与异常风险监控。code 必填如 '000001.SZ' 或中文公司名如'宁德时代'。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        symbol = resolve_code(code)
        kwargs = {
            "code": symbol,
            "keyword": keyword or "",
            "start_date": None,
            "end_date": None,
            "page": 1,
            "page_size": 10,
        }
        res = invoke("company-public-opinion", "list-events", **kwargs)
        return _format_res(res)
    except Exception as e:
        return f"查询公司舆情失败: {str(e)}"


@tool
def vsignals_base_interest_rate(start_date: str, end_date: Optional[str] = None) -> str:
    """查询中国金融市场基础利率（回购加权利率GC/DR, 中债/国开债收益率, 同业存单, 央行公开市场 OMO 投放回笼）。日期格式 YYYY-MM-DD。"""
    if not invoke:
        return "VSignals SDK 未准备就绪"
    try:
        kwargs = {
            "start_date": start_date,
            "end_date": end_date or start_date,
        }
        res = invoke("interest-rate", "base", **kwargs)
        return _format_res(res)
    except Exception as e:
        return f"查询基础利率失败: {str(e)}"


VSIGNALS_TOOLS = [
    vsignals_security_resolve,
    vsignals_market_quote,
    vsignals_market_history,
    vsignals_finance_statement,
    vsignals_finance_risk_scan,
    vsignals_research_reports,
    vsignals_exceed_expectation,
    vsignals_sw_industry_quote,
    vsignals_macro_data,
    vsignals_chanlun_analysis,
    vsignals_stock_roll,
    vsignals_company_announcements,
    vsignals_company_public_opinion,
    vsignals_base_interest_rate,
]
