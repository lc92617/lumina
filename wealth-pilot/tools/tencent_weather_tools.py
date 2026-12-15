import subprocess
from typing import Optional
from langchain_core.tools import tool
import config

TCENT_WEATHER_SCRIPT = f"{config.TENCENT_WEATHER_SKILL_DIR}/scripts/run-cli.sh"

CITY_ADCODES = {
    "北京": "110000", "北京市": "110000",
    "上海": "310000", "上海市": "310000",
    "广州": "440100", "广州市": "440100",
    "深圳": "440300", "深圳市": "440300",
    "杭州": "330100", "杭州市": "330100",
    "成都": "510100", "成都市": "510100",
    "武汉": "420100", "武汉市": "420100",
    "南京": "320100", "南京市": "320100",
    "重庆": "500000", "重庆市": "500000",
    "西安": "610100", "西安市": "610100",
    "苏州": "320500", "苏州市": "320500",
    "天津": "120000", "天津市": "120000",
    "长沙": "430100", "长沙市": "430100",
    "郑州": "410100", "郑州市": "410100",
    "青岛": "370200", "青岛市": "370200",
    "宁波": "330200", "宁波市": "330200",
    "厦门": "350200", "厦门市": "350200",
    "福州": "350100", "福州市": "350100",
    "合肥": "340100", "合肥市": "340100",
    "济南": "370100", "济南市": "370100",
    "哈尔滨": "230100", "哈尔滨市": "230100",
    "沈阳": "210100", "沈阳市": "210100",
    "大连": "210200", "大连市": "210200",
    "长春": "220100", "长春市": "220100",
    "昆明": "530100", "昆明市": "530100",
    "贵阳": "520100", "贵阳市": "520100",
    "南宁": "450100", "南宁市": "450100",
    "太原": "140100", "太原市": "140100",
    "石家庄": "130100", "石家庄市": "130100",
    "兰州": "620100", "兰州市": "620100",
    "海口": "460100", "海口市": "460100",
    "三亚": "460200", "三亚市": "460200",
    "乌鲁木齐": "650100",
    "银川": "640100",
    "西宁": "630100",
    "拉萨": "540100",
    "呼和浩特": "150100",
}


@tool
def tencent_get_weather(location: str = "北京") -> str:
    """查询指定城市或地区的实况天气与未来天气预报。location可传中文城市名（如'北京'、'深圳'、'上海'）或6位Adcode区划代码。"""
    adcode = CITY_ADCODES.get(location)
    if not adcode:
        if location.isdigit() and len(location) == 6:
            adcode = location
        else:
            adcode = "110000"  # Default Beijing

    try:
        res = subprocess.run(
            ["sh", TCENT_WEATHER_SCRIPT, "weather", "--adcode", adcode],
            cwd=config.TENCENT_WEATHER_SKILL_DIR,
            capture_output=True,
            text=True,
            timeout=15
        )
        if res.returncode == 0:
            return res.stdout.strip()
        return f"查询天气 CLI 返回错误: {res.stderr.strip() or res.stdout.strip()}"
    except Exception as e:
        return f"查询天气失败: {str(e)}"


TENCENT_WEATHER_TOOLS = [
    tencent_get_weather,
]
