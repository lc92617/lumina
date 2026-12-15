import json
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.gateway_routes import GatewayRoute
from app.models import get_db, Stock, get_or_create_preferences
from app.pages import form_saved, render_page
from app.auth import LuminaUser, require_user
from app.services.llm_service import _get_client, MODEL
from app.services.vsignals_service import get_quote

router = APIRouter(route_class=GatewayRoute, prefix="/profile", tags=["用户画像"])

@router.get("")
@router.get("/")
async def profile_page(request: Request, user: LuminaUser = Depends(require_user)):
    """显示个人画像中心页面"""
    try:
        profile_data = json.loads(user.profile_json) if user.profile_json else {}
    except:
        profile_data = {}

    if getattr(request.state, "pilot_ui", False):
        return render_page(request, "profile.html", user=user, profile=profile_data)
    return {"ok": True, "data": {
        "username": user.username, "risk_preference": user.risk_preference,
        "invest_style": user.invest_style, "profile": profile_data,
    }}

@router.post("/update_pref")
async def update_preferences(
    request: Request,
    user: LuminaUser = Depends(require_user),
    risk_preference: str = Form(...),
    invest_style: str = Form(...)
):
    """更新用户的基础偏好"""
    db: Session = next(get_db())
    try:
        db_user = get_or_create_preferences(db, user.owner_key)
        db_user.risk_preference = risk_preference
        db_user.invest_style = invest_style
        db.commit()
        return form_saved(request, "/profile?success=1")
    finally:
        db.close()

@router.post("/generate")
async def generate_profile(user: LuminaUser = Depends(require_user)):
    """基于当前持仓与基础偏好，调用大模型生成多维深度画像"""
    db: Session = next(get_db())
    try:
        stocks = db.query(Stock).filter(Stock.owner_key == user.owner_key).all()
        
        # 1. 获取持仓市值和盈亏数据
        total_asset = 0.0
        holdings = []
        for s in stocks:
            q = get_quote(s.symbol)
            if q and q.get("price") and s.quantity:
                mv = q["price"] * s.quantity
                cost = (s.cost_price or 0) * s.quantity
                pnl_pct = 0
                if cost > 0:
                    pnl_pct = (mv - cost) / cost * 100
                elif cost < 0:
                    pnl_pct = (mv - cost) / abs(cost) * 100
                else:
                    pnl_pct = 100.0 if mv > 0 else 0.0
                
                total_asset += mv
                holdings.append({
                    "symbol": s.symbol,
                    "name": s.name,
                    "industry": s.industry,
                    "market_value": mv,
                    "pnl_pct": pnl_pct,
                    "shadow_active": s.shadow_active
                })
        
        # 2. 计算仓位占比
        holding_str = ""
        for h in holdings:
            weight = round(h["market_value"] / total_asset * 100, 1) if total_asset > 0 else 0
            h["weight"] = weight
            holding_str += f"- {h['name']}({h['symbol']}) [{h['industry']}]：占比 {weight}%，当前盈亏 {round(h['pnl_pct'], 2)}%，是否开启影子网格：{'是' if h['shadow_active'] else '否'}\n"
            
        if not holding_str:
            holding_str = "无持仓记录（空仓状态）"
            
        # 3. 构造 Prompt 给 LLM
        prompt = f"""你是一位专业的顶级私人财富管家和量化分析师。请根据以下客户的基本偏好和当前的实盘持仓情况，为其生成一份“深度客户画像”。

客户基本信息：
- 设定风险偏好：{user.risk_preference}
- 设定投资风格：{user.invest_style}
- 资产总额评估：{round(total_asset, 2)} 元

实盘持仓明细：
{holding_str}

请输出严格的 JSON 格式数据（不要任何多余的 Markdown），包含以下字段：
{{
  "summary": "一句话核心评价（例如：一位偏好科技成长且倾向满仓进击的激进型投资者）",
  "radar_scores": {{
    "risk_tolerance": 80,  // 风险承受能力 (0-100)
    "diversification": 50,  // 资产分散度 (0-100)
    "value_vs_growth": 70,  // 价值 vs 成长倾向 (0-100，越高越偏成长，越低越偏价值)
    "industry_focus": 85,  // 行业集中度 (0-100)
    "health_score": 75  // 账户整体健康度 (0-100)
  }},
  "tags": ["科技爱好者", "单吊狂人", "长线主义"], // 生成 3-5 个简短的个性化标签
  "analysis": "一段详细的资产诊断分析（分析其行业集中风险、目前盈亏状况暴露的特征等）",
  "suggestions": [
    "针对性建议 1",
    "针对性建议 2"
  ]
}}
"""
        client = _get_client()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=800,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
            response_format={"type": "json_object"}
        )
        content = resp.choices[0].message.content
        
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            clean_content = content.replace('```json', '').replace('```', '').strip()
            if not clean_content:
                return JSONResponse(status_code=400, content={"ok": False, "error": "AI返回为空，请重试"})
            try:
                parsed = json.loads(clean_content)
            except json.JSONDecodeError:
                return JSONResponse(status_code=400, content={"ok": False, "error": "AI数据解析失败，请重试"})
                
        # 校验关键字段
        if "radar_scores" not in parsed or "summary" not in parsed:
            return JSONResponse(status_code=400, content={"ok": False, "error": "AI画像结构不完整，请重试"})
            
        # 4. 更新到数据库
        db_user = get_or_create_preferences(db, user.owner_key)
        try:
            saved_profile = json.loads(db_user.profile_json or "{}")
        except (TypeError, ValueError):
            saved_profile = {}
        if not isinstance(saved_profile, dict):
            saved_profile = {}
        saved_profile.update(parsed)
        db_user.profile_json = json.dumps(saved_profile, ensure_ascii=False)
        db.commit()
            
        return {"ok": True, "message": "画像生成成功", "data": parsed}
    except Exception as e:
        print(f"[Generate Profile] Error: {e}")
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})
    finally:
        db.close()
