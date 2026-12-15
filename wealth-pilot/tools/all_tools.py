from tools.vsignals_tools import VSIGNALS_TOOLS
from tools.tencent_news_tools import TENCENT_NEWS_TOOLS
from tools.tencent_weather_tools import TENCENT_WEATHER_TOOLS
from tools.tavily_search_tools import TAVILY_TOOLS
from tools.time_tools import TIME_TOOLS
from tools.kline_tools import KLINE_TOOLS
from tools.chart_tools import CHART_TOOLS
from tools.report_tools import REPORT_TOOLS

ALL_TOOLS = (
    REPORT_TOOLS +
    VSIGNALS_TOOLS +
    TENCENT_NEWS_TOOLS +
    TENCENT_WEATHER_TOOLS +
    TAVILY_TOOLS +
    TIME_TOOLS +
    KLINE_TOOLS +
    CHART_TOOLS
)
