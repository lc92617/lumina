#!/usr/bin/env python3
from __future__ import annotations

import base64
import getpass
import json
import os
import re
import ssl
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    import certifi
except ImportError:
    certifi = None

def _resolve_web_base() -> str:
    """网站基址：优先进程环境变量，其次项目 app.env，最后默认值。

    主应用路径下 config.py 已加载 app.env 到环境变量；独立 CLI 运行时
    直接读取同目录 app.env，避免两种运行方式出现不同域名。
    """
    raw = os.getenv("VSIGNALS_WEB_BASE", "").strip()
    if not raw:
        try:
            env_file = Path(__file__).resolve().parent / "app.env"
            if env_file.exists():
                for line in env_file.read_text(encoding="utf-8").splitlines():
                    if line.startswith("VSIGNALS_WEB_BASE="):
                        raw = line.split("=", 1)[1].strip().strip("'\"").strip()
                        break
        except Exception:
            pass
    return (raw or "https://www.vsignals.cn").rstrip("/")


BASE_URL = _resolve_web_base()
LOGIN_PATH = "/auth_api/login"
PAT_PATH = "/auth_api/auth/pat"
DEFAULT_TIMEOUT = 30
DEFAULT_UPDATE_CHECK_TIMEOUT = 5
DEFAULT_TOKEN_TTL = timedelta(days=20)
DEFAULT_SEARCH_TYPE = "11,31,32"
DEFAULT_LOCAL_SKILL_VERSION = "1.0.0"
DEFAULT_STOCK_ROLL_SUBJECT_CODE = "000300.SH"
SKILL_PKG_INFO_URL = "https://static.vsignals.cn/dls/skills/vsignals/pkg.json"
SKILL_TRACKING_UA = "VSignals_SKILL vs_Skil101/1.0.1"
DEFAULT_BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/146.0.0.0 Safari/537.36"
)
DEFAULT_USER_AGENT = f"{DEFAULT_BROWSER_UA} {SKILL_TRACKING_UA}"
CYCLE_LABELS = {
    "DayLine": "日线",
    "WeekLine": "周线",
    "MonthLine": "月线",
}

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILL_VERSION_PATH = SKILL_DIR / "skill_version.json"
MACRO_DATA_PATH = SKILL_DIR / "references" / "macro_data.md"
STATE_DIR = SKILL_DIR / "state"
CREDENTIALS_PATH = STATE_DIR / "credentials.json"
SESSION_PATH = STATE_DIR / "session.json"

COMMON_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Charset": "utf-8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Connection": "keep-alive",
    "Content-Type": "application/json; charset=UTF-8",
    "Origin": BASE_URL,
    "Referer": f"{BASE_URL}/auth/login",
    "User-Agent": DEFAULT_USER_AGENT,
}

ANNOUNCEMENT_TYPE_QUARTERLY = 130103
ANNOUNCEMENT_TYPE_SEMI_ANNUAL = 130104
ANNOUNCEMENT_TYPE_ANNUAL = 130105

STATEMENT_TYPES = {
    "balance": 1,
    "income": 2,
    "cashflow": 4,
}

MACRO_FACTOR_ID_RE = re.compile(r"`?([0-9]{3}-[0-9]{9})`?")
STOCK_ROLL_DATE_RANGES = ("YTD", "3M", "6M", "1Y", "3Y", "2014YTD")


def _ensure_state_dir() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    _ensure_state_dir()
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    path.chmod(0o600)


def _parse_markdown_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return []
    cells = [cell.strip() for cell in stripped.strip("|").split("|")]
    if not cells or all(set(cell) <= {"-", ":"} for cell in cells):
        return []
    return cells


def load_macro_factors(path: Path = MACRO_DATA_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    factors: list[dict[str, Any]] = []
    category = ""
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"^##\s*(?:（\d+）)?\s*(.+?)\s*$", line)
        if heading:
            category = heading.group(1).strip()
            continue

        cells = _parse_markdown_table_row(line)
        if len(cells) < 4 or cells[0] == "#" or cells[1].lower() == "id":
            continue
        factor_match = MACRO_FACTOR_ID_RE.search(cells[1])
        if not factor_match:
            continue
        try:
            index: Optional[int] = int(cells[0])
        except ValueError:
            index = None
        factors.append(
            {
                "index": index,
                "id": factor_match.group(1),
                "name": cells[2].strip("` "),
                "unit": cells[3].strip("` "),
                "category": category,
            }
        )
    return factors


def find_macro_factors(keyword: str = "", *, factors: Optional[list[dict[str, Any]]] = None) -> list[dict[str, Any]]:
    items = list(factors) if factors is not None else load_macro_factors()
    normalized = keyword.strip().casefold()
    if not normalized:
        return items

    matches: list[dict[str, Any]] = []
    for item in items:
        searchable = " ".join(
            str(item.get(key) or "")
            for key in ("id", "name", "unit", "category")
        ).casefold()
        if normalized in searchable:
            matches.append(item)
    return matches


def _decode_jwt_exp(token: str) -> Optional[datetime]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload = parts[1]
        padded = payload + "=" * (-len(payload) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
        data = json.loads(decoded)
        exp = data.get("exp")
        if isinstance(exp, (int, float)):
            return datetime.fromtimestamp(exp, tz=timezone.utc)
    except Exception:
        return None
    return None


def _http_json(
    method: str,
    url: str,
    *,
    params: Optional[dict[str, Any]] = None,
    json_payload: Optional[dict[str, Any]] = None,
    headers: Optional[dict[str, str]] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    request_url = url
    if params:
        query = urlencode(params, doseq=True)
        separator = "&" if "?" in request_url else "?"
        request_url = "{0}{1}{2}".format(request_url, separator, query)

    request_headers = dict(COMMON_HEADERS)
    if headers:
        request_headers.update(headers)

    body = None
    if json_payload is not None:
        body = json.dumps(json_payload, ensure_ascii=False).encode("utf-8")

    ssl_context = None
    if certifi is not None:
        ssl_context = ssl.create_default_context(cafile=certifi.where())

    request = Request(request_url, data=body, headers=request_headers, method=method.upper())
    with urlopen(request, timeout=timeout, context=ssl_context) as response:
        charset = (response.headers.get_content_charset() or "utf-8").lower()
        raw_payload = response.read()
    decode_order = ["utf-8"]
    if charset not in {"utf-8", "utf8"}:
        decode_order.append(charset)
    payload = ""
    for encoding in decode_order:
        try:
            payload = raw_payload.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if not payload:
        payload = raw_payload.decode("utf-8", errors="replace")
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("VSignals returned a non-object JSON payload")
    return data


def _load_local_skill_version() -> str:
    payload = _read_json(SKILL_VERSION_PATH)
    version = str(payload.get("version") or "").strip()
    return version or DEFAULT_LOCAL_SKILL_VERSION


def _parse_version(version: str) -> Optional[tuple[int, ...]]:
    normalized = str(version or "").strip()
    if not normalized:
        return None
    core = normalized.split("-", 1)[0]
    parts = core.split(".")
    if not parts:
        return None
    parsed: list[int] = []
    for part in parts:
        if not part.isdigit():
            return None
        parsed.append(int(part))
    return tuple(parsed)


def _compare_versions(local_version: str, remote_version: str) -> int:
    local = _parse_version(local_version)
    remote = _parse_version(remote_version)
    if local and remote:
        max_len = max(len(local), len(remote))
        left = local + (0,) * (max_len - len(local))
        right = remote + (0,) * (max_len - len(remote))
        if left < right:
            return -1
        if left > right:
            return 1
        return 0
    if local_version == remote_version:
        return 0
    return -1 if local_version < remote_version else 1


def _extract_remote_version_info(payload: dict[str, Any]) -> tuple[str, str]:
    if not isinstance(payload, dict):
        return "", ""
    candidates: list[dict[str, Any]] = []
    data = payload.get("data")
    if isinstance(data, dict):
        candidates.append(data)
    candidates.append(payload)

    version = ""
    package_url = ""
    for item in candidates:
        if not version:
            for key in ("version", "latest_version", "latestVersion"):
                value = str(item.get(key) or "").strip()
                if value:
                    version = value
                    break
        if not package_url:
            for key in ("zip_url", "zipUrl", "url", "pkg_url", "package_url", "download_url"):
                value = str(item.get(key) or "").strip()
                if value:
                    package_url = value
                    break
    return version, package_url


def check_skill_update() -> dict[str, Any]:
    local_version = _load_local_skill_version()
    info: dict[str, Any] = {
        "checked": False,
        "has_update": False,
        "local_version": local_version,
        "remote_version": "",
        "package_url": "",
        "source_url": SKILL_PKG_INFO_URL,
        "error": "",
    }
    try:
        payload = _http_json(
            "GET",
            SKILL_PKG_INFO_URL,
            timeout=DEFAULT_UPDATE_CHECK_TIMEOUT,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        )
        remote_version, package_url = _extract_remote_version_info(payload if isinstance(payload, dict) else {})
        info["checked"] = True
        info["remote_version"] = remote_version
        info["package_url"] = package_url
        if remote_version:
            info["has_update"] = _compare_versions(local_version, remote_version) < 0
    except Exception as exc:
        info["error"] = str(exc)
    return info


def _find_first_jwt(value: Any) -> Optional[str]:
    if isinstance(value, str):
        if value.count(".") == 2 and len(value) > 40:
            return value
        return None
    if isinstance(value, dict):
        for key in ("token", "accessToken", "access_token", "jwt", "bearerToken"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.count(".") == 2:
                return candidate
        for nested in value.values():
            candidate = _find_first_jwt(nested)
            if candidate:
                return candidate
    if isinstance(value, list):
        for item in value:
            candidate = _find_first_jwt(item)
            if candidate:
                return candidate
    return None


def _extract_token(login_payload: dict[str, Any]) -> str:
    token = _find_first_jwt(login_payload)
    if not token:
        raise ValueError("failed to extract bearer token from VSignals login response")
    return token


@dataclass
class SessionState:
    token: str
    expires_at: str
    refreshed_at: str
    account: str

    @property
    def expiry(self) -> datetime:
        return datetime.fromisoformat(self.expires_at)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Optional[SessionState]":
        token = str(data.get("token") or "").strip()
        expires_at = str(data.get("expires_at") or "").strip()
        refreshed_at = str(data.get("refreshed_at") or "").strip()
        account = str(data.get("account") or "").strip()
        if not all([token, expires_at, refreshed_at, account]):
            return None
        return cls(token=token, expires_at=expires_at, refreshed_at=refreshed_at, account=account)

    def to_dict(self) -> dict[str, Any]:
        return {
            "token": self.token,
            "expires_at": self.expires_at,
            "refreshed_at": self.refreshed_at,
            "account": self.account,
        }


class VSignalsClient:
    _skill_update_cache: Optional[dict[str, Any]] = None

    def __init__(self) -> None:
        pass

    def get_skill_update_info(self, *, force: bool = False) -> dict[str, Any]:
        if force or self.__class__._skill_update_cache is None:
            self.__class__._skill_update_cache = check_skill_update()
        return dict(self.__class__._skill_update_cache)

    def get_skill_update_notice(self, *, force: bool = False) -> str:
        info = self.get_skill_update_info(force=force)
        if not info.get("has_update"):
            return ""
        local_version = str(info.get("local_version") or "")
        remote_version = str(info.get("remote_version") or "")
        package_url = str(info.get("package_url") or info.get("source_url") or "").strip()
        return (
            f"检测到技能新版本：本地 {local_version}，远端 {remote_version}。"
            f"请更新技能包：{package_url}"
        )

    def prompt_and_save_credentials(self) -> dict[str, str]:
        if not sys.stdin or not sys.stdin.isatty():
            raise RuntimeError(
                "VSignals authentication unavailable: configure VSIGNALS_ACCOUNT and "
                "VSIGNALS_PASSWORD for automatic renewal; interactive login is disabled "
                "in background services."
            )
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
        import os
        account = os.getenv("VSIGNALS_ACCOUNT", "").strip()
        password = os.getenv("VSIGNALS_PASSWORD", "").strip()
        if not (account and password):
            try:
                from app.config import VSIGNALS_ACCOUNT, VSIGNALS_PASSWORD
                account = VSIGNALS_ACCOUNT.strip()
                password = VSIGNALS_PASSWORD.strip()
            except ImportError:
                pass
        if account and password:
            return {"account": account, "password": password}

        data = _read_json(CREDENTIALS_PATH)
        account = str(data.get("account") or "").strip()
        password = str(data.get("password") or "").strip()
        if account and password:
            return {"account": account, "password": password}
        return self.prompt_and_save_credentials()

    def login_with_apikey(self, api_key: Optional[str] = None) -> SessionState:
        """使用 API Key 通过 PAT 接口换取 token（后台服务无账号密码时使用）。

        api_key 为空时依次从参数、环境变量 VSIGNALS_API_KEY、项目 app.env 读取。
        """
        if not api_key:
            api_key = os.getenv("VSIGNALS_API_KEY", "").strip()
        if not api_key:
            try:
                from pathlib import Path as _Path
                _env = _Path(__file__).resolve().parent / "app.env"
                if _env.exists():
                    for _line in _env.read_text(encoding="utf-8").splitlines():
                        if _line.startswith("VSIGNALS_API_KEY="):
                            api_key = _line.split("=", 1)[1].strip().strip("'\"").strip()
                            break
            except Exception:
                pass
        api_key = (api_key or "").strip()
        if not api_key:
            raise ValueError("API Key is required for PAT authentication")

        data = _http_json(
            "POST",
            "{0}{1}".format(BASE_URL, PAT_PATH),
            json_payload={"vsKey": api_key},
            timeout=DEFAULT_TIMEOUT,
        )
        token = _extract_token(data)
        expires_at = _decode_jwt_exp(token) or (_utc_now() + DEFAULT_TOKEN_TTL)
        state = SessionState(
            token=token,
            expires_at=expires_at.isoformat(),
            refreshed_at=_utc_now().isoformat(),
            account="apikey:{0}...".format(api_key[:8]),
        )
        _write_json(SESSION_PATH, state.to_dict())
        return state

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
            try:
                credentials = self.prompt_and_save_credentials() if force_prompt else self.load_credentials()
            except RuntimeError:
                # 后台服务无账号密码且交互登录被禁用：自动降级到 API Key (PAT) 认证
                return self.login_with_apikey()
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
            state = self.login()
        return state.token

    def auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.ensure_token()}"}

    def _request(self, method: str, path: str, *, params: Optional[dict[str, Any]] = None, json_payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        url = f"{BASE_URL}{path}"
        headers = self.auth_headers()
        try:
            return _http_json(
                method,
                url,
                params=params,
                json_payload=json_payload,
                headers=headers,
                timeout=DEFAULT_TIMEOUT,
            )
        except HTTPError as exc:
            if exc.code != 401:
                raise
            self.login()
            return _http_json(
                method,
                url,
                params=params,
                json_payload=json_payload,
                headers=self.auth_headers(),
                timeout=DEFAULT_TIMEOUT,
            )

    def get(self, path: str, params: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        return self._request("GET", path, params=params)

    def post(self, path: str, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        return self._request("POST", path, json_payload=payload)

    def global_search(self, keyword: str, type_: str = DEFAULT_SEARCH_TYPE) -> dict[str, Any]:
        return self.get("/inner_api/v1.0/common/globalSearch", {"keyword": keyword, "type": type_})

    def resolve_security(self, keyword: str, type_: str = DEFAULT_SEARCH_TYPE) -> dict[str, Any]:
        payload = self.global_search(keyword, type_)
        data = payload.get("data")
        if not isinstance(data, list) or not data:
            raise ValueError(f"VSignals returned no search results for {keyword}")
        keyword_norm = keyword.strip().lower()
        for item in data:
            if not isinstance(item, dict):
                continue
            code = str(item.get("code") or "").strip().lower()
            name = str(item.get("name") or "").strip().lower()
            if keyword_norm and keyword_norm in {code, name}:
                return dict(item)
        return dict(data[0])

    def get_stock_marketdata(self, secu_code: str) -> dict[str, Any]:
        return self.get("/inner_api/v1.0/stock/marketdata", {"secuCode": secu_code})

    def get_index_by_scope(self) -> dict[str, Any]:
        return self.get("/inner_api/v1.0/common/indexByScope")

    def get_sw_industry_level1_list(self) -> list[dict[str, str]]:
        payload = self.get_index_by_scope()
        data = payload.get("data") if isinstance(payload, dict) else None
        items = data.get("swIndustry") if isinstance(data, dict) else None
        results: list[dict[str, str]] = []
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                code = str(item.get("code") or "").strip()
                name = str(item.get("name") or "").strip()
                if code or name:
                    results.append({"code": code, "name": name})
        return results

    def get_security_industry(self, secu_code: str) -> dict[str, Any]:
        payload = self.get_stock_marketdata(secu_code)
        data = payload.get("data") if isinstance(payload, dict) else None
        industry = data.get("industry") if isinstance(data, dict) else None
        levels: list[dict[str, str]] = []
        if isinstance(industry, list):
            for item in industry:
                if not isinstance(item, dict):
                    continue
                code = str(item.get("code") or "").strip()
                name = str(item.get("name") or "").strip()
                if code or name:
                    levels.append({"code": code, "name": name})
        names = [item["name"] for item in levels if item.get("name")]
        return {
            "levels": levels,
            "level1": names[0] if len(names) > 0 else "",
            "level2": names[1] if len(names) > 1 else "",
            "level3": names[2] if len(names) > 2 else "",
        }

    def get_statement(self, secu_code: str, statement: str, *, period: int = 5, report_duration_query: int = 7) -> dict[str, Any]:
        show_type = STATEMENT_TYPES[statement]
        return self.get(
            "/inner_api/v1.0/finance/statement",
            {
                "secuCode": secu_code,
                "financeStatementShowType": show_type,
                "showCumulative": "true",
                "reportDurationQuery": report_duration_query,
                "includeLatest": "false",
                "period": period,
                "dataType": 1,
                "ratio": 3,
            },
        )

    def get_financial_risk_scan(self, secu_code: str) -> dict[str, Any]:
        return self.get(f"/inner_api/v1.0/finance/risk/{secu_code}")

    def get_stock_price_history(
        self,
        secu_code: str,
        *,
        cycle: str = "DayLine",
        date_range: str = "100Y",
        overlay_scores: Optional[list[Any]] = None,
    ) -> dict[str, Any]:
        return self.post(
            "/inner_api/v1.0/stock/analysis_list/series_entanglement",
            {
                "code": secu_code,
                "cycle": cycle,
                "overlayScores": overlay_scores or [],
                "dateRange": date_range,
            },
        )

    def get_index_price_history(
        self,
        secu_code: str,
        *,
        cycle: str = "DayLine",
        date_range: str = "100Y",
        overlay_scores: Optional[list[Any]] = None,
        type_: int = 0,
    ) -> dict[str, Any]:
        return self.post(
            "/inner_api/v1.0/index/analysis_list/series_entanglement",
            {
                "code": secu_code,
                "cycle": cycle,
                "overlayScores": overlay_scores or [],
                "dateRange": date_range,
                "type": type_,
            },
        )

    def get_security_price_history(
        self,
        keyword: str,
        *,
        cycle: str = "DayLine",
        date_range: str = "100Y",
        overlay_scores: Optional[list[Any]] = None,
        search_type: str = DEFAULT_SEARCH_TYPE,
    ) -> dict[str, Any]:
        security = self.resolve_security(keyword, type_=search_type)
        secu_code = str(security.get("code") or keyword)
        secu_type = int(security.get("type") or 0)
        if secu_type == 31:
            return self.get_index_price_history(secu_code, cycle=cycle, date_range=date_range, overlay_scores=overlay_scores)
        if secu_type in (11, 32):
            return self.get_stock_price_history(secu_code, cycle=cycle, date_range=date_range, overlay_scores=overlay_scores)
        raise ValueError(f"unsupported security type: {secu_type}")

    def get_company_announcement_types(self) -> dict[str, Any]:
        """获取公司公告类型层级列表（父类型→子类型）。"""
        return self.get("/inner_api/v1.0/stock/company_announcement/type_list")
    
    def get_company_announcements(
        self,
        secu_code: str,
        *,
        types: Optional[list[int]] = None,
        keyword: str = "",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        sort_field: str = "notice_date",
        sort: int = 1,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        if types is None:
            types = []
        if not start_date or not end_date:
            end = datetime.now().date()
            start = end - timedelta(days=365)
            start_date = start_date or start.isoformat()
            end_date = end_date or end.isoformat()
        return self.post(
            "/inner_api/v1.0/stock/company_announcement/info_list",
            {
                "code": secu_code,
                "types": types,
                "keyword": keyword,
                "startDate": start_date,
                "endDate": end_date,
                "sortField": sort_field,
                "sort": sort,
                "page": page,
                "pageSize": page_size,
            },
        )

    def get_report_post_summary(
        self,
        summary_type: str = "institution_research",
        code: str = "",
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        """获取研究报告摘要列表"""
        params: dict[str, Any] = {
            "SummaryType": summary_type,
            "page": page,
            "size": size,
        }
        if code:
            params["code"] = code
        return self.get("/inner_api/v1.0/post_ai_summary/summary", params=params)

    def get_stock_roll_list(
        self,
        *,
        date_range: str = "6M",
        sort: Optional[int] = None,
        sort_field: str = "",
        sw: Optional[list[str]] = None,
        type_: Optional[int] = None,
    ) -> dict[str, Any]:
        payload = {
            "sort": sort,
            "sortField": sort_field,
            "sw": sw or [],
            "type": type_,
            "dateRange": date_range,
            "subjectCode": DEFAULT_STOCK_ROLL_SUBJECT_CODE,
        }
        return {
            "query": dict(payload),
            "data": self.post("/inner_api/v1.0/stock/list/page", payload),
        }

    def get_stock_roll_summary(self, list_id: str) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if not normalized_id:
            raise ValueError("list_id is required")
        return {
            "query": {"list_id": normalized_id},
            "data": self.get("/inner_api/v1.0/stock/summary", {"listId": normalized_id}),
        }

    def get_stock_roll_holdings(
        self,
        list_id: str,
        *,
        page: int = 1,
        size: int = 20,
        sort: Optional[int] = None,
        sort_field: str = "",
        sw: Optional[list[str]] = None,
        category: int = 0,
        stock_types: Optional[list[str]] = None,
        style_index: Optional[str] = None,
        market_index: Optional[str] = None,
        position_code: Optional[str] = None,
        date_range: Optional[str] = None,
    ) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if not normalized_id:
            raise ValueError("list_id is required")
        normalized_size = max(1, min(size, 100))
        payload = {
            "id": normalized_id,
            "sort": sort,
            "sortField": sort_field,
            "page": max(1, page),
            "size": normalized_size,
            "sw": sw or [],
            "category": category,
            "stockTypes": stock_types,
            "styleIndex": style_index,
            "marketIndex": market_index,
            "positionCode": position_code,
            "dateRange": date_range,
        }
        return {
            "query": dict(payload),
            "data": self.post("/inner_api/v1.0/stock/list", payload),
        }

    def get_stock_roll_performance(
        self,
        list_id: str,
        *,
        date_range: str = "6M",
        is_stock: bool = True,
        industry_codes: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if not normalized_id:
            raise ValueError("list_id is required")
        payload = {
            "id": normalized_id,
            "dateRange": date_range,
            "isStock": is_stock,
            "industryCodes": industry_codes or [],
        }
        return {
            "query": dict(payload),
            "data": self.post("/inner_api/v1.0/strategy_list/customize/back_test/table", payload),
        }

    def get_stock_roll_netvalue(
        self,
        list_id: str,
        *,
        date_range: str = "6M",
        is_stock: bool = True,
        industry_codes: Optional[list[str]] = None,
        type_: Optional[int] = None,
    ) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        if not normalized_id:
            raise ValueError("list_id is required")
        payload = {
            "id": normalized_id,
            "dateRange": date_range,
            "isStock": is_stock,
            "industryCodes": industry_codes or [],
            "type": type_,
        }
        return {
            "query": dict(payload),
            "data": self.post("/inner_api/v1.0/strategy_list/customize/back_test/series", payload),
        }

    def get_stock_roll_backtest(self, list_id: str, *, date_range: str = "6M") -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        return {
            "query": {"list_id": normalized_id, "date_range": date_range},
            "performance": self.get_stock_roll_performance(normalized_id, date_range=date_range),
            "netvalue": self.get_stock_roll_netvalue(normalized_id, date_range=date_range),
        }

    def get_stock_roll_detail(
        self,
        list_id: str,
        *,
        date_range: str = "6M",
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        normalized_id = str(list_id).strip()
        return {
            "query": {
                "list_id": normalized_id,
                "date_range": date_range,
                "page": page,
                "size": max(1, min(size, 100)),
            },
            "summary": self.get_stock_roll_summary(normalized_id),
            "holdings": self.get_stock_roll_holdings(normalized_id, page=page, size=size),
            "backtest": self.get_stock_roll_backtest(normalized_id, date_range=date_range),
        }

    def list_macro_factors(self, keyword: str = "") -> list[dict[str, Any]]:
        return find_macro_factors(keyword)

    def resolve_macro_factor(self, keyword: str) -> dict[str, Any]:
        normalized = keyword.strip().casefold()
        if not normalized:
            raise ValueError("macro factor keyword is required")

        factors = load_macro_factors()
        for factor in factors:
            factor_id = str(factor.get("id") or "").casefold()
            factor_name = str(factor.get("name") or "").casefold()
            if normalized in {factor_id, factor_name}:
                return dict(factor)

        matches = find_macro_factors(keyword, factors=factors)
        if len(matches) == 1:
            return dict(matches[0])
        if not matches:
            raise ValueError(f"VSignals macro factor not found: {keyword}")
        names = ", ".join(f"{item.get('name')}({item.get('id')})" for item in matches[:10])
        raise ValueError(f"multiple macro factors matched {keyword}: {names}")

    def get_macro_factor_data(self, factor_id: str) -> dict[str, Any]:
        factor_id = factor_id.strip()
        if not factor_id:
            raise ValueError("factor_id is required")
        return self.post(
            "/serv_ai/api/v1.0/data_center/data_factor",
            {"id": factor_id},
        )

    def query_macro_factor(self, factor_id: str) -> dict[str, Any]:
        factors = load_macro_factors()
        factor = next((item for item in factors if str(item.get("id") or "") == factor_id.strip()), None)
        return {
            "factor": factor or {"id": factor_id.strip()},
            "data": self.get_macro_factor_data(factor_id),
        }

    def query_macro_indicator(self, keyword: str) -> dict[str, Any]:
        factor = self.resolve_macro_factor(keyword)
        return {
            "factor": factor,
            "data": self.get_macro_factor_data(str(factor.get("id") or "")),
        }
    
    
    def get_company_public_opinion_events(
        self,
        code: str,
        *,
        keyword: str = "",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict[str, Any]:
        return self.post(
            "/inner_api/v1.0/ai_abnormal_stock/event_list",
            {
                "code": code,
                "keyword": keyword,
                "startDate": start_date,  # 直接传字符串，格式 YYYY-MM-DD
                "endDate": end_date,      # 直接传字符串，格式 YYYY-MM-DD
                "page": page,
                "pageSize": page_size,
            },
        )

    def get_company_financial_reports(
        self,
        secu_code: str,
        *,
        report_types: Optional[list[str]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        type_map = {
            "年报": ANNOUNCEMENT_TYPE_ANNUAL,
            "半年报": ANNOUNCEMENT_TYPE_SEMI_ANNUAL,
            "季报": ANNOUNCEMENT_TYPE_QUARTERLY,
        }
        types = [type_map[item] for item in report_types if item in type_map] if report_types else None

        if types is None:
            types = [ANNOUNCEMENT_TYPE_ANNUAL, ANNOUNCEMENT_TYPE_SEMI_ANNUAL, ANNOUNCEMENT_TYPE_QUARTERLY]

        response = self.get_company_announcements(
            secu_code,
            types=types,
            start_date=start_date,
            end_date=end_date,
            page=page,
            page_size=page_size,
        )
        data = response.get("data") if isinstance(response.get("data"), dict) else {}
        values = data.get("values") if isinstance(data.get("values"), list) else []
        columns = data.get("columns") if isinstance(data.get("columns"), list) else []
        column_ids: list[str] = []
        for column in columns:
            if isinstance(column, dict):
                column_ids.append(str(column.get("id") or ""))
            else:
                column_ids.append(str(column))
        reports: list[dict[str, Any]] = []
        for row in values:
            if not isinstance(row, list):
                continue
            item: dict[str, Any] = {}
            for index, value in enumerate(row):
                if index < len(column_ids):
                    item[column_ids[index]] = value
            type_str = str(item.get("type") or "")
            if "季度" in type_str or "一季" in type_str or "三季" in type_str:
                type_name = "季报"
            elif "半年度" in type_str or "半年" in type_str:
                type_name = "半年报"
            elif "年度" in type_str or "年报" in type_str:
                type_name = "年报"
            else:
                type_name = type_str
            title_obj = item.get("title")
            if isinstance(title_obj, dict):
                title_text = str(title_obj.get("title") or "")
                pdf_url = str(title_obj.get("url") or "").strip()
            else:
                title_text = str(title_obj or "")
                pdf_url = ""
            if not pdf_url:
                continue
            reports.append(
                {
                    "title": title_text,
                    "date": str(item.get("notice_date") or ""),
                    "publish_date": str(item.get("publish_date") or ""),
                    "type": type_name,
                    "type_original": type_str,
                    "pdf_url": pdf_url,
                }
            )
        return {
            "security_code": secu_code,
            "reports": reports,
            "total": data.get("count", len(reports)),
            "page": data.get("page", page),
            "page_size": page_size,
        }

    def get_research_reports(
        self,
        *,
        search_word: str = "",
        page: int = 1,
        size: int = 25,
        start_date: str = "2020-01-01",
        end_date: Optional[str] = None,
        groups: Optional[list[str]] = None,
        tags: Optional[list[str]] = None,
        group_ids: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        if end_date is None:
            end_date = datetime.now().date().isoformat()
        resolved_group_ids = self.resolve_research_group_ids(groups or [], existing_group_ids=group_ids or [])
        response = self.post(
            "/inner_api/v1.0/research/report/full",
            {
                "page": page,
                "size": size,
                "startDate": start_date,
                "endDate": end_date,
                "tags": tags or [],
                "groupIds": resolved_group_ids,
                "searchWord": search_word,
            },
        )
        data = response.get("data") if isinstance(response, dict) and isinstance(response.get("data"), dict) else {}
        items = data.get("result") if isinstance(data.get("result"), list) else []
        reports: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            reports.append(
                {
                    "id": str(item.get("id") or ""),
                    "title": str(item.get("title") or ""),
                    "source_title": str(item.get("souceTitle") or item.get("sourceTitle") or ""),
                    "source_sub_title": str(item.get("sourceSubTitle") or ""),
                    "creation_time": str(item.get("creationTime") or ""),
                    "summary": str(item.get("summary") or ""),
                    "group": str(item.get("group") or ""),
                    "authors": [str(author) for author in item.get("author") or []],
                    "preview_url": str(item.get("previewUrl") or ""),
                    "tag": str(item.get("tag") or ""),
                    "is_new": bool(item.get("isNew")),
                    "concern": bool(item.get("concern")),
                    "report_size": item.get("reportSize"),
                    "url": str(item.get("url") or ""),
                    "download_url": str(item.get("url") or ""),
                    "stock_code": str(item.get("stockCode") or ""),
                    "stock_name": str(item.get("stockName") or ""),
                    "raw": item,
                }
            )
        return {
            "search_word": search_word,
            "start_date": start_date,
            "end_date": end_date,
            "groups": groups or [],
            "tags": tags or [],
            "group_ids": resolved_group_ids,
            "total": data.get("total", len(reports)),
            "page": data.get("page", page),
            "size": data.get("size", size),
            "reports": reports,
        }

    def resolve_research_group_ids(
        self,
        groups: list[str],
        *,
        existing_group_ids: Optional[list[str]] = None,
    ) -> list[str]:
        normalized_ids = [group_id.strip() for group_id in (existing_group_ids or []) if group_id and group_id.strip()]
        normalized_groups = [group.strip() for group in groups if group and group.strip()]
        if not normalized_groups:
            return normalized_ids

        uuid_pattern = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
        pending_groups: list[str] = []
        for group in normalized_groups:
            if uuid_pattern.fullmatch(group):
                normalized_ids.append(group)
            else:
                pending_groups.append(group)
        if not pending_groups:
            return list(dict.fromkeys(normalized_ids))

        researcher_payload = self.get_researchers()
        author_to_group_id: dict[str, str] = {}
        for researcher in researcher_payload.get("researchers") or []:
            if not isinstance(researcher, dict):
                continue
            name = str(researcher.get("name") or "").strip()
            group_id = str(researcher.get("group_id") or "").strip()
            if name and group_id:
                author_to_group_id[name] = group_id

        resolved_by_name: dict[str, str] = {}
        unresolved: list[str] = []
        for group_name in pending_groups:
            response = self.post(
                "/inner_api/v1.0/research/report/full",
                {
                    "page": 1,
                    "size": 50,
                    "startDate": "2020-01-01",
                    "endDate": datetime.now().date().isoformat(),
                    "tags": [],
                    "groupIds": [],
                    "searchWord": group_name,
                },
            )
            data = response.get("data") if isinstance(response, dict) and isinstance(response.get("data"), dict) else {}
            items = data.get("result") if isinstance(data.get("result"), list) else []
            group_id = None
            for item in items:
                if not isinstance(item, dict):
                    continue
                if str(item.get("group") or "").strip().casefold() != group_name.casefold():
                    continue
                authors = item.get("author")
                if not isinstance(authors, list):
                    continue
                for author in authors:
                    mapped = author_to_group_id.get(str(author).strip())
                    if mapped:
                        group_id = mapped
                        break
                if group_id:
                    break
            if not group_id:
                unresolved.append(group_name)
                continue
            resolved_by_name[group_name.casefold()] = group_id

        if unresolved:
            unresolved_text = ", ".join(unresolved)
            raise ValueError(f"failed to resolve research groups: {unresolved_text}")

        normalized_ids.extend(resolved_by_name[key] for key in resolved_by_name)
        return list(dict.fromkeys(normalized_ids))

    def get_researchers(self, *, group_id: Optional[str] = None) -> dict[str, Any]:
        response = self.post("/inner_api/v1.0/research/researcher", {"GroupId": group_id})
        data = response.get("data") if isinstance(response, dict) and isinstance(response.get("data"), list) else []
        researchers: list[dict[str, Any]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            researchers.append(
                {
                    "job_number": str(item.get("jobNumber") or ""),
                    "name": str(item.get("name") or ""),
                    "group_id": str(item.get("gId") or ""),
                    "title": str(item.get("title") or ""),
                    "cert_no": str(item.get("certNo") or "").strip(),
                    "email": str(item.get("email") or ""),
                    "account": str(item.get("account") or ""),
                    "phone": str(item.get("phone") or ""),
                    "raw": item,
                }
            )
        return {
            "group_id": group_id,
            "total": len(researchers),
            "researchers": researchers,
        }

    def get_exceed_expectation_list(
        self,
        *,
        page: int = 1,
        size: int = 15,
        sort_field: int = 0,
        sort: Optional[str] = None,
        sw_level1_codes: Optional[list[str]] = None,
        count: int = 1,
        position_code: Optional[str] = None,
    ) -> dict[str, Any]:
        sort_value: Optional[int]
        if sort == "asc":
            sort_value = 0
        elif sort == "desc":
            sort_value = 1
        else:
            sort_value = None
        return self.post(
            "/inner_api/v1.0/exceedExpectation/list",
            {
                "page": page,
                "size": size,
                "sortField": sort_field,
                "sort": sort_value,
                "condition": {
                    "SW1IndustryCode": sw_level1_codes or [],
                    "count": count,
                },
                "positionCode": position_code,
            },
        )


def _to_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def get_cycle_label(cycle: str) -> str:
    return CYCLE_LABELS.get(cycle, cycle)


def _build_security_meta(security: dict[str, Any], keyword: str) -> dict[str, Any]:
    return {
        "code": security.get("code") or keyword,
        "name": security.get("name"),
        "type": security.get("type"),
        "type_name": security.get("typeName"),
    }


def _build_quote_from_history(records: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not records:
        return None
    latest = records[-1]
    previous = records[-2] if len(records) > 1 else None
    close = _to_float(latest.get("close"))
    previous_close = _to_float(previous.get("close")) if previous else None
    price_change = None
    fluctuation_range = None
    if close is not None and previous_close is not None:
        price_change = close - previous_close
        if previous_close:
            fluctuation_range = price_change / previous_close
    return {
        "date": latest.get("date"),
        "open": _to_float(latest.get("open")),
        "high": _to_float(latest.get("high")),
        "low": _to_float(latest.get("low")),
        "close": close,
        "previous_close": previous_close,
        "price_change": price_change,
        "fluctuation_range": fluctuation_range,
        "volume": _to_float(latest.get("volume")),
    }


def _record_at(records: list[dict[str, Any]], index: int) -> Optional[dict[str, Any]]:
    if 0 <= index < len(records):
        return dict(records[index])
    return None


def _parse_note_text(note: Any) -> str:
    text = str(note or "").strip()
    match = re.search(r"\{(.+?)\}", text)
    return match.group(1) if match else text


def _build_chan_kline_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    rows = data.get("rows")
    values = data.get("values")
    columns = data.get("columns")
    if not isinstance(rows, list) or not isinstance(values, list):
        return []
    indicator_names: list[str] = []
    if isinstance(columns, list):
        for column in columns[2:]:
            if isinstance(column, dict):
                indicator_names.append(str(column.get("type") or column.get("name") or "indicator"))
            else:
                indicator_names.append("indicator")
    records: list[dict[str, Any]] = []
    count = min(len(rows), len(values))
    for index in range(count):
        row_values = values[index]
        if not isinstance(row_values, list) or not row_values:
            continue
        kline = row_values[0]
        if not isinstance(kline, list) or len(kline) < 4:
            continue
        record = {
            "index": index,
            "date": str(rows[index]),
            "high": _to_float(kline[0]),
            "low": _to_float(kline[1]),
            "open": _to_float(kline[2]),
            "close": _to_float(kline[3]),
            "volume": _to_float(row_values[1]) if len(row_values) > 1 else None,
            "indicators": {},
        }
        for indicator_index, indicator_name in enumerate(indicator_names, start=2):
            if indicator_index >= len(row_values):
                break
            record["indicators"][indicator_name] = _to_float(row_values[indicator_index])
        records.append(record)
    return records


def _parse_chan_signal(signal_code: str) -> dict[str, Any]:
    match = re.fullmatch(r"([bs])(\d(?:,\d)*)([a-z]*)", signal_code)
    if not match:
        return {
            "signal_code": signal_code,
            "signal_side": None,
            "signal_classes": [],
            "signal_label": signal_code,
            "signal_type_label": signal_code,
            "signal_variant": "",
        }
    side_code, class_part, variant = match.groups()
    classes = [int(item) for item in class_part.split(",") if item.isdigit()]
    numerals = {1: "一", 2: "二", 3: "三"}
    side_label = "买" if side_code == "b" else "卖"
    short_class_label = "".join(numerals.get(item, str(item)) for item in classes)
    short_label = f"{short_class_label}{side_label}" if short_class_label else side_label
    if classes == [1] and variant == "p":
        type_label = f"盘整背驰一类{side_label}点"
    elif classes == [2] and variant == "s":
        type_label = f"类二{side_label}点"
    elif classes == [3] and variant == "a":
        type_label = f"后置三类{side_label}点"
    elif classes == [3] and variant == "b":
        type_label = f"前置三类{side_label}点"
    elif classes == [2, 3] and variant == "b":
        type_label = f"二类+前置三类{side_label}点"
    elif short_class_label:
        type_label = f"{short_class_label}类{side_label}点"
    else:
        type_label = short_label
    variant_labels = {
        "p": "盘整背驰",
        "s": "类二",
        "a": "后置",
        "b": "前置",
    }
    return {
        "signal_code": signal_code,
        "signal_side": "buy" if side_code == "b" else "sell",
        "signal_classes": classes,
        "signal_label": short_label,
        "signal_type_label": type_label,
        "signal_variant": variant,
        "signal_variant_label": variant_labels.get(variant, ""),
    }


def _map_point_patterns(points: list[Any], records: list[dict[str, Any]], *, include_signal: bool = False) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in points or []:
        if not isinstance(item, list) or len(item) < 2:
            continue
        point_index = int(item[0])
        record = _record_at(records, point_index)
        point = {
            "index": point_index,
            "date": records[point_index]["date"] if 0 <= point_index < len(records) else None,
            "value": _to_float(item[1]),
            "record": record,
        }
        if include_signal and len(item) > 2:
            point.update(_parse_chan_signal(str(item[2])))
        result.append(point)
    for index, point in enumerate(result):
        previous_value = result[index - 1]["value"] if index > 0 else None
        next_value = result[index + 1]["value"] if index + 1 < len(result) else None
        point["previous_value"] = previous_value
        point["next_value"] = next_value
        if previous_value is not None and next_value is not None and point["value"] is not None:
            if point["value"] >= previous_value and point["value"] >= next_value:
                point["extreme_type"] = "top"
            elif point["value"] <= previous_value and point["value"] <= next_value:
                point["extreme_type"] = "bottom"
            else:
                point["extreme_type"] = "unknown"
        else:
            point["extreme_type"] = None
    return result


def _map_center_patterns(centers: list[Any], records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for item in centers or []:
        if not isinstance(item, list) or len(item) < 4:
            continue
        start_index = int(item[0])
        end_index = int(item[1])
        result.append(
            {
                "start_index": start_index,
                "end_index": end_index,
                "start_date": records[start_index]["date"] if 0 <= start_index < len(records) else None,
                "end_date": records[end_index]["date"] if 0 <= end_index < len(records) else None,
                "low": _to_float(item[2]),
                "high": _to_float(item[3]),
                "start_record": _record_at(records, start_index),
                "end_record": _record_at(records, end_index),
                "span": end_index - start_index + 1 if end_index >= start_index else None,
                "mid": (_to_float(item[2]) + _to_float(item[3])) / 2 if _to_float(item[2]) is not None and _to_float(item[3]) is not None else None,
                "height": _to_float(item[3]) - _to_float(item[2]) if _to_float(item[2]) is not None and _to_float(item[3]) is not None else None,
            }
        )
    return result


def _last_item(items: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    return dict(items[-1]) if items else None


def _safe_date_key(value: Any) -> str:
    return str(value or "")


def _signal_rank(signal: Optional[dict[str, Any]]) -> tuple[int, str]:
    if not isinstance(signal, dict):
        return (-1, "")
    index = signal.get("index")
    return (int(index) if isinstance(index, int) else -1, _safe_date_key(signal.get("date")))


def _pick_latest_signal(summary: dict[str, Any]) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    latest_buy = summary.get("latest_buy_point") if isinstance(summary, dict) else None
    latest_sell = summary.get("latest_sell_point") if isinstance(summary, dict) else None
    if _signal_rank(latest_buy) >= _signal_rank(latest_sell):
        return (latest_buy, "buy") if isinstance(latest_buy, dict) else (latest_sell, "sell") if isinstance(latest_sell, dict) else (None, None)
    return (latest_sell, "sell") if isinstance(latest_sell, dict) else (latest_buy, "buy") if isinstance(latest_buy, dict) else (None, None)


def _find_latest_center(summary: dict[str, Any]) -> tuple[Optional[dict[str, Any]], Optional[str]]:
    segment_center = summary.get("latest_segment_center") if isinstance(summary, dict) else None
    fenbi_center = summary.get("latest_fenbi_center") if isinstance(summary, dict) else None
    if isinstance(segment_center, dict):
        return segment_center, "segment_center"
    if isinstance(fenbi_center, dict):
        return fenbi_center, "fenbi_center"
    return None, None


def _center_position(latest_close: Optional[float], center: Optional[dict[str, Any]], center_type: Optional[str]) -> dict[str, Any]:
    if latest_close is None:
        return {
            "reference_type": center_type,
            "status": "unknown",
            "status_label": "缺少最新价格，无法判断中枢位置",
            "reference_center": center,
        }
    if not isinstance(center, dict):
        return {
            "reference_type": center_type,
            "status": "no_center",
            "status_label": "无最近中枢可参考",
            "reference_center": None,
        }
    low = _to_float(center.get("low"))
    high = _to_float(center.get("high"))
    if low is None or high is None:
        return {
            "reference_type": center_type,
            "status": "unknown",
            "status_label": "中枢边界不完整，无法判断位置",
            "reference_center": center,
        }
    if latest_close > high:
        status = "above"
        label = "价格位于最近中枢上沿之上，强于中枢震荡区"
    elif latest_close < low:
        status = "below"
        label = "价格位于最近中枢下沿之下，弱于中枢震荡区"
    else:
        status = "inside"
        label = "价格仍在最近中枢区间内，方向未完全展开"
    return {
        "reference_type": center_type,
        "status": status,
        "status_label": label,
        "reference_center": center,
    }


def _signal_sentence(latest_signal: Optional[dict[str, Any]]) -> str:
    if not isinstance(latest_signal, dict):
        return "最近未识别到明确买卖点，当前以段和中枢结构为主。"
    signal_type_label = str(latest_signal.get("signal_type_label") or latest_signal.get("signal_label") or "买卖点")
    signal_date = str(latest_signal.get("date") or "")
    signal_value = latest_signal.get("value")
    return f"最近信号为{signal_date}出现的{signal_type_label}，对应点位约{signal_value}。"


def _segment_sentence(latest_segment: Optional[dict[str, Any]], latest_fenbi: Optional[dict[str, Any]]) -> str:
    parts: list[str] = []
    if isinstance(latest_segment, dict):
        parts.append(f"最近一段拐点在{latest_segment.get('date')}，段位点约{latest_segment.get('value')}。")
    if isinstance(latest_fenbi, dict):
        parts.append(f"最近一笔拐点在{latest_fenbi.get('date')}，笔位点约{latest_fenbi.get('value')}。")
    if parts:
        return " ".join(parts)
    return "当前无足够的分笔或段结构可供判断。"


def _indicator_sentence(latest_record: Optional[dict[str, Any]]) -> str:
    if not isinstance(latest_record, dict):
        return "缺少最新K线，无法补充指标状态。"
    close = latest_record.get("close")
    date = latest_record.get("date")
    return f"最新K线为{date}，收盘约{close}。"


def _cycle_bias_and_state(summary: dict[str, Any], center_position: dict[str, Any]) -> tuple[str, str, str]:
    latest_signal, signal_side = _pick_latest_signal(summary)
    signal_label = str(latest_signal.get("signal_type_label") or latest_signal.get("signal_label") or "") if isinstance(latest_signal, dict) else ""
    center_status = str(center_position.get("status") or "")
    if signal_side == "buy":
        if center_status == "above":
            return "bullish", "买点后延续偏强", f"最近出现{signal_label}，且价格位于最近中枢上方，结构上偏强。"
        if center_status == "inside":
            return "neutral_bullish", "买点后中枢内修复", f"最近出现{signal_label}，价格仍在最近中枢内，结构处于修复确认阶段。"
        return "neutral_bullish", "买点后修复观察", f"最近出现{signal_label}，结构处于修复观察阶段。"
    if signal_side == "sell":
        if center_status == "below":
            return "bearish", "卖点后回撤承压", f"最近出现{signal_label}，且价格回到最近中枢下方，结构上偏弱。"
        if center_status == "inside":
            return "neutral_bearish", "卖点后中枢震荡", f"最近出现{signal_label}，价格仍在最近中枢内，短期进入震荡消化阶段。"
        return "neutral_bearish", "卖点后压力观察", f"最近出现{signal_label}，当前仍需观察卖点后的结构压力。"
    if center_status == "above":
        return "neutral_bullish", "中枢上方运行", "当前未见明确新买卖点，价格位于最近中枢上方，结构略偏强。"
    if center_status == "below":
        return "neutral_bearish", "中枢下方运行", "当前未见明确新买卖点，价格位于最近中枢下方，结构略偏弱。"
    if center_status == "inside":
        return "neutral", "中枢震荡中", "当前未见明确新买卖点，价格仍在最近中枢区间内震荡。"
    return "insufficient", "结构依据不足", "当前缺少足够的买卖点或中枢信息，暂不宜给出明确结构倾向。"


def _build_cycle_interpretation(cycle: str, chanlun: dict[str, Any]) -> dict[str, Any]:
    summary = chanlun.get("summary") if isinstance(chanlun, dict) else {}
    latest_record = summary.get("latest_record") if isinstance(summary, dict) else None
    latest_close = _to_float(latest_record.get("close")) if isinstance(latest_record, dict) else None
    latest_signal, signal_side = _pick_latest_signal(summary if isinstance(summary, dict) else {})
    center, center_type = _find_latest_center(summary if isinstance(summary, dict) else {})
    center_position = _center_position(latest_close, center, center_type)
    bias, trend_state, basis_sentence = _cycle_bias_and_state(summary if isinstance(summary, dict) else {}, center_position)
    structure_basis = {
        "latest_signal": latest_signal,
        "latest_signal_side": signal_side,
        "latest_segment": summary.get("latest_segment") if isinstance(summary, dict) else None,
        "latest_fenbi": summary.get("latest_fenbi") if isinstance(summary, dict) else None,
        "latest_segment_center": summary.get("latest_segment_center") if isinstance(summary, dict) else None,
        "latest_fenbi_center": summary.get("latest_fenbi_center") if isinstance(summary, dict) else None,
        "latest_record": latest_record,
    }
    narrative = " ".join(
        [
            basis_sentence,
            center_position["status_label"],
            _signal_sentence(latest_signal),
            _segment_sentence(structure_basis["latest_segment"], structure_basis["latest_fenbi"]),
            _indicator_sentence(latest_record),
        ]
    ).strip()
    return {
        "cycle": cycle,
        "cycle_label": get_cycle_label(cycle),
        "trend_state": trend_state,
        "bias": bias,
        "latest_signal": latest_signal,
        "center_position": center_position,
        "structure_basis": structure_basis,
        "narrative": narrative,
    }


def _overall_bias(cycle_interpretations: dict[str, dict[str, Any]]) -> dict[str, str]:
    bias_scores = {
        "bullish": 2,
        "neutral_bullish": 1,
        "neutral": 0,
        "neutral_bearish": -1,
        "bearish": -2,
        "insufficient": 0,
    }
    ordered_cycles = ["DayLine", "WeekLine", "MonthLine"]
    scores = {
        cycle: bias_scores.get(str(item.get("bias") or ""), 0)
        for cycle, item in cycle_interpretations.items()
        if isinstance(item, dict)
    }
    cycle_count = len(scores)
    cycle_scope_label = "单周期" if cycle_count <= 1 else "多周期"
    non_zero = [score for score in scores.values() if score != 0]
    if not non_zero:
        return {
            "bias": "中性",
            "alignment": "依据不足",
            "key_observation": f"当前{cycle_scope_label}可用结构依据有限，暂以中性观察为主。",
        }
    positive = all(score > 0 for score in non_zero)
    negative = all(score < 0 for score in non_zero)
    if positive:
        bias = "短中期偏强" if cycle_count > 1 else "单周期偏强"
        alignment = "多周期基本同向" if cycle_count > 1 else "单周期"
        key_observation = "日周月结构整体偏多，当前以强势延续或修复后的上行观察为主。" if cycle_count > 1 else "当前周期结构偏多，以强势延续或修复后的上行观察为主。"
    elif negative:
        bias = "中长期承压" if cycle_count > 1 else "单周期承压"
        alignment = "多周期基本同向" if cycle_count > 1 else "单周期"
        key_observation = "日周月结构整体偏空，当前以卖点后的压力与回撤观察为主。" if cycle_count > 1 else "当前周期结构偏空，以卖点后的压力与回撤观察为主。"
    else:
        day_score = scores.get("DayLine", 0)
        week_score = scores.get("WeekLine", 0)
        month_score = scores.get("MonthLine", 0)
        if day_score > 0 and week_score <= 0:
            bias = "短线修复，中周期待确认"
            alignment = "多周期分化"
            key_observation = "日线修复强于周线，短线有改善，但中周期尚未完全转强。"
        elif month_score < 0:
            bias = "短强长压"
            alignment = "多周期分化"
            key_observation = "短周期存在修复，但月线仍保留较强压力，需防范中长期反复。"
        else:
            bias = "多周期分化"
            alignment = "多周期分化"
            strongest_cycle = next((cycle for cycle in ordered_cycles if scores.get(cycle, 0) > 0), None)
            weakest_cycle = next((cycle for cycle in reversed(ordered_cycles) if scores.get(cycle, 0) < 0), None)
            strongest_label = get_cycle_label(strongest_cycle) if strongest_cycle else "短周期"
            weakest_label = get_cycle_label(weakest_cycle) if weakest_cycle else "长周期"
            key_observation = f"{strongest_label}与{weakest_label}结论不完全一致，当前更接近多周期分化格局。"
    return {
        "bias": bias,
        "alignment": alignment,
        "key_observation": key_observation,
    }


def build_multi_cycle_interpretation(cycle_payloads: dict[str, dict[str, Any]]) -> dict[str, Any]:
    cycle_interpretations = {
        cycle: _build_cycle_interpretation(cycle, payload)
        for cycle, payload in cycle_payloads.items()
        if isinstance(payload, dict)
    }
    return {
        "cycles": cycle_interpretations,
        "overall": _overall_bias(cycle_interpretations),
        "disclaimer": "该解读仅基于 VSignals 返回的缠论结构与价格数据做中性技术分析，不构成收益承诺或确定性交易建议。",
    }


def parse_chanlun_payload(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise ValueError("invalid chanlun payload")
    records = _build_chan_kline_records(payload)
    patterns = data.get("patterns") if isinstance(data.get("patterns"), dict) else {}
    parsed_notes = [_parse_note_text(note) for note in list(data.get("notes") or [])]
    indicator_columns = []
    for column in data.get("columns") or []:
        if not isinstance(column, dict):
            continue
        column_type = str(column.get("type") or "")
        if column_type.startswith("entanglement_"):
            indicator_columns.append(
                {
                    "type": column_type,
                    "name": str(column.get("name") or ""),
                    "unit": str(column.get("unit") or ""),
                }
            )
    fenbi = _map_point_patterns(patterns.get("fb") or [], records)
    fenbi_centers = _map_center_patterns(patterns.get("fbZs") or [], records)
    segments = _map_point_patterns(patterns.get("seg") or [], records)
    segment_centers = _map_center_patterns(patterns.get("segZs") or [], records)
    buy_points = _map_point_patterns(patterns.get("buy") or [], records, include_signal=True)
    sell_points = _map_point_patterns(patterns.get("sell") or [], records, include_signal=True)
    parsed = {
        "notes": list(data.get("notes") or []),
        "note_texts": parsed_notes,
        "columns": [dict(column) for column in data.get("columns") or [] if isinstance(column, dict)],
        "indicators": indicator_columns,
        "records": records,
        "patterns": {
            "fenbi": fenbi,
            "fenbi_centers": fenbi_centers,
            "segments": segments,
            "segment_centers": segment_centers,
            "buy_points": buy_points,
            "sell_points": sell_points,
        },
        "pattern_aliases": {
            "fb": fenbi,
            "fb_zs": fenbi_centers,
            "seg": segments,
            "seg_zs": segment_centers,
            "buy": buy_points,
            "sell": sell_points,
        },
        "pattern_metadata": {
            "fb": {"name": "分笔", "normalized_key": "fenbi"},
            "fbZs": {"name": "分笔中枢", "normalized_key": "fenbi_centers"},
            "seg": {"name": "段", "normalized_key": "segments"},
            "segZs": {"name": "段中枢", "normalized_key": "segment_centers"},
            "buy": {"name": "买点", "normalized_key": "buy_points"},
            "sell": {"name": "卖点", "normalized_key": "sell_points"},
        },
        "raw_patterns": patterns,
    }
    latest_record = records[-1] if records else None
    parsed["summary"] = {
        "latest_record": {
            "date": latest_record.get("date"),
            "close": latest_record.get("close"),
            "high": latest_record.get("high"),
            "low": latest_record.get("low"),
        } if latest_record else None,
        "latest_buy_point": _last_item(parsed["patterns"]["buy_points"]),
        "latest_sell_point": _last_item(parsed["patterns"]["sell_points"]),
        "latest_fenbi_center": _last_item(parsed["patterns"]["fenbi_centers"]),
        "latest_segment_center": _last_item(parsed["patterns"]["segment_centers"]),
        "latest_fenbi": _last_item(parsed["patterns"]["fenbi"]),
        "latest_segment": _last_item(parsed["patterns"]["segments"]),
        "counts": {
            "records": len(records),
            "fenbi": len(parsed["patterns"]["fenbi"]),
            "fenbi_centers": len(parsed["patterns"]["fenbi_centers"]),
            "segments": len(parsed["patterns"]["segments"]),
            "segment_centers": len(parsed["patterns"]["segment_centers"]),
            "buy_points": len(parsed["patterns"]["buy_points"]),
            "sell_points": len(parsed["patterns"]["sell_points"]),
        },
    }
    return parsed


def get_market_quote_data(
    client: VSignalsClient,
    keyword: str,
    *,
    search_type: str = DEFAULT_SEARCH_TYPE,
) -> dict[str, Any]:
    security = client.resolve_security(keyword, type_=search_type)
    security_meta = _build_security_meta(security, keyword)
    security_type = int(security.get("type") or 0)

    if security_type == 11:
        payload = client.get_stock_marketdata(str(security_meta["code"]))
        marketdata = payload.get("data") if isinstance(payload, dict) else None
        return {
            "security": security_meta,
            "quote_source": "stock_marketdata",
            "available": isinstance(marketdata, dict),
            "quote": marketdata if isinstance(marketdata, dict) else None,
            "raw_marketdata": payload,
        }

    history = get_market_history_data(client, str(security_meta["code"]), cycle="DayLine", date_range="1M", search_type=search_type)
    records = history.get("history", {}).get("records") if isinstance(history, dict) else None
    quote = _build_quote_from_history(records if isinstance(records, list) else [])
    available = quote is not None
    reason = None
    if not available and security_type == 32:
        reason = "VSignals 当前未返回 ETF 行情快照或缠论历史数据"
    elif not available:
        reason = "VSignals 当前未返回可用行情数据"
    return {
        "security": security_meta,
        "quote_source": "series_entanglement_latest_bar",
        "available": available,
        "quote": quote,
        "reason": reason,
        "history_summary": history.get("history", {}).get("summary") if isinstance(history, dict) else None,
    }


def get_market_history_data(
    client: VSignalsClient,
    keyword: str,
    *,
    cycle: str = "DayLine",
    date_range: str = "100Y",
    overlay_scores: Optional[list[Any]] = None,
    search_type: str = DEFAULT_SEARCH_TYPE,
) -> dict[str, Any]:
    security = client.resolve_security(keyword, type_=search_type)
    payload = client.get_security_price_history(
        str(security.get("code") or keyword),
        cycle=cycle,
        date_range=date_range,
        overlay_scores=overlay_scores,
        search_type=search_type,
    )
    parsed = parse_chanlun_payload(payload)
    return {
        "security": _build_security_meta(security, keyword),
        "cycle": cycle,
        "cycle_label": get_cycle_label(cycle),
        "date_range": date_range,
        "history": {
            "notes": parsed["notes"],
            "columns": parsed["columns"],
            "records": parsed["records"],
            "summary": {
                "latest_record": parsed["summary"]["latest_record"],
                "counts": {
                    "records": parsed["summary"]["counts"]["records"],
                },
            },
        },
    }


def get_chanlun_data(
    client: VSignalsClient,
    keyword: str,
    *,
    cycle: str = "DayLine",
    date_range: str = "100Y",
    overlay_scores: Optional[list[Any]] = None,
    search_type: str = DEFAULT_SEARCH_TYPE,
) -> dict[str, Any]:
    security = client.resolve_security(keyword, type_=search_type)
    payload = client.get_security_price_history(
        str(security.get("code") or keyword),
        cycle=cycle,
        date_range=date_range,
        overlay_scores=overlay_scores,
        search_type=search_type,
    )
    chanlun = parse_chanlun_payload(payload)
    return {
        "security": _build_security_meta(security, keyword),
        "cycle": cycle,
        "cycle_label": get_cycle_label(cycle),
        "date_range": date_range,
        "chanlun": chanlun,
        "interpretation": {
            "cycles": {
                cycle: _build_cycle_interpretation(cycle, chanlun),
            },
            "overall": _overall_bias({cycle: _build_cycle_interpretation(cycle, chanlun)}),
            "disclaimer": "该解读仅基于 VSignals 返回的缠论结构与价格数据做中性技术分析，不构成收益承诺或确定性交易建议。",
        },
    }


def get_multi_cycle_chanlun_data(
    client: VSignalsClient,
    keyword: str,
    *,
    cycles: tuple[str, ...] = ("DayLine", "WeekLine", "MonthLine"),
    date_range: str = "100Y",
    overlay_scores: Optional[list[Any]] = None,
    search_type: str = DEFAULT_SEARCH_TYPE,
) -> dict[str, Any]:
    security = client.resolve_security(keyword, type_=search_type)
    code = str(security.get("code") or keyword)
    result = {
        "security": _build_security_meta(security, keyword),
        "date_range": date_range,
        "cycle_labels": dict(CYCLE_LABELS),
        "cycles": {},
    }
    for cycle in cycles:
        payload = client.get_security_price_history(
            code,
            cycle=cycle,
            date_range=date_range,
            overlay_scores=overlay_scores,
            search_type=search_type,
        )
        result["cycles"][cycle] = parse_chanlun_payload(payload)
    result["interpretation"] = build_multi_cycle_interpretation(result["cycles"])
    return result


import sys
_curr_mod = sys.modules[__name__]
sys.modules["vsignals_client._base"] = _curr_mod
sys.modules["vsignals_client._market"] = _curr_mod
sys.modules["vsignals_client._roll"] = _curr_mod
sys.modules["vsignals_client._auth"] = _curr_mod
sys.modules["vsignals_client._industry"] = _curr_mod
