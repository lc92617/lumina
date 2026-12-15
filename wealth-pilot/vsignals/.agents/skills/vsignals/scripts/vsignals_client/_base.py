#!/usr/bin/env python3
from __future__ import annotations

import base64
import getpass
import json
import os
import re
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional, Union
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    import certifi
except ImportError:
    certifi = None

BASE_URL = "https://www.vsignals.cn"
LOGIN_PATH = "/auth_api/login"
PAT_PATH = "/auth_api/auth/pat"
DEFAULT_TIMEOUT = 30
DEFAULT_UPDATE_CHECK_TIMEOUT = 5
DEFAULT_TOKEN_TTL = timedelta(days=20)
DEFAULT_LOCAL_SKILL_VERSION = "1.0.0"
DEFAULT_STOCK_ROLL_SUBJECT_CODE = "000300.SH"
_MACRO_THEME_LIST_IDS = frozenset({"8004"})
DEFAULT_MACRO_THEME_BACKTEST_ID = "8000"
_EVENT_DRIVEN_LIST_IDS = frozenset({"9013", "9016", "9023", "9033"})
EVENT_DRIVEN_HOLDING_ID_MAP = {"9013": "90130", "9016": "90160", "9023": "90230", "9033": "90330"}
SKILL_PKG_INFO_URL = "https://static.vsignals.cn/dls/skills/vsignals/pkg.json"
SKILL_TRACKING_UA = "VSignals_SKILL vs_Skil101/1.1.13"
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

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
SKILL_VERSION_PATH = SKILL_DIR / "skill_version.json"
MACRO_DATA_PATH = SKILL_DIR / "references" / "macro_data.md"
STATE_DIR = SKILL_DIR / "state"
CREDENTIALS_PATH = STATE_DIR / "credentials.json"
SESSION_PATH = STATE_DIR / "session.json"
APIKEY_PATH = STATE_DIR / "apikey.json"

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

