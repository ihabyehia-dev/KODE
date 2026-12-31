
"""Regression tests for KODE Model Hub hardware recommendations."""

from __future__ import annotations

from catch.intelligence.hardware import GPUInfo, HardwareInfo
from catch.intelligence.recommendations import recommend_models


def hardware(
    ram_gb: float | None,
    gpu_memory_gb: float | None,
) -> HardwareInfo:
    gpus = (
        (GPUInfo(name="Test GPU", memory_gb=gpu_memory_gb),)
        if gpu_memory_gb is not None
        else ()
    )
    return HardwareInfo(
        operating_system="TestOS",
        cpu_threads=8,
        ram_gb=ram_gb,
        gpus=gpus,
    )


def test_recommendations_have_three_distinct_tiers():
    result = recommend_models(hardware(32, 10))

    assert [item.tier for item in result] == [
        "Fast",
        "Balanced",
        "Powerful",
    ]
    assert len({item.model for item in result}) == 3


def test_ten_gb_gpu_gets_practical_balanced_model():
    result = recommend_models(hardware(32, 10))

    assert result[0].model == "qwen2.5-coder:3b"
    assert result[1].model == "qwen2.5-coder:7b"
    assert result[1].fits_gpu is True
    assert result[1].warning is None


def test_powerful_model_warns_about_offloading():
    result = recommend_models(hardware(32, 10))

    assert result[2].fits_gpu is False
    assert "CPU offloading" in (result[2].warning or "")


def test_low_system_memory_warning():
    result = recommend_models(hardware(4, 10))

    assert any(
        "system memory" in (item.warning or "")
        for item in result
    )


def test_unknown_gpu_memory_is_not_assumed_to_fit():
    result = recommend_models(hardware(32, None))

    assert all(item.fits_gpu is None for item in result)


def test_recommendations_are_serializable():
    result = recommend_models(hardware(32, 10))

    serialized = [item.to_dict() for item in result]

    assert serialized[0]["model"] == "qwen2.5-coder:3b"
    assert serialized[0]["fits_gpu"] is True
    assert isinstance(serialized[0]["estimated_memory_gb"], float)


def test_recommendations_do_not_modify_hardware():
    device = hardware(32, 10)

    recommend_models(device)

    assert device.ram_gb == 32
    assert device.gpus[0].memory_gb == 10


def test_installed_powerful_model_is_preferred():
    result = recommend_models(hardware(32, 10), ['gpt-oss:20b'])
    assert result[0].model == 'qwen2.5-coder:3b'
    assert result[1].model == 'qwen2.5-coder:7b'
    assert result[2].model == 'gpt-oss:20b'
    assert result[2].fits_gpu is False
    assert 'CPU offloading' in (result[2].warning or '')
