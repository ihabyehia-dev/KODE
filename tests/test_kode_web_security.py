"""Browser-origin and DNS-rebinding regressions for the local KODE API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from catch.web.app import app


def test_default_testclient_remains_usable() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        response = client.get("/api/health", headers={"Host": "localhost:8000"})
        assert response.status_code == 200


def test_untrusted_hosts_are_blocked() -> None:
    with TestClient(app) as client:
        for host in (
            "malicious.example",
            "127.0.0.1.evil.example",
            "user@127.0.0.1",
        ):
            response = client.get("/api/health", headers={"Host": host})
            assert response.status_code == 403


def test_cross_origin_mutation_is_blocked_before_validation() -> None:
    with TestClient(app) as client:
        url = "/api/ai/queue/tasks"
        for origin in ("https://evil.example", "null", "http://localhost:9999"):
            response = client.post(
                url, json={"message": "Hello"}, headers={"Origin": origin}
            )
            assert response.status_code == 403
        response = client.post(
            url, json={"message": "Hello"}, headers={"Sec-Fetch-Site": "cross-site"}
        )
        assert response.status_code == 403


def test_trusted_frontend_origin_reaches_normal_validation() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/api/ai/queue/tasks",
            json={"message": ""},
            headers={"Origin": "http://127.0.0.1:5173", "Sec-Fetch-Site": "same-site"},
        )
        assert response.status_code == 422
