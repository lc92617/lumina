import json
from datetime import datetime
from fastapi import APIRouter, Request, Depends, Form
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.gateway_routes import GatewayRoute
from app.models import get_db, Feedback, SystemConfig
from app.pages import form_saved, render_page
from app.auth import LuminaUser, require_user
from app.services.llm_service import _get_client, MODEL

router = APIRouter(route_class=GatewayRoute, prefix="/feedback", tags=["社区反馈"])

@router.get("")
@router.get("/")
async def feedback_page(request: Request, user: LuminaUser = Depends(require_user)):
    """显示反馈社区主页"""
    db: Session = next(get_db())
    try:
        # 获取最新的 AI 总结
        config = db.query(SystemConfig).filter_by(key="feedback_ai_summary").first()
        ai_summary = None
        if config and config.value:
            try:
                ai_summary = json.loads(config.value)
            except:
                pass

        # 获取所有历史留言 (按时间倒序)
        feedbacks = db.query(Feedback).order_by(Feedback.created_at.desc()).all()
        
        if getattr(request.state, "pilot_ui", False):
            return render_page(request, "feedback.html", user=user, feedbacks=feedbacks, ai_summary=ai_summary)
        return {"ok": True, "data": {
            "feedbacks": [{"id": row.id, "content": row.content, "created_at": row.created_at}
                          for row in feedbacks],
            "ai_summary": ai_summary,
        }}
    finally:
        db.close()

@router.post("/submit")
async def submit_feedback(
    request: Request,
    user: LuminaUser = Depends(require_user),
    content: str = Form(...)
):
    """提交新的用户建议"""
    if not content or not content.strip():
        return JSONResponse({"ok": False, "error": "请输入反馈内容"}, status_code=422)
        
    db: Session = next(get_db())
    try:
        fb = Feedback(owner_key=user.owner_key, content=content.strip())
        db.add(fb)
        db.commit()
        return form_saved(request, "/feedback?success=1")
    finally:
        db.close()

@router.post("/summarize")
async def summarize_feedback(user: LuminaUser = Depends(require_user)):
    """让 AI 读取所有反馈并总结产品的改进方向"""
    db: Session = next(get_db())
    try:
        feedbacks = db.query(Feedback).order_by(Feedback.created_at.asc()).all()
        if not feedbacks:
            return JSONResponse(status_code=400, content={"ok": False, "error": "当前没有任何社区反馈可以总结"})
            
        corpus = ""
        for i, fb in enumerate(feedbacks):
            # 将昵称和内容拼接到语料中
            corpus += f"[{i+1}] 匿名用户说：{fb.content}\n"
            
        prompt = f"""你现在是 StockPit 的首席产品经理。以下是我们收集到的所有用户关于产品的反馈和建议留言：

{corpus}

请你根据上述反馈，站在产品演进和用户体验优化的角度，提炼总结出最核心的 3-5 条“产品改进方向”。
你的回答必须是严格的 JSON 格式（不要附带任何多余的 Markdown 或换行）：
{{
  "overview": "一句话概括大家的核心诉求或总体评价",
  "directions": [
    "改进方向1：...",
    "改进方向2：...",
    "改进方向3：..."
  ]
}}
"""
        client = _get_client()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=600,
            extra_body={"thinking": {"type": "disabled"}, "reasoning_effort": "none"},
            response_format={"type": "json_object"}
        )
        if not getattr(resp, "choices", None) or len(resp.choices) == 0:
            raise Exception("AI 服务未返回有效的内容")
            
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
                
        if "overview" not in parsed or "directions" not in parsed:
            return JSONResponse(status_code=400, content={"ok": False, "error": "AI生成的内容结构不完整，请重试"})
            
        # 增加更新时间
        parsed["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 保存到配置库中
        config = db.query(SystemConfig).filter_by(key="feedback_ai_summary").first()
        if not config:
            config = SystemConfig(key="feedback_ai_summary", value=json.dumps(parsed, ensure_ascii=False))
            db.add(config)
        else:
            config.value = json.dumps(parsed, ensure_ascii=False)
            
        db.commit()
        return {"ok": True, "message": "AI 总结成功", "data": parsed}
    except Exception as e:
        print(f"[Feedback Summarize] Error: {e}")
        return JSONResponse(status_code=500, content={"ok": False, "error": str(e)})
    finally:
        db.close()
