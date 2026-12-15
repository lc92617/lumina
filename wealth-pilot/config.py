"""全局配置唯一真相源。

所有与环境、连接、凭据、外部端点相关的配置都集中在此文件：
- 值来自 app.env / 进程环境变量，均由本文件统一读取；
- 业务代码一律 `from config import ...` 或 `from app.config import ...`，不得自行 os.getenv / 硬编码；
- app/config.py 仅做 re-export，不重复读取环境变量。
"""
import os
import random
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / "app.env"
if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE)
else:
    load_dotenv()


def _env(name: str, default: str = "") -> str:
    # 空值等同于未配置：回退默认值，避免 app.env 中留空键意外覆盖默认行为。
    return (os.getenv(name) or default).strip()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw and raw.strip() else default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw and raw.strip() else default


def _env_list(name: str, fallback: str = "") -> list[str]:
    raw = os.getenv(name) or fallback
    return [item.strip() for item in raw.split(",") if item.strip()]


# ── 服务 ───────────────────────────────────────────
PORT = _env_int("PORT", 8000)
HOST = _env("HOST", "0.0.0.0")

# ── 数据库 ─────────────────────────────────────────
_RAW_DATABASE_URL = _env("DATABASE_URL")

# 程序使用同步 create_engine（见 app/models.py），异步驱动前缀会触发 MissingGreenlet。
# 按程序实际引擎归一化驱动前缀：aiomysql/asyncmy -> pymysql。
# 这样配置里写异步或同步前缀都能用，连接信息（user/password/host/port/db/charset）原样保留。
DATABASE_URL = (
    _RAW_DATABASE_URL
    .replace("mysql+aiomysql", "mysql+pymysql")
    .replace("mysql+asyncmy", "mysql+pymysql")
)

# ── Redis 读缓存（与 indu 同实例，DB + KEY_PREFIX 双重隔离）──
REDIS_HOST = _env("REDIS_HOST")
REDIS_PORT = _env_int("REDIS_PORT", 6379)
REDIS_DB = _env_int("REDIS_DB", 0)
REDIS_PASSWORD = _env("REDIS_PASSWORD")
REDIS_KEY_PREFIX = _env("REDIS_KEY_PREFIX", "wealth:cache")

# ── 认证与用户限制 ──────────────────────────────────
MAX_STOCKS = _env_int("MAX_STOCKS", 15)
WEALTH_PILOT_PROXY_KEY = _env("WEALTH_PILOT_PROXY_KEY")
WEALTH_PILOT_TENANT_ID = _env_int("WEALTH_PILOT_TENANT_ID", -1)
USE_CACHE = _env_bool("USE_CACHE", False)

# ── VSignals 连接 ──────────────────────────────────
VSIGNALS_API = _env("VSIGNALS_API", "https://api.vsignals.cn/dbapi")
# 网站主机地址：以下 6 个 www 端点的唯一真相源，换域名只需改这一处。
VSIGNALS_WEB_BASE = _env("VSIGNALS_WEB_BASE", "https://www.vsignals.cn").rstrip("/")
VSIGNALS_SKILL_DIR = _env("VSIGNALS_SKILL_DIR", str(BASE_DIR / "vsignals" / ".agents" / "skills" / "vsignals"))
# 遗留数据源：hypz 展示页内嵌 const DATA 行业配置，仅供 /strategy/sync 手动同步使用；
# 主链路推荐行业已改走 VSignals live 行业配置（fetch_allocation）。
INDUSTRY_STRATEGY_URL = _env("INDUSTRY_STRATEGY_URL", "http://124.220.49.125/hypz/")

# VSignals 数据服务端点：默认从 VSIGNALS_WEB_BASE 拼接；
# 仍保留独立环境变量，便于单独覆盖某个端点（如 PAT 走独立域名）。
VSIGNALS_MCP_QUERY_URL = _env(
    "VSIGNALS_MCP_QUERY_URL", VSIGNALS_WEB_BASE + "/dataapi/ai_skill_api/gildata/mcp_query"
)
VSIGNALS_SEARCH_TOOL_URL = _env(
    "VSIGNALS_SEARCH_TOOL_URL", VSIGNALS_WEB_BASE + "/dataapi/ai_skill_api/app_api/search-tool"
)
VSIGNALS_FINANCE_SEARCH_URL = _env(
    "VSIGNALS_FINANCE_SEARCH_URL", VSIGNALS_WEB_BASE + "/dataapi/ai_skill_api/app_api/finance-search"
)
VSIGNALS_PAT_URL = _env("VSIGNALS_PAT_URL", VSIGNALS_WEB_BASE + "/auth_api/auth/pat")
VSIGNALS_INDUSTRY_ALLOCATION_PAGE = _env(
    "VSIGNALS_INDUSTRY_ALLOCATION_PAGE", VSIGNALS_WEB_BASE + "/index/industry-allocation-new"
)
VSIGNALS_TECHMASTER_SOURCE_URL = _env(
    "VSIGNALS_TECHMASTER_SOURCE_URL",
    VSIGNALS_WEB_BASE + "/company/home/analysis-list/stock/analysis-list/{symbol}#tech-master",
)

# ── 第三方数据端点（原散落在各 service 内）──────────
DATAYES_URL = _env("DATAYES_URL", "https://gw.datayes.com/aladdin_llm_mgmt/invoke?apiNameEn=research_search")
TAVILY_SEARCH_URL = _env("TAVILY_SEARCH_URL", "https://api.tavily.com/search")
TENCENT_KLINE_URL = _env("TENCENT_KLINE_URL", "http://web.ifzq.gtimg.cn/appstock/app/fqkline/get")
WESTOCK_PROXY_URL = _env("WESTOCK_PROXY_URL", "https://proxy.finance.qq.com/cgi/cgi-bin/openai/openclaw/proxy")
WESTOCK_NEWS_URL = _env("WESTOCK_NEWS_URL", "http://ifzq.gtimg.cn/appstock/news/info/search")
WESTOCK_NOTICE_URL = _env("WESTOCK_NOTICE_URL", "http://ifzq.gtimg.cn/appstock/news/noticeList/searchByType")
WESTOCK_REPORT_URL = _env("WESTOCK_REPORT_URL", "http://ifzq.gtimg.cn/appstock/app/investRate/getReport")
SINA_QUOTE_URL = _env("SINA_QUOTE_URL", "https://hq.sinajs.cn/list=")
SINA_REFERER = _env("SINA_REFERER", "https://finance.sina.com.cn")
TENCENT_QUOTE_URL = _env("TENCENT_QUOTE_URL", "https://qt.gtimg.cn/q=")
TENCENT_STOCKAPP_REFERER = _env("TENCENT_STOCKAPP_REFERER", "https://stockapp.finance.qq.com/")
SINA_MONEY_FLOW_URL = _env("SINA_MONEY_FLOW_URL", "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/MoneyFlow.ssl_qsfx_zjlrqs?")
EASTMONEY_REFERER = _env("EASTMONEY_REFERER", "https://quote.eastmoney.com/")
EASTMONEY_QUOTE_URL = _env("EASTMONEY_QUOTE_URL", "https://push2.eastmoney.com/api/qt/stock/get?")
EASTMONEY_FLOW_URL = _env("EASTMONEY_FLOW_URL", "https://push2his.eastmoney.com/api/qt/stock/fflow/daykline/get?")
EASTMONEY_COMPANY_SEARCH_URL = _env("EASTMONEY_COMPANY_SEARCH_URL", "https://data.eastmoney.com/dataapi/search/company")
BAIDU_RELATED_BLOCK_URL = _env("BAIDU_RELATED_BLOCK_URL", "https://finance.pae.baidu.com/api/getrelatedblock?")

# ── API Keys / 凭据 ────────────────────────────────
VSIGNALS_ACCOUNT = _env("VSIGNALS_ACCOUNT")
VSIGNALS_PASSWORD = _env("VSIGNALS_PASSWORD")
VSIGNALS_API_KEY = _env("VSIGNALS_API_KEY")
VSIGNALS_JWT_TOKEN = _env("VSIGNALS_JWT_TOKEN")
VSIGNALS_SESSION_PATH = _env("VSIGNALS_SESSION_PATH")
VSIGNALS_APIKEY_PATH = _env("VSIGNALS_APIKEY_PATH")
TENCENT_NEWS_API_KEY = _env("TENCENT_NEWS_API_KEY")
TAVILY_API_KEY = _env("TAVILY_API_KEY") or _env("TAVILY_KEY")
TAVILY_DOMESTIC_WHITELIST_ENABLED = _env_bool("TAVILY_DOMESTIC_WHITELIST_ENABLED", False)
DATAYES_TOKEN = _env("DATAYES_TOKEN")
DATAYES_BACKUP_TOKEN = _env("DATAYES_BACKUP_TOKEN")
WESTOCK_TOKEN = _env("WESTOCK_TOKEN", "99359fcc033b30b5f33a5c825ad9de81fd66a6337781834040af835a2099a553")

# DeepSeek LLM configuration (SenseNova names retained as compatibility aliases)
keys_str = _env("DEEPSEEK_API_KEYS") or _env("DEEPSEEK_API_KEY") or _env("SENSENOVA_API_KEYS")
SENSENOVA_API_KEYS = [k.strip() for k in keys_str.split(",") if k.strip()]
SENSENOVA_API_KEY = SENSENOVA_API_KEYS[0] if SENSENOVA_API_KEYS else _env("OPENAI_API_KEY")
# Keep interactive chat traffic separate from report generation. Prefer the
# dedicated chat key, then the service-level single key, then the second pool
# key so existing deployments can opt in without changing report behavior.
CHAT_SENSENOVA_API_KEY = (
    _env("DEEPSEEK_API_KEY")
    or _env("CHAT_SENSENOVA_API_KEY")
    or _env("SENSENOVA_API_KEY")
    or (SENSENOVA_API_KEYS[1] if len(SENSENOVA_API_KEYS) > 1 else SENSENOVA_API_KEY)
)
CHAT_SENSENOVA_API_KEYS = list(dict.fromkeys(
    k.strip() for k in _env("CHAT_SENSENOVA_API_KEYS", CHAT_SENSENOVA_API_KEY).split(",") if k.strip()
))
CHAT_SENSENOVA_API_KEY = CHAT_SENSENOVA_API_KEYS[0] if CHAT_SENSENOVA_API_KEYS else SENSENOVA_API_KEY
SENSENOVA_BASE_URL = _env("DEEPSEEK_BASE_URL") or _env("OPENAI_API_BASE", "https://api.deepseek.com")
OPENAI_API_KEY = SENSENOVA_API_KEY
OPENAI_API_BASE = SENSENOVA_BASE_URL
MODEL_NAME = _env("MODEL_NAME", "deepseek-flash")
REASONING_EFFORT = _env("REASONING_EFFORT", "none")

# 技术大师后端 LLM（原散落在 techmaster/backend/llm_client.py）
LLM_API_URL = _env("LLM_API_URL", "https://token.sensenova.cn/v1/chat/completions")
LLM_API_KEY = _env("LLM_API_KEY")
LLM_MODEL = _env("LLM_MODEL", "sensenova-6.7-flash-lite")

# Legacy Anthropic / Agent Flags
CLAUDE_AGENT_ENABLED = _env_bool("CLAUDE_AGENT_ENABLED", False)
CLAUDE_AGENT_TIMEOUT = _env_int("CLAUDE_AGENT_TIMEOUT", 5)
SENSENOVA_ANTHROPIC_BASE_URL = SENSENOVA_BASE_URL
SENSENOVA_ANTHROPIC_MODEL = MODEL_NAME

# AI Chat configuration
CHAT_MAX_HISTORY = _env_int("CHAT_MAX_HISTORY", 20)
CHAT_MAX_TOKENS = _env_int("CHAT_MAX_TOKENS", 1500)
CHAT_TEMPERATURE = _env_float("CHAT_TEMPERATURE", 0.7)

# Skills Directory fallback（默认指向项目内置目录，消除硬编码 macOS 路径）
TENCENT_NEWS_SKILL_DIR = _env("TENCENT_NEWS_SKILL_DIR", str(BASE_DIR / "vsignals" / ".agents" / "skills" / "tencent-news"))
TENCENT_WEATHER_SKILL_DIR = _env("TENCENT_WEATHER_SKILL_DIR", str(BASE_DIR / "vsignals" / ".agents" / "skills" / "tencent-weather"))

# Templates & Static
TEMPLATES_DIR = BASE_DIR / "app" / "templates"
STATIC_DIR = BASE_DIR / "static"

def get_next_sensenova_key(attempt: int = 0) -> str:
    """兼容旧调用：从通用池随机取 Key。"""
    del attempt
    return random.choice(SENSENOVA_API_KEYS) if SENSENOVA_API_KEYS else OPENAI_API_KEY


def get_sensenova_key_candidates(chat: bool = False) -> list[str]:
    """返回随机排序的候选 Key，用于请求级负载均衡和 429 故障转移。"""
    pool = CHAT_SENSENOVA_API_KEYS if chat else SENSENOVA_API_KEYS
    return random.sample(pool, len(pool)) if pool else []


def get_random_chat_sensenova_key() -> str:
    """从 AI 对话专用池随机取 Key。"""
    candidates = get_sensenova_key_candidates(chat=True)
    return candidates[0] if candidates else CHAT_SENSENOVA_API_KEY

def rotate_sensenova_key():
    """兼容旧调用；请求级候选列表已随机排序，无需维护全局游标。"""
    return None
