"""AI投顾对话路由 — 对话页面 + API"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.gateway_routes import GatewayRoute, GatewayUiRoute
from app.models import get_db
from app.pages import render_page
from app.auth import LuminaUser, require_user
from app.services.chat_service import chat_stream, get_chat_history, clear_chat_history

router = APIRouter(route_class=GatewayRoute, prefix="/chat", tags=["AI投顾"])
ui_router = APIRouter(route_class=GatewayUiRoute, prefix="/chat", tags=["AI投顾"])


@ui_router.get("")
async def chat_page(request: Request, user: LuminaUser = Depends(require_user), db: Session = Depends(get_db)):
    return render_page(request, "chat.html", user=user, history=get_chat_history(user.owner_key, db))


@router.post("/api/send_stream")
async def api_send_stream(
    request: Request,
    user: LuminaUser = Depends(require_user),
):
    """发送消息给AI投顾，返回流式回复(SSE)"""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "请求格式错误"}, status_code=400)

    user_message = body.get("message", "").strip()
    if not user_message:
        return JSONResponse({"ok": False, "error": "消息不能为空"}, status_code=400)
    if len(user_message) > 500:
        return JSONResponse({"ok": False, "error": "消息过长，请控制在500字以内"}, status_code=400)

    # 这里的 db 必须在整个 generator 生命周期内有效
    db: Session = next(get_db())
    
    def event_generator():
        try:
            for item in chat_stream(user, user_message, db):
                yield item
        finally:
            db.close()

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")


@router.get("/api/history")
async def api_history(
    user: LuminaUser = Depends(require_user),
    limit: int = 50,
):
    """获取对话历史"""
    db: Session = next(get_db())
    try:
        history = get_chat_history(user.owner_key, db, limit=limit)
        return {"ok": True, "data": history}
    finally:
        db.close()


@router.post("/api/clear")
async def api_clear(
    user: LuminaUser = Depends(require_user),
):
    """清空对话历史"""
    db: Session = next(get_db())
    try:
        count = clear_chat_history(user.owner_key, db)
        return {"ok": True, "data": {"deleted": count}}
    finally:
        db.close()
