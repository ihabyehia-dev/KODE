
"""API regression tests for KODE's opt-in ranked Model Hub."""

from __future__ import annotations

from fastapi.testclient import TestClient

from catch.intelligence.hardware import GPUInfo, HardwareInfo
from catch.web import app as server


def test_hardware_detection_is_not_automatic(monkeypatch):
    def forbidden_detection():
        raise AssertionError("Hardware detection ran without user action")

    monkeypatch.setattr(
        "catch.intelligence.hardware.detect_hardware",
        forbidden_detection,
    )

    with TestClient(server.app) as client:
        response = client.get("/api/ai/status")

    assert response.status_code == 200


def test_hardware_recommendations_endpoint(monkeypatch):
    expected = HardwareInfo(
        operating_system="TestOS",
        cpu_threads=16,
        ram_gb=32.0,
        gpus=(GPUInfo(name="Test GPU", memory_gb=10.0),),
    )

    calls = []

    def fake_detection():
        calls.append(True)
        return expected

    monkeypatch.setattr(
        "catch.intelligence.hardware.detect_hardware",
        fake_detection,
    )

    with TestClient(server.app) as client:
        response = client.post("/api/ai/hardware/recommendations")

    assert response.status_code == 200
    assert len(calls) == 1

    data = response.json()

    assert data["hardware"]["cpu_threads"] == 16
    assert data["hardware"]["ram_gb"] == 32.0
    assert data["hardware"]["gpus"][0]["name"] == "Test GPU"

    recommendations = data["recommendations"]

    assert len(recommendations) == 6
    assert [item["rank"] for item in recommendations] == list(range(1, 7))
    assert len({item["model"] for item in recommendations}) == 6

    assert recommendations[0]["model"] == "qwen2.5-coder:7b"
    assert recommendations[0]["fits_gpu"] is True
    assert recommendations[0]["fits_ram"] is True

    gpt_oss = next(
        item for item in recommendations
        if item["model"] == "gpt-oss:20b"
    )

    assert gpt_oss["fits_ram"] is True
    assert gpt_oss["fits_gpu"] is False
    assert "CPU offloading" in gpt_oss["warning"]


def test_hardware_endpoint_reports_installed_models(monkeypatch):
    expected = HardwareInfo(
        operating_system="TestOS",
        cpu_threads=16,
        ram_gb=32.0,
        gpus=(GPUInfo(name="Test GPU", memory_gb=10.0),),
    )

    monkeypatch.setattr(
        "catch.intelligence.hardware.detect_hardware",
        lambda: expected,
    )

    async def fake_status():
        return {"available": True, "models": ["gpt-oss:20b"]}

    monkeypatch.setattr(server, "ai_chat_status", fake_status)

    with TestClient(server.app) as client:
        response = client.post("/api/ai/hardware/recommendations")

    assert response.status_code == 200

    data = response.json()

    assert data["installed_models"] == ["gpt-oss:20b"]

    installed = [
        item for item in data["recommendations"]
        if item["installed"]
    ]

    assert len(installed) == 1
    assert installed[0]["model"] == "gpt-oss:20b"
    assert installed[0]["fits_ram"] is True
    assert installed[0]["fits_gpu"] is False


def test_hardware_endpoint_is_post_only():
    with TestClient(server.app) as client:
        response = client.get("/api/ai/hardware/recommendations")

    assert response.status_code == 405
