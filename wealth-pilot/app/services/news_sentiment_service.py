"""近期新闻 Top10 的摘要与情绪研判。"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from openai import OpenAI

from app.config import MODEL_NAME, OPENAI_API_BASE, get_next_sensenova_key


POSITIVE_WORDS = ("增长", "中标", "回购", "增持", "分红", "突破", "合作", "获批", "上调", "扭亏")
NEGATIVE_WORDS = ("减持", "处罚", "调查", "亏损", "下滑", "诉讼", "风险", "终止", "问询", "下调")


def news_signature(news: list[dict]) -> str:
    payload = "|".join(f"{x.get('time')}:{x.get('title')}" for x in news[:10])
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def _fallback(news: list[dict]) -> dict:
    positive = negative = 0
    drivers: list[str] = []
    risks: list[str] = []
    for item in news[:10]:
        title = str(item.get("title") or "")
        if any(word in title for word in POSITIVE_WORDS):
            positive += 1
            if len(drivers) < 3:
                drivers.append(title)
        elif any(word in title for word in NEGATIVE_WORDS):
            negative += 1
            if len(risks) < 3:
                risks.append(title)
    neutral = max(len(news[:10]) - positive - negative, 0)
    score = round((positive - negative) / max(len(news[:10]), 1) * 100)
    label = "偏积极" if score >= 20 else ("偏谨慎" if score <= -20 else "中性")
    return {
        "source": "规则情绪识别",
        "sentiment": label,
        "score": score,
        "counts": {"positive": positive, "neutral": neutral, "negative": negative},
        "summary": f"近期新闻整体情绪为{label}。消息结构中利多{positive}条、中性{neutral}条、利空{negative}条，需结合公告和股价反应交叉验证。",
        "drivers": drivers or ["暂未识别出高强度正面事件"],
        "risks": risks or ["暂未识别出高强度负面事件，仍需关注后续公告"],
    }


def summarize_news_sentiment(symbol: str, name: str, news: list[dict[str, Any]]) -> dict:
    items = [
        {
            "index": index + 1,
            "title": item.get("title") or "",
            "source": item.get("src") or "腾讯新闻",
            "time": item.get("time") or "",
        }
        for index, item in enumerate(news[:10])
        if item.get("title")
    ]
    fallback = _fallback(items)
    if not items:
        fallback["summary"] = "暂无可用于研判的近期新闻。"
        return fallback

    prompt = f"""你是西部证券慧投AI的新闻研究助手。只依据以下新闻标题，对{name or symbol}（{symbol}）
进行近期消息总结和情绪研判。不得补充未提供的事实，不得把媒体标题当作已确认公告。
输出严格JSON，不要代码块：
{{
  "sentiment":"偏积极/中性/偏谨慎",
  "score":-100到100的整数,
  "counts":{{"positive":整数,"neutral":整数,"negative":整数}},
  "summary":"80至150字，概括共同主题、主要事件和对短期情绪的可能影响",
  "drivers":["最多3条正面驱动，每条不超过45字"],
  "risks":["最多3条风险或待核实点，每条不超过45字"]
}}

新闻Top10：
{json.dumps(items, ensure_ascii=False)}"""
    try:
        client = OpenAI(base_url=OPENAI_API_BASE, api_key=get_next_sensenova_key(0))
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "你是审慎的证券新闻分析助手，严格区分事实、媒体表述与推断。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.15,
            max_tokens=600,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
            response_format={"type": "json_object"},
        )
        content = (response.choices[0].message.content or "").strip()
        start = content.find("{")
        if start < 0:
            raise ValueError(f"LLM未返回JSON正文: {content[:80] or 'empty content'}")
        result, _ = json.JSONDecoder().raw_decode(content[start:])
        if not isinstance(result, dict):
            raise ValueError("news summary is not an object")
        result["source"] = "慧投AI · 腾讯新闻Top10"
        result["score"] = max(-100, min(100, int(result.get("score") or 0)))
        result.setdefault("counts", fallback["counts"])
        counts = result.get("counts") or {}
        positive = max(0, min(len(items), int(counts.get("positive") or 0)))
        negative = max(0, min(len(items) - positive, int(counts.get("negative") or 0)))
        # LLM偶尔只统计有明显倾向的标题；剩余标题统一归入中性，保证合计等于新闻条数。
        result["counts"] = {
            "positive": positive,
            "neutral": len(items) - positive - negative,
            "negative": negative,
        }
        result.setdefault("drivers", fallback["drivers"])
        result.setdefault("risks", fallback["risks"])
        result.setdefault("summary", fallback["summary"])
        result.setdefault("sentiment", fallback["sentiment"])
        return result
    except Exception as exc:
        print(f"[News Sentiment] LLM fallback: {exc}")
        return fallback
