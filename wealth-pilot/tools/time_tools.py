import json
import datetime
import zoneinfo
from typing import Optional
from langchain_core.tools import tool

WEEKDAYS = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

TZ_ALIASES = {
    "北京时间": "Asia/Shanghai",
    "中国时间": "Asia/Shanghai",
    "上海": "Asia/Shanghai",
    "北京": "Asia/Shanghai",
    "香港": "Asia/Hong_Kong",
    "台北": "Asia/Taipei",
    "东京": "Asia/Tokyo",
    "日本": "Asia/Tokyo",
    "首尔": "Asia/Seoul",
    "韩国": "Asia/Seoul",
    "伦敦": "Europe/London",
    "英国": "Europe/London",
    "纽约": "America/New_York",
    "美东": "America/New_York",
    "旧金山": "America/Los_Angeles",
    "美西": "America/Los_Angeles",
    "洛杉矶": "America/Los_Angeles",
    "芝加哥": "America/Chicago",
    "巴黎": "Europe/Paris",
    "柏林": "Europe/Berlin",
    "法兰克福": "Europe/Berlin",
    "悉尼": "Australia/Sydney",
    "墨尔本": "Australia/Melbourne",
    "新加坡": "Asia/Singapore",
    "迪拜": "Asia/Dubai",
    "UTC": "UTC",
    "gmt": "UTC"
}


@tool
def get_current_time(location_or_timezone: Optional[str] = "Asia/Shanghai") -> str:
    """获取系统或指定城市/时区的当前精确日期、时间、星期与时区偏移。location_or_timezone 可传'Asia/Shanghai'、'北京时间'、'纽约'、'东京'、'UTC'等。"""
    try:
        query_tz = (location_or_timezone or "Asia/Shanghai").strip()
        tz_key = TZ_ALIASES.get(query_tz, query_tz)

        try:
            tz = zoneinfo.ZoneInfo(tz_key)
        except Exception:
            tz = zoneinfo.ZoneInfo("Asia/Shanghai")
            tz_key = "Asia/Shanghai"

        now = datetime.datetime.now(tz)
        res = {
            "formatted": now.strftime("%Y-%m-%d %H:%M:%S"),
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "weekday": WEEKDAYS[now.weekday()],
            "timezone": tz_key,
            "utc_offset": now.strftime("%z")
        }
        return json.dumps(res, ensure_ascii=False)
    except Exception as e:
        return f"获取时间失败: {str(e)}"


TIME_TOOLS = [
    get_current_time
]
