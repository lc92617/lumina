"""Routes explicitly exposed through the Lumina gateway."""

import re

from fastapi.routing import APIRoute
from starlette.convertors import StringConvertor, register_url_convertor
from starlette.routing import BaseRoute, Match
from starlette.types import Scope


class StockCodeConvertor(StringConvertor):
    regex = r"[A-Za-z0-9.]+"


class PriceDateConvertor(StringConvertor):
    regex = r"[0-9-]+"


register_url_convertor("pilot_stock", StockCodeConvertor())
register_url_convertor("pilot_date", PriceDateConvertor())

_STATIC_ASSET = re.compile(r"/static/(?:css|images|js|vendor)/[A-Za-z0-9_.-]+")


class GatewayRoute(APIRoute):
    """A business endpoint exposed through either gateway entry point."""


class GatewayApiRoute(GatewayRoute):
    """Bearer-authenticated APIs, never exposed through the iframe cookie."""


class GatewayUiRoute(GatewayRoute):
    """An endpoint reserved for the embedded UI."""


def is_gateway_route(routes: list[BaseRoute], scope: Scope, pilot_ui: bool) -> bool:
    path = scope["path"]
    raw_path = scope.get("raw_path")
    if path.endswith("//") or (raw_path is not None and raw_path != path.encode()):
        return False

    if pilot_ui and scope["method"] in {"GET", "HEAD"} and _STATIC_ASSET.fullmatch(path):
        return True

    if not pilot_ui and path.endswith("/"):
        return False

    route = _matching_route(routes, scope)
    if route is None and pilot_ui and path != "/" and path.endswith("/"):
        # Let FastAPI redirect the embedded request to the canonical URL.
        route = _matching_route(routes, {**scope, "path": path.removesuffix("/")})
    if pilot_ui:
        return isinstance(route, GatewayRoute) and not isinstance(route, GatewayApiRoute)
    return isinstance(route, GatewayRoute) and not isinstance(route, GatewayUiRoute)


def _matching_route(routes: list[BaseRoute], scope: Scope) -> BaseRoute | None:
    for route in routes:
        match, _ = route.matches(scope)
        if match is Match.FULL:
            return route
    return None
