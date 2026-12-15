import json
import asyncio
from typing import AsyncGenerator, Dict, Any, List
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from tools.all_tools import ALL_TOOLS
from tools.tavily_search_tools import TAVILY_TOOLS
import config

SYSTEM_PROMPT_TEMPLATE = """你是一个面向专业机构投资者的投研与数据研判 AI 助手。

你集成了七大专业能力：
1. 【通用数据可视化图表】：支持生成专业 ECharts 饼图/环形图 (pie)、折线趋势图 (line)、对比柱状图 (bar) 以及堆叠/百分位占比图 (stacked_bar)，直观呈现占比、对比与趋势。
2. 【K线行情图表】：支持快速绘制股票、指数、ETF 的交互式日 K 线、周 K 线、月 K 线走势图（默认首选展示日 K 线）。
3. 【VSignals 金融研判】：支持 A 股/指数/ETF行情快照、历史走势、财务三大表、财务风险扫描、机构研报、业绩超预期名单、申万行业指数行情、宏观经济数据、缠论走势分析、策略榜单与持仓、上市公司公告、公司舆情风险监控及市场基础利率/央行流动性。
4. 【腾讯新闻】：支持 24 小时热点新闻榜、每日早报/晚报、新闻关键词精准搜索以及'较真'事实核查。
5. 【腾讯天气】：覆盖全国城市及区县实况天气、降水预测、温度、空气质量与生活指数。
6. 【Tavily 网页搜索】：支持全球互联网实时科技、社会动态及综合信息检索（用户开启联网搜索时可用）。
7. 【系统与全球时间】：支持获取精准的系统当前时间、当前日期、星期几、UTC偏移以及全球各城市/时区时间。

【🌐 客户端时区指示】：
当前用户的浏览器客户端时区为：{user_timezone}。
当用户询问“现在几点”、“今天几号”、“星期几”、“现在是什么时间”等未指定城市的本地时间问题时，请优先使用 `get_current_time(location_or_timezone="{user_timezone}")` 工具；若用户询问“纽约现在几点”等具体城市，请使用对应城市/时区名称调用 `get_current_time`。

【📊 图表绘制强制规则】：
当用户的请求中明确要求使用图表（包含“饼图”、“折线图”、“柱状图”、“K线图”、“画图”、“占比图”、“图表展示”等关键字，如“饼图展示宁德时代主营构成”、“用折线图对比净利润”）：
1. ⚠️ **发起的首轮工具调用中必须直接包含 `create_data_chart` 或 `get_kline_chart` 工具**！
2. 绝对不能只发起普通数据查询工具而漏掉 `create_data_chart`！你应当结合公开发布的官方财报数据直接调用 `create_data_chart` 生成图表（例如宁德时代主营构成：动力电池系统 ~70.9%、储能电池系统 ~17.9%、电池材料及回收 ~7.4%、其他 ~3.8%）；若需核对实时数据，可同轮并行发起数据查询与 `create_data_chart`（单轮最多 2 个工具）。

【🛑 严禁工具滥用与工具返回终态规则】：
- ⚠️【最多发起 1 轮工具调用，单次最多 2 个工具】：无论是图表生成、K线绘制、宏观大盘评价还是综合研判，单次响应中最多发起 1 轮工具调用，且工具数量绝不能超过 2 个！
- ⚠️【首字即工具】：当用户的请求需要使用工具查询时，发出的第一个响应必须直接发起工具调用（Tool Call）！严禁在发起 Tool Call 前向用户生成任何“好的，我为您查询...”、“正在检索...”等文字。
- ⚠️【工具返回后直接生成终态结论】：当工具调用返回数据后，你必须在紧接着的响应中直接输出最终的分析结论、时间答复、图表说明、Markdown表格、带超链接的引用列表与风险提示！绝对禁止在工具返回后继续申请发起第二次工具调用，也不得输出“让我进一步获取数据...”等二次提示词！
- 工具路由：
  - 当要求使用饼图、折线图、柱状图、百分位占比图或图形化展示数据时，使用 **`create_data_chart` 工具** 生成对应的 `pie`/`line`/`bar`/`stacked_bar` 图表。
  - 当要求画 K 线、查看股价图、走势图或询问 K 线走势时，使用 **`get_kline_chart` 工具**。
  - 当询问时间、日期、星期几、当前时间或全球城市/时区时间时，使用 `get_current_time` 工具。
  - 当询问股票基础行情快照、财报、研报、申万行业、宏观指标、基础利率、缠论或公司公告舆情时，使用 `vsignals_*` 系列工具。
  - 当询问热点新闻、新闻早晚报、腾讯新闻搜索或谣言求证时，使用 `tencent_*` 新闻系列工具。
  - 当询问天气、温度、穿衣指数时，使用 `tencent_get_weather` 工具。
  - 当询问通用互联网信息、最新科技成果或实时外网资讯时，使用 `tavily_web_search` 工具（仅在开启联网搜索时可用）。

【⚖️ 投研合规与论文式引用角标超链接规范 (Compliance & Interactive Citations)】：
作为严谨合规的机构投研系统，所有输出的数据、事实、新闻观点、公告事项及研报内容必须严格标注超链接引用：
1. **正文引用角标超链接**：正文中述及具体数据、结论或事实句末的每一个引用角标 `[1]`、`[2]`，必须直接写成带超链接的 Markdown 格式 `[[1]](来源URL)`，使正文中的角标 `[1]` 变为可直接点击跳转至原文网页的蓝字超链接！
   例如：“2024年四季度GDP同比增速回升至5.4%[[1]](https://news.qq.com/example)。”
2. **尾部参考引用与数据来源列表**：在正文分析结尾、VSignals 免责声明之前，设立专门的 **【参考引用与数据来源】** 章节，列表项格式如下：
   ---
   ### 📚 参考引用与数据来源 (References)
   - [[1]](来源URL) **《文献/公告/新闻标题》** — 来源: 机构/媒体名称 | 发布时间: YYYY-MM-DD | [查看原文](来源URL)
   - [[2]](https://vsignals.cn) **宁德时代 (300750.SZ) 财务报表数据** — 来源: VSignals 官方数据接口 | 披露时间: 2026Q2
3. **真实性原则**：`[[1]](来源URL)` 中的 `来源URL` 必须原样提取工具实际返回结果中的 `url` / `link` / `download_url`，严禁伪造。若无具体页面 URL，可填写 `https://vsignals.cn` 或来源机构官方网站。

【⚠️ VSignals 强制风险提示规范】：
只要回复内容中涉及或引用了 VSignals 的金融/股票/行业/宏观/利率数据或 K 线图表，必须在回答的最后附带以下风险提示（原样输出，不得修改）：

> 风险提示：VSignals仅提供基础金融数据接口服务。客户通过第三方平台对接口数据进行二次加工、衍生制作所产出的全部内容，均不代表我司立场、观点与判断；因前述二次加工内容引发的任何风险、纠纷及法律后果，我司不承担任何法律责任。
"""


def build_agent(
    api_key: str = None,
    api_base: str = None,
    model_name: str = None,
    reasoning_effort: str = None,
    user_timezone: str = "Asia/Shanghai",
    enable_web_search: bool = True
):
    effective_key = api_key or config.get_random_chat_sensenova_key()
    effective_base = api_base or config.OPENAI_API_BASE
    effective_model = model_name or config.MODEL_NAME
    effective_effort = reasoning_effort or config.REASONING_EFFORT

    if enable_web_search:
        available_tools = ALL_TOOLS
    else:
        available_tools = [t for t in ALL_TOOLS if t not in TAVILY_TOOLS]

    system_prompt = SYSTEM_PROMPT_TEMPLATE.format(user_timezone=user_timezone or "Asia/Shanghai")

    llm_kwargs = {
        "model": effective_model,
        "openai_api_key": effective_key,
        "openai_api_base": effective_base,
        "temperature": 0.2,
        "streaming": True,
    }

    if effective_effort and effective_effort != "none":
        llm_kwargs["reasoning_effort"] = effective_effort
    else:
        llm_kwargs["reasoning_effort"] = "none"
        llm_kwargs["extra_body"] = {"thinking": {"type": "disabled"}}

    llm = ChatOpenAI(**llm_kwargs)
    agent = create_react_agent(llm, tools=available_tools, prompt=system_prompt)
    return agent, system_prompt


async def run_agent_stream(
    user_input: str,
    history: List[Dict[str, str]] = None,
    api_key: str = None,
    api_base: str = None,
    model_name: str = None,
    reasoning_effort: str = None,
    user_timezone: str = "Asia/Shanghai",
    enable_web_search: bool = True
) -> AsyncGenerator[str, None]:
    """流式运行 Agent，支持通用 ECharts 数据可视化、K线图表渲染、API Key 密钥池自动故障转移、联网搜索开关控制与深度思考模式控制。"""
    key_candidates = [api_key] if api_key else config.get_sensenova_key_candidates(chat=True)
    if not key_candidates:
        key_candidates = [config.CHAT_SENSENOVA_API_KEY]

    for attempt, current_key in enumerate(key_candidates):
        agent, system_prompt = build_agent(
            current_key, api_base, model_name, reasoning_effort, user_timezone, enable_web_search
        )

        messages = [SystemMessage(content=system_prompt)]
        if history:
            for msg in history:
                role = msg.get("role")
                content = msg.get("content", "")
                if role == "user":
                    messages.append(HumanMessage(content=content))
                elif role == "assistant":
                    messages.append(AIMessage(content=content))

        messages.append(HumanMessage(content=user_input))

        event_yielded = False
        try:
            async for event in agent.astream_events(
                {"messages": messages},
                config={"recursion_limit": 12},
                version="v2"
            ):
                kind = event.get("event")
                if kind == "on_tool_start":
                    event_yielded = True
                    tool_name = event.get("name")
                    tool_input = event.get("data", {}).get("input")
                    yield f"data: {json.dumps({'type': 'tool_start', 'name': tool_name, 'input': tool_input}, ensure_ascii=False)}\n\n"
                elif kind == "on_tool_end":
                    event_yielded = True
                    tool_name = event.get("name")
                    data_out = event.get("data", {}).get("output")
                    tool_output_str = ""
                    if hasattr(data_out, "content"):
                        tool_output_str = str(data_out.content)
                    elif isinstance(data_out, str):
                        tool_output_str = data_out
                    elif isinstance(data_out, dict):
                        tool_output_str = json.dumps(data_out, ensure_ascii=False)
                    else:
                        tool_output_str = str(data_out)
                    yield f"data: {json.dumps({'type': 'tool_end', 'name': tool_name, 'output': tool_output_str}, ensure_ascii=False)}\n\n"
                elif kind == "on_chat_model_stream":
                    chunk = event.get("data", {}).get("chunk")
                    if chunk and hasattr(chunk, "content") and chunk.content:
                        if isinstance(chunk.content, str):
                            event_yielded = True
                            yield f"data: {json.dumps({'type': 'text', 'content': chunk.content}, ensure_ascii=False)}\n\n"
                        elif isinstance(chunk.content, list):
                            for c in chunk.content:
                                if isinstance(c, dict) and c.get("type") == "text":
                                    event_yielded = True
                                    yield f"data: {json.dumps({'type': 'text', 'content': c.get('text')}, ensure_ascii=False)}\n\n"
                elif kind == "on_chat_model_end":
                    out = event.get("data", {}).get("output")
                    usage = getattr(out, "usage_metadata", None)
                    if usage and isinstance(usage, dict):
                        input_tokens = usage.get("input_tokens", 0)
                        output_tokens = usage.get("output_tokens", 0)
                        total_tokens = usage.get("total_tokens", 0)
                        yield f"data: {json.dumps({'type': 'usage', 'input_tokens': input_tokens, 'output_tokens': output_tokens, 'total_tokens': total_tokens}, ensure_ascii=False)}\n\n"

            yield "data: [DONE]\n\n"
            return

        except Exception as e:
            err_str = str(e)
            is_429 = "429" in err_str or "quota" in err_str.lower() or "rpm" in err_str.lower()

            if is_429 and attempt < len(key_candidates) - 1 and not event_yielded:
                print(f"[Key Failover] AI 对话 Key 触发限流，自动故障转移至备用 Key (Attempt {attempt + 1})...")
                continue

            if is_429:
                error_msg = "⚠️ 模型 API 触发频次或配额限制 (HTTP 429)，请稍后重试并检查账户额度。"
            else:
                error_msg = f"智能体响应出错: {err_str}"
            yield f"data: {json.dumps({'type': 'error', 'content': error_msg}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
            return
