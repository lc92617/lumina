"""通过 VSignals finance-search 获取并总结近一月券商研报。"""
from __future__ import annotations

import base64
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from openai import OpenAI

import config
from app.config import MODEL_NAME, OPENAI_API_BASE, get_next_sensenova_key

FINANCE_SEARCH_URL = config.VSIGNALS_FINANCE_SEARCH_URL
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _state_path(configured: str, filename: str) -> Path:
    """兼容 Codex、WorkBuddy、Gemini 与项目内置 VSignals 状态目录。

    configured 来自 config（已统一读取环境变量），为空时走默认候选路径。
    """
    if configured and configured.strip():
        return Path(configured.strip()).expanduser()
    candidates = [
        Path.home() / ".codex/skills/vsignals/state" / filename,
        Path.home() / ".workbuddy/skills/vsignals/state" / filename,
        Path.home() / ".gemini/config/skills/vsignals/state" / filename,
        PROJECT_ROOT / "vsignals/.agents/skills/vsignals/state" / filename,
    ]
    return next((path for path in candidates if path.exists()), candidates[0])


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _jwt_expiry(token: str) -> datetime | None:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return datetime.fromtimestamp(json.loads(base64.urlsafe_b64decode(payload))["exp"], tz=timezone.utc)
    except Exception:
        return None


def _extract_token(payload: Any) -> str:
    if isinstance(payload, dict):
        for key in ("accessToken", "access_token", "token", "jwt"):
            value = payload.get(key)
            if isinstance(value, str) and value.count(".") == 2:
                return value
        for value in payload.values():
            found = _extract_token(value)
            if found:
                return found
    return ""


def _vsignals_token() -> str:
    env_token = config.VSIGNALS_JWT_TOKEN.strip()
    if env_token:
        return env_token
    session_path = _state_path(config.VSIGNALS_SESSION_PATH, "session.json")
    session = _read_json(session_path)
    token = str(session.get("token") or "")
    expiry = _jwt_expiry(token)
    if token and expiry and expiry > datetime.now(timezone.utc) + timedelta(minutes=3):
        return token

    api_key_path = _state_path(config.VSIGNALS_APIKEY_PATH, "apikey.json")
    api_key_data = _read_json(api_key_path)
    api_key = str(api_key_data.get("api_key") or api_key_data.get("key") or api_key_data.get("vsKey") or "").strip()
    if not api_key:
        raise RuntimeError("VSignals Skill token已过期且未找到可续期API Key")
    request = urllib.request.Request(
        config.VSIGNALS_PAT_URL,
        data=json.dumps({"vsKey": api_key}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    token = _extract_token(payload)
    if not token:
        raise RuntimeError("VSignals API Key续期未返回有效token")
    expiry = _jwt_expiry(token) or datetime.now(timezone.utc) + timedelta(hours=2)
    session_path.parent.mkdir(parents=True, exist_ok=True)
    session_path.write_text(json.dumps({
        "token": token,
        "expires_at": expiry.isoformat(),
        "refreshed_at": datetime.now(timezone.utc).isoformat(),
        "account": f"apikey:{api_key[:8]}...",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    session_path.chmod(0o600)
    return token


def _parse_markdown_table(text: str) -> list[dict]:
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip().startswith("|")]
    if len(lines) < 3:
        return []
    headers = [x.strip() for x in lines[0].strip("|").split("|")]
    rows = []
    for line in lines[2:]:
        values = [x.strip() for x in line.strip("|").split("|")]
        if len(values) != len(headers):
            continue
        row = dict(zip(headers, values))
        title = row.get("研报") or ""
        institution = row.get("研究机构") or ""
        if title in ("", "暂无", "--") or institution in ("", "暂无", "--"):
            continue
        rows.append({
            "code": row.get("股票代码") or "",
            "name": row.get("股票简称") or "",
            "date": row.get("公告日期") or "",
            "title": title,
            "institution": institution,
            "analyst": row.get("研究员") or "",
            "rating": row.get("规范评级") or row.get("原始评级") or "",
            "rating_change": row.get("调整方向") or "",
            "previous_rating": row.get("上次原始评级") or "",
            "url": "" if row.get("研报链接") in (None, "", "暂无", "--") else row.get("研报链接"),
        })
    return rows


def fetch_broker_reports(symbol: str, name: str, refresh: bool = False) -> dict:
    from app.services.datayes_research_service import fetch_reports
    return fetch_reports(symbol, name, refresh=refresh)


def _fetch_legacy_broker_reports(symbol: str, name: str) -> dict:
    token = _vsignals_token()
    query = f"{name or symbol}近一月券商研报观点"
    request = urllib.request.Request(
        FINANCE_SEARCH_URL,
        data=json.dumps({"query": query}, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("success"):
        raise RuntimeError(str(result.get("message") or result))
    rows = _parse_markdown_table(result.get("data") or "")
    end_date = datetime.now().date()
    return {
        "source": "VSignals finance-search",
        "query": query,
        "start_date": str(end_date - timedelta(days=30)),
        "end_date": str(end_date),
        "total": len(rows),
        "reports": rows[:20],
    }


def summarize_broker_reports(symbol: str, name: str, facts: dict) -> dict:
    reports = facts.get("reports") or []
    if not reports:
        return {
            "source": "规则汇总",
            "stance": "暂无覆盖",
            "summary": "近一月暂未检索到有效券商研报，当前不形成机构一致预期判断。",
            "consensus": ["暂无足够研报样本"],
            "differences": ["需等待后续券商覆盖"],
            "catalysts": [],
            "risks": ["研报样本不足，不应将缺少覆盖解读为负面观点"],
        }
    prompt = f"""你是西部证券慧投AI卖方研究汇总助手。只依据给定研报标题、评级和机构，
总结{name or symbol}（{symbol}）近一月券商观点。依据标题和摘要归纳，禁止编造未提供的盈利数字。
输出严格JSON：
{{
 "stance":"一致积极/偏积极/中性分化/偏谨慎",
 "summary":"100至180字总结",
 "consensus":["最多3条机构共识"],
 "differences":["最多2条分歧或待验证点"],
 "catalysts":["最多3条催化剂"],
 "risks":["最多3条风险"]
}}
研报数据：{json.dumps(reports[:15], ensure_ascii=False)}"""
    try:
        client = OpenAI(base_url=OPENAI_API_BASE, api_key=get_next_sensenova_key(0))
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "严格区分研报标题事实和你的归纳推断。"},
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
            raise ValueError("LLM未返回JSON正文")
        data, _ = json.JSONDecoder().raw_decode(content[start:])
        data["source"] = "慧投AI · Datayes券商研报"
        return data
    except Exception as exc:
        print(f"[Broker Research] LLM fallback: {exc}")
        ratings = [x.get("rating") for x in reports if x.get("rating")]
        positive = sum(1 for x in ratings if x in ("买入", "增持", "买进", "推荐"))
        stance = "偏积极" if positive >= max(1, len(ratings) / 2) else "中性分化"
        return {
            "source": "规则汇总",
            "stance": stance,
            "summary": f"近一月共检索到{len(reports)}篇有效研报，其中积极评级{positive}篇。机构观点详情请以原始研报为准。",
            "consensus": [x.get("title") for x in reports[:3]],
            "differences": ["研报标题信息有限，具体盈利预测和估值分歧需查阅原文"],
            "catalysts": [],
            "risks": ["券商观点不代表确定收益，需结合最新公告与市场价格复核"],
        }
