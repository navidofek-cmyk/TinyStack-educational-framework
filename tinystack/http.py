# HTTP vrstva — Request, Response, Router.
# Přeneseno z TinyAPI s drobnými rozšířeními pro TinyStack.

import asyncio
import inspect
import json
import re
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import parse_qs


# ============================================================
# REQUEST
# ============================================================


class Request:
    def __init__(self, method, path, query_string="", body=b"", headers=None):
        self.method = method.upper()
        self.path = path
        self.headers = headers or {}
        self._body = body
        self._query_string = query_string
        self._query_params = None

    @property
    def query_params(self):
        if self._query_params is None:
            parsed = parse_qs(self._query_string)
            self._query_params = {k: v[0] if len(v) == 1 else v for k, v in parsed.items()}
        return self._query_params

    def json(self):
        return json.loads(self._body)

    def text(self):
        return self._body.decode("utf-8")

    def __repr__(self):
        return f"Request({self.method} {self.path})"


# ============================================================
# RESPONSE
# ============================================================

STATUS_TEXTS = {
    200: "OK",
    201: "Created",
    204: "No Content",
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    422: "Unprocessable Entity",
    500: "Internal Server Error",
}


class Response:
    def __init__(self, content=None, status_code=200, headers=None):
        self.status_code = status_code
        self.headers = dict(headers) if headers else {}

        if isinstance(content, (dict, list)):
            self.body = json.dumps(content, ensure_ascii=False).encode("utf-8")
            self.headers.setdefault("Content-Type", "application/json")
        elif isinstance(content, str):
            self.body = content.encode("utf-8")
            self.headers.setdefault("Content-Type", "text/plain; charset=utf-8")
        elif isinstance(content, bytes):
            self.body = content
        elif content is None:
            self.body = b""
        else:
            self.body = str(content).encode("utf-8")
            self.headers.setdefault("Content-Type", "text/plain; charset=utf-8")

    @property
    def status_text(self):
        return STATUS_TEXTS.get(self.status_code, "Unknown")

    def __repr__(self):
        return f"Response(status={self.status_code})"


# ============================================================
# ROUTER
# ============================================================


@dataclass
class Route:
    path: str
    method: str
    handler: Callable
    _pattern: re.Pattern = field(init=False, repr=False)
    _param_names: list = field(init=False, repr=False)

    def __post_init__(self):
        param_names = []

        def replace(m):
            param_names.append(m.group(1))
            return f"(?P<{m.group(1)}>[^/]+)"

        pattern = re.sub(r"\{(\w+)\}", replace, self.path)
        self._pattern = re.compile(f"^{pattern}$")
        self._param_names = param_names

    def match(self, path, method):
        if self.method != method.upper():
            return None
        m = self._pattern.match(path)
        return m.groupdict() if m else None


class Router:
    def __init__(self):
        self.routes: list[Route] = []

    def add_route(self, path, method, handler):
        self.routes.append(Route(path=path, method=method, handler=handler))

    def _make_decorator(self, method):
        def decorator_factory(path):
            def decorator(func):
                self.add_route(path, method, func)
                return func

            return decorator

        return decorator_factory

    def get(self, path):
        return self._make_decorator("GET")(path)

    def post(self, path):
        return self._make_decorator("POST")(path)

    def put(self, path):
        return self._make_decorator("PUT")(path)

    def delete(self, path):
        return self._make_decorator("DELETE")(path)

    def patch(self, path):
        return self._make_decorator("PATCH")(path)

    def resolve(self, path, method):
        for route in self.routes:
            params = route.match(path, method)
            if params is not None:
                return route, params
        return None, {}

    def __repr__(self):
        lines = [f"Router ({len(self.routes)} routes):"]
        for r in self.routes:
            lines.append(f"  {r.method:6} {r.path} -> {r.handler.__name__}()")
        return "\n".join(lines)


# ============================================================
# PARAMETER RESOLUTION (zjednodušeno z TinyAPI)
# ============================================================

COERCE_TYPES = {int, float, bool, str}


def _coerce(value, target_type):
    if target_type is bool:
        return value.lower() in ("1", "true", "yes")
    if target_type in (int, float):
        return target_type(value)
    return value


async def resolve_params(handler, request, path_params, depends_class):
    """Zjistí co handler potřebuje a naplní argumenty."""
    from typing import get_type_hints

    try:
        hints = get_type_hints(handler)
    except Exception:
        hints = {}

    sig = inspect.signature(handler)
    kwargs = {}

    for name, param in sig.parameters.items():
        annotated = hints.get(name)

        if annotated is not None and getattr(annotated, "__name__", "") == "Request":
            kwargs[name] = request
            continue

        if depends_class and isinstance(param.default, depends_class):
            dep = param.default.dependency
            dep_kwargs = await resolve_params(dep, request, path_params, depends_class)
            kwargs[name] = (
                (await dep(**dep_kwargs)) if asyncio.iscoroutinefunction(dep) else dep(**dep_kwargs)
            )
            continue

        if name in path_params:
            kwargs[name] = _coerce(path_params[name], annotated or str)
            continue

        if name in request.query_params:
            kwargs[name] = _coerce(request.query_params[name], annotated or str)
            continue

        if param.default is not inspect.Parameter.empty:
            kwargs[name] = param.default
            continue

        raise TypeError(f"Chybí parametr: '{name}'")

    return kwargs
