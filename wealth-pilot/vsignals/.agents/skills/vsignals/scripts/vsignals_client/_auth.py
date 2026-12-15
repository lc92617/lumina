# -*- coding: utf-8 -*-
from __future__ import annotations

"""认证与登录 Mixin —— 凭据存储、Token 管理、API Key 认证、用户登录登出、请求头生成。"""

from typing import Any, Optional
from datetime import datetime, timedelta, timezone
import getpass
import os
from urllib.error import HTTPError
from datetime import datetime, timedelta, timezone
from pathlib import Path
from ._base import (
    _ensure_state_dir, _utc_now, _read_json, _write_json, _http_json,
    _find_first_jwt, _extract_token, _decode_jwt_exp,
    BASE_URL, LOGIN_PATH, PAT_PATH, DEFAULT_TIMEOUT, DEFAULT_TOKEN_TTL,
    STATE_DIR, CREDENTIALS_PATH, SESSION_PATH, APIKEY_PATH, SKILL_DIR,
    SessionState,
)

class AuthMixin:
    """认证与登录 Mixin —— 凭据存储、Token 管理、API Key 认证、用户登录登出、请求头生成。"""

    def prompt_and_save_credentials(self) -> dict[str, str]:
        account = input("VSignals 用户名: ").strip()
        if not account:
            raise ValueError("account is required")
        password = getpass.getpass("VSignals 密码: ").strip()
        if not password:
            raise ValueError("password is required")
        credentials = {"account": account, "password": password}
        _write_json(CREDENTIALS_PATH, credentials)
        return credentials


    def save_credentials(self, *, account: str, password: str) -> dict[str, str]:
        account = account.strip()
        password = password.strip()
        if not account:
            raise ValueError("account is required")
        if not password:
            raise ValueError("password is required")
        credentials = {"account": account, "password": password}
        _write_json(CREDENTIALS_PATH, credentials)
        return credentials


    def load_credentials(self) -> dict[str, str]:
        data = _read_json(CREDENTIALS_PATH)
        account = str(data.get("account") or "").strip()
        password = str(data.get("password") or "").strip()
        if account and password:
            return {"account": account, "password": password}
        return self.prompt_and_save_credentials()

    # --- API Key (PAT) 认证 ---


    def save_apikey(self, api_key: str) -> None:
        """保存 API Key 到本地文件。"""
        api_key = api_key.strip()
        if not api_key:
            raise ValueError("api_key is required")
        _write_json(APIKEY_PATH, {"api_key": api_key})


    def load_apikey(self) -> Optional[str]:
        """加载 API Key。优先 state 文件，其次环境变量 VSIGNALS_API_KEY。"""
        data = _read_json(APIKEY_PATH)
        api_key = str(data.get("api_key") or "").strip()
        if api_key:
            return api_key
        env_key = os.environ.get("VSIGNALS_API_KEY", "").strip()
        return env_key or None


    def has_apikey(self) -> bool:
        """检查是否配置了 API Key。"""
        return self.load_apikey() is not None


    def login(
        self,
        *,
        force_prompt: bool = False,
        account: Optional[str] = None,
        password: Optional[str] = None,
    ) -> SessionState:
        if account is not None and password is not None:
            credentials = self.save_credentials(account=account, password=password)
        else:
            credentials = self.prompt_and_save_credentials() if force_prompt else self.load_credentials()
        payload = {
            "account": credentials["account"],
            "password": credentials["password"],
            "token": "",
        }
        data = _http_json(
            "POST",
            "{0}{1}".format(BASE_URL, LOGIN_PATH),
            json_payload=payload,
            timeout=DEFAULT_TIMEOUT,
        )
        token = _extract_token(data)
        expires_at = _decode_jwt_exp(token) or (_utc_now() + DEFAULT_TOKEN_TTL)
        state = SessionState(
            token=token,
            expires_at=expires_at.isoformat(),
            refreshed_at=_utc_now().isoformat(),
            account=credentials["account"],
        )
        _write_json(SESSION_PATH, state.to_dict())
        return state


    def login_with_apikey(self, api_key: Optional[str] = None) -> "SessionState":
        """使用 API Key 通过 PAT 接口获取 accessToken 并保存会话。

        如果 api_key 为空则自动从本地加载。
        """
        if api_key is None:
            api_key = self.load_apikey()
        if not api_key:
            raise ValueError("API Key is required for PAT authentication")

        api_key = api_key.strip()
        self.save_apikey(api_key)

        payload = {"vsKey": api_key}
        try:
            data = _http_json(
                "POST",
                "{0}{1}".format(BASE_URL, PAT_PATH),
                json_payload=payload,
                timeout=DEFAULT_TIMEOUT,
            )
        except HTTPError as exc:
            raise ValueError(
                f"API Key 认证失败（HTTP {exc.code}）。"
                f"请检查 API Key 是否有效，或前往 https://www.vsignals.cn 获取新的 API Key。"
            ) from exc
        except Exception as exc:
            raise ValueError(
                f"API Key 认证请求异常：{exc}。请检查网络连接或 API Key 是否有效。"
            ) from exc

        token = _extract_token(data)
        expires_at = _decode_jwt_exp(token) or (_utc_now() + DEFAULT_TOKEN_TTL)
        state = SessionState(
            token=token,
            expires_at=expires_at.isoformat(),
            refreshed_at=_utc_now().isoformat(),
            account=f"apikey:{api_key[:8]}...",
        )
        _write_json(SESSION_PATH, state.to_dict())
        return state


    def logout(self) -> dict[str, bool]:
        removed = {"credentials_removed": False, "session_removed": False}
        if CREDENTIALS_PATH.exists():
            CREDENTIALS_PATH.unlink()
            removed["credentials_removed"] = True
        if SESSION_PATH.exists():
            SESSION_PATH.unlink()
            removed["session_removed"] = True
        return removed


    def session_state(self) -> Optional[SessionState]:
        return SessionState.from_dict(_read_json(SESSION_PATH))


    def is_session_valid(self, state: Optional[SessionState]) -> bool:
        if not state or not state.token:
            return False
        return state.expiry > (_utc_now() + timedelta(minutes=5))


    def ensure_token(self) -> str:
        state = self.session_state()
        if not self.is_session_valid(state):
            api_key = self.load_apikey()
            if api_key:
                state = self.login_with_apikey(api_key)
            else:
                state = self.login()
        return state.token


    def auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.ensure_token()}"}
