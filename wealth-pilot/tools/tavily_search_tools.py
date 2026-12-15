import json
from langchain_core.tools import tool
import config

try:
    from tavily import TavilyClient
except ImportError:
    TavilyClient = None


@tool
def tavily_web_search(query: str, max_results: int = 3) -> str:
    """使用 Tavily Search 搜索引擎在全球互联网搜索实时新闻、科技动态、社会热点、技术文档或综合信息。"""
    api_key = config.TAVILY_API_KEY
    if not api_key:
        return "Tavily API Key 未配置"

    if TavilyClient:
        try:
            client = TavilyClient(api_key=api_key)
            num_results = min(max_results or 3, 3)
            response = client.search(query=query, max_results=num_results)
            results = []
            for item in response.get("results", [])[:3]:
                content = item.get("content", "")
                if len(content) > 300:
                    content = content[:300] + "..."
                results.append({
                    "title": item.get("title"),
                    "url": item.get("url"),
                    "content": content,
                    "score": item.get("score")
                })
            return json.dumps(results, ensure_ascii=False)
        except Exception as e:
            return f"Tavily 搜索执行失败: {str(e)}"
    else:
        return "Tavily Python SDK 未安装"


TAVILY_TOOLS = [
    tavily_web_search,
]
