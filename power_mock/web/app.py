"""
FastAPI Dynamic Mock Server and Management API for power-mock.
Developed by Power Development.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
import time
from collections import deque
from typing import Any, Optional

import httpx
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from power_mock import __author__, __version__
from power_mock.core.matcher import (
    compile_route_pattern,
    match_active_route,
    render_body_with_params,
)
from power_mock.core.models import (
    SUPPORTED_METHODS,
    MockRoute,
    MockRouteCreate,
    MockRouteUpdate,
    PublicApiInspectRequest,
    RequestLogEntry,
)
from power_mock.core.storage import RouteStorage, RouteStorageError
from power_mock.web.ui import STATIC_DIR, render_dashboard_html

_HOP_BY_HOP_HEADERS = {"content-length", "transfer-encoding", "connection"}


class RequestLogStore:
    """Bounded thread-safe in-memory store for recent mock HTTP requests."""

    def __init__(self, maxlen: int = 100) -> None:
        self._logs: deque[RequestLogEntry] = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def add(self, entry: RequestLogEntry) -> None:
        with self._lock:
            self._logs.appendleft(entry)

    def list_logs(self) -> list[RequestLogEntry]:
        with self._lock:
            return list(self._logs)

    def clear(self) -> None:
        with self._lock:
            self._logs.clear()


def create_app(storage: RouteStorage, max_logs: int = 100) -> FastAPI:
    """Create and configure the FastAPI application for power-mock."""
    app = FastAPI(
        title="Power Development API Server",
        description="Dynamic API Mock Server with Interactive Dashboard by Power Development",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    log_store = RequestLogStore(maxlen=max_logs)
    app.state.storage = storage
    app.state.log_store = log_store

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if STATIC_DIR.is_dir():
        app.mount("/_power_mock/static", StaticFiles(directory=str(STATIC_DIR)), name="power_mock_static")

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": "بيانات الطلب غير صالحة",
                "details": jsonable_encoder(exc.errors()),
                "powered_by": __author__,
            },
        )

    @app.exception_handler(RouteStorageError)
    async def storage_exception_handler(_request: Request, exc: RouteStorageError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": str(exc),
                "powered_by": __author__,
            },
        )

    @app.get("/_power_mock/ui", response_class=HTMLResponse, include_in_schema=False)
    @app.get("/_ui", response_class=HTMLResponse, include_in_schema=False)
    async def dashboard_ui() -> HTMLResponse:
        return HTMLResponse(content=render_dashboard_html(version=__version__))

    @app.get("/_power_mock/api/routes")
    async def list_routes() -> dict[str, Any]:
        routes = [route.model_dump(mode="json") for route in storage.list_routes()]
        return {"routes": routes, "count": len(routes), "powered_by": __author__}

    @app.post("/_power_mock/api/routes", status_code=status.HTTP_201_CREATED)
    async def create_route(payload: MockRouteCreate) -> dict[str, Any]:
        created = storage.create_route(payload)
        return {"route": created.model_dump(mode="json"), "message": "تمت إضافة المسار بنجاح"}

    @app.put("/_power_mock/api/routes/{route_id}")
    async def update_route(route_id: str, payload: MockRouteUpdate) -> dict[str, Any]:
        updated = storage.update_route(route_id, payload)
        if updated is None:
            raise HTTPException(status_code=404, detail="المسار المطلوب غير موجود")
        return {"route": updated.model_dump(mode="json"), "message": "تم تحديث المسار بنجاح"}

    @app.delete("/_power_mock/api/routes/{route_id}")
    async def delete_route(route_id: str) -> dict[str, Any]:
        deleted = storage.delete_route(route_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="المسار المطلوب غير موجود")
        return {"deleted": True, "id": route_id, "message": "تم حذف المسار بنجاح"}

    @app.patch("/_power_mock/api/routes/{route_id}/toggle")
    async def toggle_route(route_id: str) -> dict[str, Any]:
        toggled = storage.toggle_route(route_id)
        if toggled is None:
            raise HTTPException(status_code=404, detail="المسار المطلوب غير موجود")
        state_label = "مفعّل" if toggled.enabled else "معطّل"
        return {
            "route": toggled.model_dump(mode="json"),
            "message": f"تم تغيير حالة المسار إلى {state_label}",
        }

    @app.get("/_power_mock/api/logs")
    async def get_logs() -> dict[str, Any]:
        logs = [entry.model_dump(mode="json") for entry in log_store.list_logs()]
        return {"logs": logs, "count": len(logs)}

    @app.delete("/_power_mock/api/logs")
    async def clear_logs() -> dict[str, Any]:
        log_store.clear()
        return {"cleared": True, "message": "تم مسح سجل الطلبات"}

    @app.post("/_power_mock/api/inspect")
    async def inspect_public_api(payload: PublicApiInspectRequest) -> dict[str, Any]:
        """Forward a test request to an external/public API (e.g., Discord, GitHub) without CORS limits."""
        started_at = time.perf_counter()
        request_kwargs: dict[str, Any] = {
            "method": payload.method,
            "url": payload.url,
            "headers": payload.headers,
        }
        if payload.body is not None and payload.method in ("POST", "PUT", "PATCH"):
            if isinstance(payload.body, (dict, list)):
                request_kwargs["json"] = payload.body
            else:
                request_kwargs["content"] = str(payload.body)

        try:
            async with httpx.AsyncClient(
                follow_redirects=True,
                timeout=payload.timeout_seconds,
            ) as client:
                response = await client.request(**request_kwargs)
        except httpx.TimeoutException as exc:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail=f"انتهت مهلة الاتصال بالخادم الخارجي ({payload.timeout_seconds} ثانية): {exc}",
            ) from exc
        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"تعذر الاتصال بالرابط الخارجي: {exc}",
            ) from exc

        elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
        log_store.add(
            RequestLogEntry(
                method=payload.method,
                path=str(response.url),
                status_code=response.status_code,
                response_time_ms=elapsed_ms,
                matched_route_id=None,
            )
        )
        raw_text = response.text
        parsed_body: Any = raw_text
        is_json = False
        try:
            parsed_body = response.json()
            is_json = True
        except (ValueError, json.JSONDecodeError):
            pass

        return {
            "status_code": response.status_code,
            "response_time_ms": elapsed_ms,
            "final_url": str(response.url),
            "headers": dict(response.headers),
            "body": parsed_body,
            "is_json": is_json,
            "powered_by": __author__,
        }

    @app.api_route("/{full_path:path}", methods=list(SUPPORTED_METHODS))
    async def mock_dispatcher(request: Request, full_path: str) -> JSONResponse:
        started_at = time.perf_counter()
        request_path = f"/{full_path}" if full_path else "/"
        method = request.method.upper()

        routes = storage.list_routes()
        match_result = match_active_route(routes, method, request_path)
        if match_result is None and method == "OPTIONS":
            allowed_methods = sorted({
                r.method
                for r in routes
                if r.enabled and compile_route_pattern(r.path)[0].match(request_path)
            })
            if allowed_methods:
                elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
                log_store.add(
                    RequestLogEntry(
                        method=method,
                        path=request_path,
                        status_code=200,
                        response_time_ms=elapsed_ms,
                        matched_route_id=None,
                    )
                )
                return JSONResponse(
                    status_code=200,
                    content={"allowed_methods": allowed_methods, "powered_by": __author__},
                    headers={"Allow": ", ".join([*allowed_methods, "OPTIONS"])},
                )

        if match_result is None:
            elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
            log_store.add(
                RequestLogEntry(
                    method=method,
                    path=request_path,
                    status_code=404,
                    response_time_ms=elapsed_ms,
                    matched_route_id=None,
                )
            )
            return JSONResponse(
                status_code=404,
                content={
                    "error": "Mock route not found or disabled",
                    "method": method,
                    "path": request_path,
                    "hint": "Manage routes via /_power_mock/ui or /_ui",
                    "powered_by": __author__,
                },
            )

        route, path_params = match_result
        if route.delay_ms > 0:
            await asyncio.sleep(route.delay_ms / 1000.0)

        rendered_body = render_body_with_params(route.body, path_params)
        safe_headers = {
            k: v
            for k, v in route.headers.items()
            if k.lower() not in _HOP_BY_HOP_HEADERS
        }

        elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
        log_store.add(
            RequestLogEntry(
                method=method,
                path=request_path,
                status_code=route.status_code,
                response_time_ms=elapsed_ms,
                matched_route_id=route.id,
                path_params=path_params,
            )
        )

        return JSONResponse(
            status_code=route.status_code,
            content=rendered_body,
            headers=safe_headers,
        )

    return app
