import re
import urllib.request
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
import json

from app.gateway_routes import GatewayRoute
from app.models import get_db, SystemConfig
from app.pages import form_saved, render_page
from app.auth import LuminaUser, require_user
from app.config import INDUSTRY_STRATEGY_URL
from app.services.llm_service import _get_client, MODEL

router = APIRouter(route_class=GatewayRoute, prefix="/strategy", tags=["策略配置"])

@router.get("")
@router.get("/")
async def strategy_page(request: Request, user: LuminaUser = Depends(require_user)):
    """显示行业配置策略编辑页面"""
    db: Session = next(get_db())
    try:
        config = db.query(SystemConfig).filter_by(key="industry_strategy").first()
        details_config = db.query(SystemConfig).filter_by(key="industry_details").first()
        
        strategy_data = {"main_view": "", "drivers": "", "summary": ""}
        industry_details = []
        
        if config and config.value:
            try:
                data = json.loads(config.value)
                strategy_data["main_view"] = data.get("main_view", "")
                strategy_data["drivers"] = "\n".join(data.get("drivers", []))
                strategy_data["summary"] = data.get("summary", "")
            except Exception as e:
                print(f"Error parsing strategy config: {e}")
                
        if details_config and details_config.value:
            try:
                industry_details = json.loads(details_config.value)
            except Exception as e:
                print(f"Error parsing industry details: {e}")
                
        if getattr(request.state, "pilot_ui", False):
            return render_page(request, "strategy.html", user=user, strategy=strategy_data, industry_details=industry_details)
        return {"ok": True, "data": {"strategy": strategy_data, "industry_details": industry_details}}
    finally:
        db.close()

@router.post("/update")
async def update_strategy(
    request: Request,
    user: LuminaUser = Depends(require_user),
    main_view: str = Form(""),
    drivers: str = Form(""),
    summary: str = Form("")
):
    """保存用户提交的行业配置策略"""
    db: Session = next(get_db())
    try:
        driver_list = [d.strip() for d in drivers.split('\n') if d.strip()]
        data = {
            "main_view": main_view.strip(),
            "drivers": driver_list,
            "summary": summary.strip()
        }
        
        config = db.query(SystemConfig).filter_by(key="industry_strategy").first()
        if not config:
            config = SystemConfig(key="industry_strategy", value=json.dumps(data, ensure_ascii=False))
            db.add(config)
        else:
            config.value = json.dumps(data, ensure_ascii=False)
            
        db.commit()
        return form_saved(request, "/strategy?success=1")
    finally:
        db.close()

@router.post("/sync")
async def sync_strategy(user: LuminaUser = Depends(require_user)):
    """从源网站拉取 31 个行业数据并用 LLM 总结保存"""
    db: Session = next(get_db())
    try:
        req = urllib.request.Request(INDUSTRY_STRATEGY_URL, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode('utf-8')
            
        # 提取 JSON 数据
        match = re.search(r'const DATA = (\[.*?\]);', html, re.DOTALL)
        if not match:
            return JSONResponse(status_code=400, content={"ok": False, "error": "无法从源网站提取数据结构"})
            
        industries_data = json.loads(match.group(1))
        
        # 提炼供 LLM 使用的精简语料
        corpus = ""
        for d in industries_data:
            rating = d.get('r', '')
            name = d.get('n', '')
            headline = d.get('headline', '')
            if rating in ['超配', '中性偏积极', '标配']:
                corpus += f"行业：{name}，评级：{rating}，观点：{headline}\n"
                
        # 调用 LLM 进行总结
        client = _get_client()
        prompt = f"""以下是当前最新的 A 股 31 个行业配置观点和评级数据。请你作为一个首席策略分析师，将这些信息提炼成三个部分返回，必须输出为严格的 JSON 格式。
不要任何 Markdown 标记或多余解释。
JSON 格式要求：
{{
  "main_view": "核心主线观点（指出当前推荐超配或中性偏积极的核心行业主线及次主线）",
  "drivers": ["驱动力1", "驱动力2", "驱动力3"],
  "summary": "策略总结（一句100字以内的战术动作概括）"
}}

数据内容：
{corpus}
"""
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=500,
            response_format={"type": "json_object"},
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"}
        )
        content = resp.choices[0].message.content
        
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            # 清理可能的 markdown
            clean_content = content.replace('```json', '').replace('```', '').strip()
            if not clean_content:
                return JSONResponse(status_code=400, content={"ok": False, "error": "AI返回为空，请重试"})
            try:
                parsed = json.loads(clean_content)
            except json.JSONDecodeError:
                return JSONResponse(status_code=400, content={"ok": False, "error": "AI数据解析失败，请重试"})
            
        # 校验格式
        if "main_view" not in parsed or "drivers" not in parsed or "summary" not in parsed:
            return JSONResponse(status_code=400, content={"ok": False, "error": "AI返回的内容结构不完整，请重试"})
            
        # 保存行业总结到数据库
        config = db.query(SystemConfig).filter_by(key="industry_strategy").first()
        if not config:
            config = SystemConfig(key="industry_strategy", value=json.dumps(parsed, ensure_ascii=False))
            db.add(config)
        else:
            config.value = json.dumps(parsed, ensure_ascii=False)
            
        # 保存 31 个行业明细到数据库
        details_config = db.query(SystemConfig).filter_by(key="industry_details").first()
        if not details_config:
            details_config = SystemConfig(key="industry_details", value=json.dumps(industries_data, ensure_ascii=False))
            db.add(details_config)
        else:
            details_config.value = json.dumps(industries_data, ensure_ascii=False)
            
        db.commit()
        return {"ok": True, "message": "同步并总结成功"}

    except Exception as e:
        print(f"[Sync Strategy] 同步失败: {e}")
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})
    finally:
        db.close()

