from __future__ import annotations

import re
from typing import Any, Optional

from power_mock.core.models import MockRoute

_PARAM_SEGMENT_RE = re.compile(r"^\{([a-zA-Z_][a-zA-Z0-9_]*)\}$")


def compile_route_pattern(route_path: str) -> tuple[re.Pattern[str], int, int]:
    if route_path == "/":
        return re.compile(r"^/$"), 1, 0

    segments = route_path.strip("/").split("/")
    regex_parts: list[str] = []
    static_count = 0
    param_count = 0

    for segment in segments:
        param_match = _PARAM_SEGMENT_RE.match(segment)
        if param_match:
            param_name = param_match.group(1)
            regex_parts.append(f"(?P<{param_name}>[^/]+)")
            param_count += 1
        else:
            regex_parts.append(re.escape(segment))
            static_count += 1

    pattern = re.compile(r"^/" + "/".join(regex_parts) + r"$")
    return pattern, static_count, param_count


def render_body_with_params(body: Any, path_params: dict[str, str]) -> Any:
    if not path_params:
        return body
    if isinstance(body, str):
        rendered = body
        for key, value in path_params.items():
            rendered = rendered.replace(f"{{{{{key}}}}}", value)
        return rendered
    if isinstance(body, list):
        return [render_body_with_params(item, path_params) for item in body]
    if isinstance(body, dict):
        return {k: render_body_with_params(v, path_params) for k, v in body.items()}
    return body


def match_active_route(
    routes: list[MockRoute],
    method: str,
    request_path: str,
) -> Optional[tuple[MockRoute, dict[str, str]]]:
    normalized_path = request_path if request_path.startswith("/") else f"/{request_path}"
    if len(normalized_path) > 1 and normalized_path.endswith("/"):
        normalized_path = normalized_path.rstrip("/")

    upper_method = method.upper()
    candidates: list[tuple[tuple[int, int, int], MockRoute, dict[str, str]]] = []

    for route in routes:
        if not route.enabled or route.method != upper_method:
            continue
        pattern, static_count, param_count = compile_route_pattern(route.path)
        match = pattern.match(normalized_path)
        if match:
            score = (1 if param_count == 0 else 0, static_count, -param_count)
            candidates.append((score, route, match.groupdict()))

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[0], reverse=True)
    _, best_route, params = candidates[0]
    return best_route, params
