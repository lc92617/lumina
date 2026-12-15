"""The authenticated Lumina identity forwarded by Gateway."""

import base64
import binascii
import re
from dataclasses import dataclass

from fastapi import HTTPException, Request

from app.models import InvestorPreferences, SessionLocal

MAX_LUMINA_ID = 2**63 - 1
ID = re.compile(r"0|[1-9][0-9]{0,18}")


@dataclass(frozen=True)
class LuminaIdentity:
    tenant_id: int
    user_id: int
    username: str

    @property
    def owner_key(self) -> str:
        return f"{self.tenant_id}:{self.user_id}"


@dataclass(frozen=True)
class LuminaUser(LuminaIdentity):
    risk_preference: str = "稳健"
    invest_style: str = "波段"
    cash_balance: float = 100000.0
    profile_json: str = "{}"

    @property
    def nickname(self) -> str:
        return self.username


def read_gateway_identity(request: Request) -> LuminaIdentity | None:
    tenant = request.headers.get("x-tenant-id", "")
    user = request.headers.get("x-user-id", "")
    if not ID.fullmatch(tenant) or not ID.fullmatch(user):
        return None
    tenant_id, user_id = int(tenant), int(user)
    if tenant_id > MAX_LUMINA_ID or not 0 < user_id <= MAX_LUMINA_ID:
        return None
    try:
        username = base64.b64decode(request.headers.get("x-wealth-username", ""), validate=True).decode()
    except (binascii.Error, ValueError):
        return None
    if not username.strip() or len(username) > 120:
        return None
    return LuminaIdentity(tenant_id, user_id, username)


def require_user(request: Request) -> LuminaUser:
    identity = getattr(request.state, "lumina_identity", None)
    if identity is None:
        raise HTTPException(401, "请先登录 Lumina")
    with SessionLocal() as db:
        preferences = db.get(InvestorPreferences, identity.owner_key)
        user = LuminaUser(identity.tenant_id, identity.user_id, identity.username)
        if preferences is None:
            return user
        return LuminaUser(identity.tenant_id, identity.user_id, identity.username,
                          preferences.risk_preference or user.risk_preference,
                          preferences.invest_style or user.invest_style,
                          preferences.cash_balance if preferences.cash_balance is not None else user.cash_balance,
                          preferences.profile_json or user.profile_json)
