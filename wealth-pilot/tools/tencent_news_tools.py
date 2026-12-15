import subprocess
from typing import Optional
from langchain_core.tools import tool
import config

TCENT_NEWS_SCRIPT = f"{config.TENCENT_NEWS_SKILL_DIR}/scripts/run-cli.sh"


def _run_tencent_news_cli(cmd_args: list[str]) -> str:
    try:
        res = subprocess.run(
            ["sh", TCENT_NEWS_SCRIPT] + cmd_args,
            cwd=config.TENCENT_NEWS_SKILL_DIR,
            capture_output=True,
            text=True,
            timeout=15
        )
        if res.returncode == 0:
            return res.stdout.strip()
        return f"腾讯新闻 CLI 返回错误: {res.stderr.strip() or res.stdout.strip()}"
    except Exception as e:
        return f"调用腾讯新闻失败: {str(e)}"


@tool
def tencent_hot_news() -> str:
    """获取腾讯新闻24小时热点新闻排行榜。"""
    return _run_tencent_news_cli(["hot"])


@tool
def tencent_news_briefing(type: str = "morning") -> str:
    """获取腾讯新闻早报或晚报。type可选: morning (早报), evening (晚报)。"""
    if type == "evening":
        return _run_tencent_news_cli(["evening"])
    return _run_tencent_news_cli(["morning"])


@tool
def tencent_search_news(query: str, limit: int = 5) -> str:
    """搜索腾讯新闻最新资讯。query为搜索关键词，limit为最多返回条数（默认5）。"""
    return _run_tencent_news_cli(["search", query, "--limit", str(limit)])


@tool
def tencent_fact_check(query: str) -> str:
    """使用腾讯新闻'较真查证'功能，对网络传言、谣言或流行说法进行求证与事实核查。"""
    return _run_tencent_news_cli(["jiaozhen", query])


TENCENT_NEWS_TOOLS = [
    tencent_hot_news,
    tencent_news_briefing,
    tencent_search_news,
    tencent_fact_check,
]
