from typing import Any, Dict, List

import pandas as pd

from backend.data_loader import (
    fetch_ohlcv,
    format_code,
    get_vsignals_scripts_path,
    is_vsignals_configured,
)


def format_security_code(symbol: str) -> str:
    """Normalize security codes before querying the market data source."""
    return format_code(symbol)


def is_market_data_configured() -> bool:
    """Return whether an authenticated external data source is available."""
    return is_vsignals_configured()


def fetch_market_ohlcv(
    symbol: str,
    *,
    start_date: str = None,
    end_date: str = None,
    is_sector: bool = False,
    period: str = "day",
) -> pd.DataFrame:
    """
    Fetch raw OHLCV bars.

    This is the canonical raw-data entrypoint for service and strategy layers.
    The legacy `backend.data_loader.fetch_ohlcv` remains the implementation
    adapter until the VSignals client is fully isolated.
    """
    return fetch_ohlcv(
        symbol,
        start_date=start_date,
        end_date=end_date,
        is_sector=is_sector,
        period=period,
    )


def search_securities(keyword: str) -> Dict[str, Any]:
    """Search securities from VSignals when available, with local fallbacks."""
    keyword = keyword.strip()
    if not keyword:
        return {"success": False, "data": []}

    if not is_market_data_configured():
        return {
            "success": True,
            "data": [
                {"code": "600519.SH", "name": "贵州茅台"},
                {"code": "300750.SZ", "name": "宁德时代"},
                {"code": "000002.SZ", "name": "万科A"},
            ],
        }

    try:
        import sys

        scripts_path = str(get_vsignals_scripts_path())
        if scripts_path not in sys.path:
            sys.path.append(scripts_path)
        from vsignals_client import VSignalsClient

        payload = VSignalsClient().global_search(keyword)
        data: List[Dict[str, Any]] = payload.get("data", [])
        return {
            "success": True,
            "data": [
                {"code": item.get("code", ""), "name": item.get("name", "")}
                for item in data[:10]
            ],
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def resolve_security_profile(symbol: str) -> Dict[str, Any]:
    """Resolve display name and ShenWan sector metadata for a security."""
    symbol = symbol.strip()
    if not symbol:
        return {"success": False, "error": "Symbol is required"}

    formatted_symbol = format_security_code(symbol)

    if not is_market_data_configured():
        presets = {
            "600519": {
                "name": "贵州茅台",
                "sector_code": "801120.SI",
                "sector_name": "食品饮料-饮料制造",
            },
            "300750": {
                "name": "宁德时代",
                "sector_code": "801730.SI",
                "sector_name": "电力设备-电池",
            },
            "000002": {
                "name": "万科A",
                "sector_code": "801180.SI",
                "sector_name": "房地产-房地产开发",
            },
            "600036": {
                "name": "招商银行",
                "sector_code": "801780.SI",
                "sector_name": "银行-国有大型银行",
            },
        }
        clean_code = symbol.split(".")[0]
        if clean_code in presets:
            preset = presets[clean_code]
            return {
                "success": True,
                "symbol": clean_code,
                "name": preset["name"],
                "sector_code": preset["sector_code"],
                "sector_name": preset["sector_name"],
            }
        return {
            "success": True,
            "symbol": symbol,
            "name": f"未认证股票_{clean_code}",
            "sector_code": "801120.SI",
            "sector_name": "食品饮料-饮料制造",
        }

    try:
        import sys

        scripts_path = str(get_vsignals_scripts_path())
        if scripts_path not in sys.path:
            sys.path.append(scripts_path)
        from vsignals_client import VSignalsClient

        client = VSignalsClient()
        security = client.resolve_security(formatted_symbol)
        secu_code = security.get("code", formatted_symbol)
        secu_name = security.get("name", symbol)

        industry = client.get_security_industry(secu_code)
        levels = industry.get("levels", [])
        level1_name = industry.get("level1", "")
        level2_name = industry.get("level2", "")
        level1_code = levels[0]["code"] if len(levels) > 0 else "801120.SI"
        level2_code = levels[1]["code"] if len(levels) > 1 else level1_code
        sector_name = (
            f"{level1_name}-{level2_name}"
            if level1_name and level2_name
            else (level1_name or "未分类")
        )

        return {
            "success": True,
            "symbol": secu_code,
            "name": secu_name,
            "sector_code": level2_code,
            "sector_name": sector_name,
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}
