"""Render original Wealth Pilot templates inside the workspace."""
from pathlib import Path

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


def render_page(request: Request, name: str, **context):
    return templates.TemplateResponse(request, name, context)


def form_saved(request: Request, destination: str):
    if getattr(request.state, "pilot_ui", False) and request.headers.get("sec-fetch-mode") == "navigate":
        return RedirectResponse(request.scope["root_path"] + destination, status_code=303)
    return {"ok": True}
