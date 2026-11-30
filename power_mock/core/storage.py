"""
Atomic JSON route storage for power-mock.
Developed by Power Development.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Optional

from pydantic import ValidationError

from power_mock.core.models import MockRoute, MockRouteCreate, MockRouteUpdate


class RouteStorageError(Exception):
    """Raised when reading, validating, or persisting routes fails."""


def build_default_routes() -> list[MockRoute]:
    """Return practical default mock routes created on first run."""
    return [
        MockRoute(
            id="health-check",
            method="GET",
            path="/api/health",
            status_code=200,
            delay_ms=0,
            headers={"X-Powered-By": "Power Development"},
            body={
                "status": "ok",
                "service": "power-mock",
                "developer": "Power Development",
            },
            enabled=True,
            description="فحص صحة الخادم الافتراضي",
        ),
        MockRoute(
            id="list-users",
            method="GET",
            path="/api/users",
            status_code=200,
            delay_ms=50,
            headers={},
            body={
                "users": [
                    {"id": 1, "name": "طوكيو", "role": "admin"},
                    {"id": 2, "name": "حسين عبدالله", "role": "developer"},
                ],
                "total": 2,
            },
            enabled=True,
            description="قائمة المستخدمين التجريبية",
        ),
        MockRoute(
            id="get-user-by-id",
            method="GET",
            path="/api/users/{id}",
            status_code=200,
            delay_ms=0,
            headers={},
            body={
                "id": "{{id}}",
                "name": "مستخدم تجريبي",
                "active": True,
            },
            enabled=True,
            description="جلب مستخدم عبر المعرف الديناميكي",
        ),
        MockRoute(
            id="create-user",
            method="POST",
            path="/api/users",
            status_code=201,
            delay_ms=100,
            headers={},
            body={
                "message": "تم إنشاء المستخدم بنجاح",
                "created": True,
            },
            enabled=True,
            description="محاكاة إنشاء مستخدم جديد",
        ),
    ]


class RouteStorage:
    """Thread-safe, atomic JSON file storage for mock routes."""

    def __init__(self, file_path: str | Path) -> None:
        self.file_path = Path(file_path).resolve()
        self._lock = threading.RLock()
        self._routes: list[MockRoute] = []
        self._load_or_initialize()

    def _load_or_initialize(self) -> None:
        """Load routes from disk or create defaults if file does not exist."""
        with self._lock:
            if not self.file_path.exists():
                default_routes = build_default_routes()
                self._write_atomic(default_routes)
                self._routes = default_routes
                return

            if self.file_path.is_dir():
                raise RouteStorageError(
                    f"المسار المحدد لملف المسارات هو مجلد وليس ملفاً: {self.file_path}"
                )

            try:
                raw_text = self.file_path.read_text(encoding="utf-8")
            except OSError as exc:
                raise RouteStorageError(
                    f"تعذر قراءة ملف المسارات '{self.file_path}': {exc}"
                ) from exc

            if not raw_text.strip():
                raise RouteStorageError(
                    f"ملف المسارات '{self.file_path}' فارغ ولا يحتوي على مصفوفة JSON صالحة."
                )

            try:
                parsed = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                raise RouteStorageError(
                    f"ملف المسارات '{self.file_path}' تالف (JSON غير صالح عند السطر {exc.lineno}، العمود {exc.colno})."
                ) from exc

            if not isinstance(parsed, list):
                raise RouteStorageError(
                    f"يجب أن يحتوي ملف المسارات '{self.file_path}' على مصفوفة JSON من المسارات."
                )

            loaded_routes: list[MockRoute] = []
            seen_ids: set[str] = set()
            for index, item in enumerate(parsed):
                try:
                    route = MockRoute.model_validate(item)
                except ValidationError as exc:
                    raise RouteStorageError(
                        f"خطأ في بنية المسار رقم {index + 1} داخل '{self.file_path}': {exc}"
                    ) from exc
                if route.id in seen_ids:
                    raise RouteStorageError(
                        f"معرّف المسار '{route.id}' مكرر داخل '{self.file_path}'."
                    )
                seen_ids.add(route.id)
                loaded_routes.append(route)

            self._routes = loaded_routes

    def _write_atomic(self, routes: list[MockRoute]) -> None:
        """Validate JSON serialization and atomically replace the target file."""
        payload = [route.model_dump(mode="json") for route in routes]
        try:
            serialized = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
            json.loads(serialized)
        except (TypeError, ValueError) as exc:
            raise RouteStorageError(f"فشل التحقق من صحة بيانات JSON قبل الحفظ: {exc}") from exc

        parent_dir = self.file_path.parent
        parent_dir.mkdir(parents=True, exist_ok=True)

        tmp_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(parent_dir),
                prefix=f".{self.file_path.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(serialized)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())

            os.replace(str(tmp_path), str(self.file_path))
        except OSError as exc:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise RouteStorageError(
                f"تعذر حفظ ملف المسارات بشكل آمن إلى '{self.file_path}': {exc}"
            ) from exc

    def list_routes(self) -> list[MockRoute]:
        """Return a copy of all stored routes."""
        with self._lock:
            return [route.model_copy(deep=True) for route in self._routes]

    def get_route(self, route_id: str) -> Optional[MockRoute]:
        """Find a single route by ID."""
        with self._lock:
            for route in self._routes:
                if route.id == route_id:
                    return route.model_copy(deep=True)
            return None

    def create_route(self, data: MockRouteCreate) -> MockRoute:
        """Create a new route and persist atomically."""
        with self._lock:
            new_route = MockRoute(**data.model_dump())
            updated = [*self._routes, new_route]
            self._write_atomic(updated)
            self._routes = updated
            return new_route.model_copy(deep=True)

    def update_route(self, route_id: str, data: MockRouteUpdate) -> Optional[MockRoute]:
        """Update an existing route by ID and persist atomically."""
        with self._lock:
            updated_list: list[MockRoute] = []
            updated_route: Optional[MockRoute] = None
            for route in self._routes:
                if route.id == route_id:
                    updated_route = MockRoute(id=route.id, **data.model_dump())
                    updated_list.append(updated_route)
                else:
                    updated_list.append(route)
            if updated_route is None:
                return None
            self._write_atomic(updated_list)
            self._routes = updated_list
            return updated_route.model_copy(deep=True)

    def delete_route(self, route_id: str) -> bool:
        """Delete a route by ID and persist atomically."""
        with self._lock:
            updated_list = [route for route in self._routes if route.id != route_id]
            if len(updated_list) == len(self._routes):
                return False
            self._write_atomic(updated_list)
            self._routes = updated_list
            return True

    def toggle_route(self, route_id: str) -> Optional[MockRoute]:
        """Toggle the enabled flag of a route and persist atomically."""
        with self._lock:
            updated_list: list[MockRoute] = []
            toggled_route: Optional[MockRoute] = None
            for route in self._routes:
                if route.id == route_id:
                    toggled_route = route.model_copy(update={"enabled": not route.enabled})
                    updated_list.append(toggled_route)
                else:
                    updated_list.append(route)
            if toggled_route is None:
                return None
            self._write_atomic(updated_list)
            self._routes = updated_list
            return toggled_route.model_copy(deep=True)
