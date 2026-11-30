"""
Automated test suite for power-mock.
Developed by Power Development.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from power_mock.cli import main as cli_main
from power_mock.cli import resolve_port
from power_mock.core.models import MockRouteCreate
from power_mock.core.storage import RouteStorage, RouteStorageError
from power_mock.web.app import create_app


def test_storage_creates_default_routes_when_missing(tmp_path: Path) -> None:
    routes_file = tmp_path / "routes.json"
    assert not routes_file.exists()

    storage = RouteStorage(routes_file)
    assert routes_file.exists()

    routes = storage.list_routes()
    assert len(routes) >= 3
    assert any(r.path == "/api/health" and r.method == "GET" for r in routes)


def test_storage_raises_on_corrupted_json(tmp_path: Path) -> None:
    routes_file = tmp_path / "bad_routes.json"
    routes_file.write_text("{not valid json", encoding="utf-8")

    with pytest.raises(RouteStorageError):
        RouteStorage(routes_file)


def test_path_normalization_without_leading_slash(tmp_path: Path) -> None:
    storage = RouteStorage(tmp_path / "routes.json")
    created = storage.create_route(
        MockRouteCreate(
            method="get",
            path="api/products/{pid}",
            status_code=200,
            body={"product_id": "{{pid}}"},
        )
    )
    assert created.method == "GET"
    assert created.path == "/api/products/{pid}"


def test_mock_engine_static_dynamic_delay_headers_and_logs(tmp_path: Path) -> None:
    storage = RouteStorage(tmp_path / "routes.json")
    app = create_app(storage, max_logs=100)
    client = TestClient(app)

    # 1. Default health route
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["developer"] == "Power Development"
    assert res.headers.get("X-Powered-By") == "Power Development"

    # 2. Dynamic route parameter extraction & substitution
    res_user = client.get("/api/users/42")
    assert res_user.status_code == 200
    assert res_user.json()["id"] == "42"

    # 3. Create a delayed route with custom headers via management API
    create_res = client.post(
        "/_power_mock/api/routes",
        json={
            "method": "POST",
            "path": "api/orders",
            "status_code": 201,
            "delay_ms": 20,
            "headers": {"X-Order-Mock": "yes"},
            "body": {"order_id": 999},
            "enabled": True,
        },
    )
    assert create_res.status_code == 201
    created_id = create_res.json()["route"]["id"]
    assert create_res.json()["route"]["path"] == "/api/orders"

    order_res = client.post("/api/orders", json={"item": "book"})
    assert order_res.status_code == 201
    assert order_res.headers.get("X-Order-Mock") == "yes"
    assert order_res.json() == {"order_id": 999}

    # 4. Toggle route to disabled -> should return 404
    toggle_res = client.patch(f"/_power_mock/api/routes/{created_id}/toggle")
    assert toggle_res.status_code == 200
    assert toggle_res.json()["route"]["enabled"] is False

    disabled_res = client.post("/api/orders")
    assert disabled_res.status_code == 404

    # 5. Update route
    update_res = client.put(
        f"/_power_mock/api/routes/{created_id}",
        json={
            "method": "POST",
            "path": "/api/orders",
            "status_code": 202,
            "delay_ms": 0,
            "headers": {},
            "body": {"accepted": True},
            "enabled": True,
        },
    )
    assert update_res.status_code == 200
    assert client.post("/api/orders").status_code == 202

    # 6. Delete route
    del_res = client.delete(f"/_power_mock/api/routes/{created_id}")
    assert del_res.status_code == 200

    # 7. Verify logs recorded mock traffic (not management endpoints)
    logs_res = client.get("/_power_mock/api/logs")
    assert logs_res.status_code == 200
    logs = logs_res.json()["logs"]
    assert len(logs) >= 4
    assert all(not entry["path"].startswith("/_power_mock") for entry in logs)

    # 8. Verify persistence in JSON file
    persisted = json.loads((tmp_path / "routes.json").read_text(encoding="utf-8"))
    assert isinstance(persisted, list)
    assert all(r["id"] != created_id for r in persisted)


def test_dashboard_ui_and_branding(tmp_path: Path) -> None:
    storage = RouteStorage(tmp_path / "routes.json")
    client = TestClient(create_app(storage))

    for ui_path in ("/_power_mock/ui", "/_ui"):
        res = client.get(ui_path)
        assert res.status_code == 200
        assert 'dir="rtl"' in res.text
        assert "Power Development" in res.text


def test_invalid_json_body_in_management_api(tmp_path: Path) -> None:
    storage = RouteStorage(tmp_path / "routes.json")
    client = TestClient(create_app(storage))

    res = client.post(
        "/_power_mock/api/routes",
        content="{invalid-json",
        headers={"Content-Type": "application/json"},
    )
    assert res.status_code == 422


def test_cli_port_resolution_and_error_handling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PORT", "9123")
    assert resolve_port(None) == 9123
    assert resolve_port(8080) == 8080

    monkeypatch.setenv("PORT", "invalid")
    with pytest.raises(ValueError):
        resolve_port(None)

    # Corrupted routes file should return exit code 1 cleanly
    bad_file = tmp_path / "corrupt.json"
    bad_file.write_text("not json", encoding="utf-8")
    exit_code = cli_main(["--routes", str(bad_file), "--no-browser"])
    assert exit_code == 1


def test_public_api_inspector_endpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.url == httpx.URL("https://discord.com/api/v10/gateway")
        assert request.headers.get("X-Test-Client") == "power-mock"
        return httpx.Response(
            status_code=200,
            json={"url": "wss://gateway.discord.gg"},
            headers={"content-type": "application/json", "x-discord-mock": "ok"},
        )

    transport = httpx.MockTransport(mock_handler)
    original_async_client = httpx.AsyncClient

    def patched_async_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_async_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched_async_client)

    storage = RouteStorage(tmp_path / "routes.json")
    client = TestClient(create_app(storage))

    res = client.post(
        "/_power_mock/api/inspect",
        json={
            "method": "GET",
            "url": "https://discord.com/api/v10/gateway",
            "headers": {"X-Test-Client": "power-mock"},
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status_code"] == 200
    assert data["is_json"] is True
    assert data["body"] == {"url": "wss://gateway.discord.gg"}
    assert data["headers"]["x-discord-mock"] == "ok"

    # Invalid URL should return 422
    bad_res = client.post(
        "/_power_mock/api/inspect",
        json={"method": "GET", "url": "not-a-valid-url"},
    )
    assert bad_res.status_code == 422

    # UI should include the Public API Inspector section and serve static assets
    ui_res = client.get("/_power_mock/ui")
    assert "Public API Inspector" in ui_res.text
    assert "/_power_mock/api" in ui_res.text
    assert client.get("/_power_mock/static/styles.css").status_code == 200
    assert client.get("/_power_mock/static/app.js").status_code == 200


def test_options_auto_reply_for_existing_route_path(tmp_path: Path) -> None:
    storage = RouteStorage(tmp_path / "routes.json")
    client = TestClient(create_app(storage))

    # /api/health exists as GET, so OPTIONS /api/health should auto-reply 200
    res = client.options("/api/health")
    assert res.status_code == 200
    assert "GET" in res.headers.get("allow", "")

    # Non-existent path still returns 404
    missing = client.options("/api/does-not-exist")
    assert missing.status_code == 404
