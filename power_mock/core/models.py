"""
Data models and validation schemas for power-mock.
Developed by Power Development.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

SUPPORTED_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


def normalize_route_path(raw_path: str) -> str:
    """Normalize a mock route path so it always starts with '/'."""
    if not isinstance(raw_path, str):
        raise ValueError("يجب أن يكون المسار نصاً صالحاً.")
    cleaned = raw_path.strip()
    if not cleaned:
        raise ValueError("لا يمكن أن يكون المسار فارغاً.")
    if not cleaned.startswith("/"):
        cleaned = f"/{cleaned}"
    while "//" in cleaned:
        cleaned = cleaned.replace("//", "/")
    if len(cleaned) > 1 and cleaned.endswith("/"):
        cleaned = cleaned.rstrip("/")
    if cleaned.startswith("/_power_mock") or cleaned == "/_ui":
        raise ValueError("المسارات التي تبدأ بـ /_power_mock أو /_ui محجوزة لإدارة النظام.")
    return cleaned


class MockRouteBase(BaseModel):
    """Shared fields for creating and storing mock routes."""

    method: HttpMethod = Field(default="GET", description="HTTP method")
    path: str = Field(..., description="Route path, e.g. /api/users/{id}")
    status_code: int = Field(default=200, ge=100, le=599, description="HTTP status code")
    delay_ms: int = Field(default=0, ge=0, le=60000, description="Response delay in milliseconds")
    headers: dict[str, str] = Field(default_factory=dict, description="Optional custom response headers")
    body: Any = Field(default_factory=dict, description="JSON response body")
    enabled: bool = Field(default=True, description="Whether this mock route is active")
    description: str = Field(default="", max_length=250, description="Optional route description")

    @field_validator("method", mode="before")
    @classmethod
    def validate_method(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("طريقة HTTP غير صالحة.")
        upper = value.strip().upper()
        if upper not in SUPPORTED_METHODS:
            raise ValueError(f"طريقة HTTP غير مدعومة: {upper}. الطرق المدعومة: {', '.join(SUPPORTED_METHODS)}")
        return upper

    @field_validator("path", mode="before")
    @classmethod
    def validate_path(cls, value: Any) -> str:
        return normalize_route_path(value)

    @field_validator("headers", mode="before")
    @classmethod
    def validate_headers(cls, value: Any) -> dict[str, str]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("يجب أن تكون الترويسات (Headers) كائن JSON من أزواج نصية.")
        return {str(k): str(v) for k, v in value.items()}


class MockRouteCreate(MockRouteBase):
    """Schema for creating a new mock route."""


class MockRouteUpdate(MockRouteBase):
    """Schema for updating an existing mock route."""


class MockRoute(MockRouteBase):
    """Persisted mock route with a unique identifier."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])


class RequestLogEntry(BaseModel):
    """Represents a single captured HTTP request handled by the mock engine."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    method: str
    path: str
    status_code: int
    response_time_ms: float
    matched_route_id: Optional[str] = None
    path_params: dict[str, str] = Field(default_factory=dict)


class PublicApiInspectRequest(BaseModel):
    """Schema for inspecting an external/public HTTP API endpoint."""

    method: HttpMethod = Field(default="GET", description="HTTP method")
    url: str = Field(..., description="Full external HTTP/HTTPS URL")
    headers: dict[str, str] = Field(default_factory=dict, description="Optional request headers")
    body: Any = Field(default=None, description="Optional JSON or text request body")
    timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0, description="Request timeout in seconds")

    @field_validator("method", mode="before")
    @classmethod
    def validate_inspect_method(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("طريقة HTTP غير صالحة.")
        upper = value.strip().upper()
        if upper not in SUPPORTED_METHODS:
            raise ValueError(f"طريقة HTTP غير مدعومة: {upper}")
        return upper

    @field_validator("url", mode="before")
    @classmethod
    def validate_url(cls, value: Any) -> str:
        if not isinstance(value, str):
            raise ValueError("يجب أن يكون الرابط نصاً صالحاً.")
        cleaned = value.strip()
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("يجب أن يبدأ الرابط بـ http:// أو https://")
        return cleaned

    @field_validator("headers", mode="before")
    @classmethod
    def validate_inspect_headers(cls, value: Any) -> dict[str, str]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("يجب أن تكون الترويسات (Headers) كائن JSON.")
        return {str(k): str(v) for k, v in value.items()}
