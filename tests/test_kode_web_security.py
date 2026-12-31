"""Browser-origin and DNS-rebinding regressions for the local KODE API."""

from __future__ import annotations

from fastapi.testclient import TestClient
from starlette.routing import Mount

from catch.web.app import app


def test_default_testclient_remains_usable() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        response = client.get(
            "/api/health",
            headers={"Host": "localhost:8000"},
        )
        assert response.status_code == 200


def test_untrusted_hosts_are_blocked() -> None:
    with TestClient(app) as client:
        for host in (
            "malicious.example",
            "127.0.0.1.evil.example",
            "user@127.0.0.1",
        ):
            response = client.get(
                "/api/health",
                headers={"Host": host},
            )
            assert response.status_code == 403


def test_cross_origin_mutation_is_blocked_before_validation() -> None:
    with TestClient(app) as client:
        url = "/api/ai/queue/tasks"

        for origin in (
            "https://evil.example",
            "null",
            "http://localhost:9999",
        ):
            response = client.post(
                url,
                json={"message": "Hello"},
                headers={"Origin": origin},
            )
            assert response.status_code == 403

        response = client.post(
            url,
            json={"message": "Hello"},
            headers={"Sec-Fetch-Site": "cross-site"},
        )
        assert response.status_code == 403


def test_trusted_frontend_origin_reaches_normal_validation() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/ai/queue/tasks",
            json={"message": ""},
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Sec-Fetch-Site": "same-site",
            },
        )
        assert response.status_code == 422


def test_same_origin_requests_support_custom_local_ports() -> None:
    with TestClient(app) as client:
        for port in (8000, 8001, 8765):
            host = f"127.0.0.1:{port}"
            response = client.get(
                "/api/health",
                headers={
                    "Host": host,
                    "Origin": f"http://{host}",
                    "Sec-Fetch-Site": "same-origin",
                },
            )
            assert response.status_code == 200


def test_different_local_port_is_not_same_origin() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/ai/queue/tasks",
            json={"message": "Hello"},
            headers={
                "Host": "127.0.0.1:8001",
                "Origin": "http://127.0.0.1:8002",
                "Sec-Fetch-Site": "same-site",
            },
        )
        assert response.status_code == 403


def test_cross_site_document_navigation_is_allowed() -> None:
    with TestClient(app) as client:
        response = client.get(
            "/",
            headers={
                "Host": "127.0.0.1:8001",
                "Sec-Fetch-Site": "cross-site",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
            },
        )
        assert response.status_code != 403


def test_cross_site_api_access_remains_blocked() -> None:
    with TestClient(app) as client:
        response = client.get(
            "/api/health",
            headers={
                "Host": "127.0.0.1:8001",
                "Sec-Fetch-Site": "cross-site",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
            },
        )
        assert response.status_code == 403


def test_cross_site_asset_request_is_blocked() -> None:
    with TestClient(app) as client:
        response = client.get(
            "/assets/example.js",
            headers={
                "Host": "127.0.0.1:8001",
                "Sec-Fetch-Site": "cross-site",
                "Sec-Fetch-Mode": "no-cors",
                "Sec-Fetch-Dest": "script",
            },
        )
        assert response.status_code == 403


def test_untrusted_origin_still_blocked_during_navigation() -> None:
    with TestClient(app) as client:
        response = client.get(
            "/",
            headers={
                "Host": "127.0.0.1:8001",
                "Origin": "https://evil.example",
                "Sec-Fetch-Site": "cross-site",
                "Sec-Fetch-Mode": "navigate",
                "Sec-Fetch-Dest": "document",
            },
        )
        assert response.status_code == 403


def test_static_ui_does_not_capture_unknown_api_routes() -> None:
    assert not any(
        isinstance(route, Mount) and route.path == "/" for route in app.router.routes
    )

    with TestClient(app) as client:
        response = client.delete(
            "/api/projects/" + "a" * 32 + "/files/../project.json",
            follow_redirects=False,
        )
        assert response.status_code == 404
        assert client.post("/api/this-route-does-not-exist").status_code == 404
