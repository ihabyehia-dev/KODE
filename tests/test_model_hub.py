
"""Regression tests for KODE's ranked hardware-aware model recommendations."""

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


def test_all_supported_models_are_ranked_once():
    result = recommend_models(hardware(32, 10))

    assert len(result) == 6
    assert len({item.model for item in result}) == 6
    assert [item.rank for item in result] == list(range(1, 7))
    assert {item.tier for item in result} == {
        "Fast",
        "Balanced",
        "Powerful",
    }


def test_ten_gb_gpu_prefers_practical_coding_model():
    result = recommend_models(hardware(32, 10))

    assert result[0].model == "qwen2.5-coder:7b"
    assert result[0].fits_gpu is True
    assert result[0].fits_ram is True
    assert result[0].warning is None


def test_larger_models_remain_visible():
    result = recommend_models(hardware(32, 10))
    models = {item.model for item in result}

    assert "qwen2.5-coder:14b" in models
    assert "gpt-oss:20b" in models
    assert "qwen3-coder:30b" in models


def test_gpu_offloading_is_not_insufficient_ram():
    result = recommend_models(hardware(32, 10))
    gpt_oss = next(
        item for item in result if item.model == "gpt-oss:20b"
    )

    assert gpt_oss.estimated_memory_gb == 16.0
    assert gpt_oss.fits_ram is True
    assert gpt_oss.fits_gpu is False
    assert "CPU offloading" in (gpt_oss.warning or "")
    assert "System RAM may be sufficient" in (gpt_oss.warning or "")


def test_low_ram_models_are_flagged():
    result = recommend_models(hardware(4, 10))

    assert any(item.fits_ram is False for item in result)
    assert any(
        "system ram" in (item.warning or "").lower()
        or "System RAM" in (item.warning or "")
        for item in result
        if item.fits_ram is False
    )


def test_unknown_gpu_memory_is_not_assumed_to_fit():
    result = recommend_models(hardware(32, None))

    assert all(item.fits_gpu is None for item in result)


def test_unknown_ram_memory_is_not_assumed_sufficient():
    result = recommend_models(hardware(None, 10))

    assert all(item.fits_ram is None for item in result)


def test_installed_model_is_identified_and_remains_ranked():
    result = recommend_models(hardware(32, 10), ["gpt-oss:20b"])
    installed = [item for item in result if item.installed]

    assert len(installed) == 1
    assert installed[0].model == "gpt-oss:20b"
    assert installed[0].fits_ram is True
    assert installed[0].fits_gpu is False
    assert "Already installed" in installed[0].reason
    assert result[0].model == "qwen2.5-coder:7b"


def test_installed_status_improves_ranking():
    without = recommend_models(hardware(32, 10))
    with_installed = recommend_models(
        hardware(32, 10),
        ["gpt-oss:20b"],
    )

    original_rank = next(
        item.rank for item in without if item.model == "gpt-oss:20b"
    )
    installed_rank = next(
        item.rank for item in with_installed
        if item.model == "gpt-oss:20b"
    )

    assert installed_rank <= original_rank


def test_recommendations_are_serializable():
    result = recommend_models(hardware(32, 10))
    serialized = [item.to_dict() for item in result]

    assert serialized[0]["rank"] == 1
    assert serialized[0]["model"] == "qwen2.5-coder:7b"
    assert serialized[0]["fits_gpu"] is True
    assert serialized[0]["fits_ram"] is True
    assert isinstance(serialized[0]["estimated_memory_gb"], float)
    assert isinstance(serialized[0]["reason"], str)


def test_recommendations_do_not_modify_hardware():
    device = hardware(32, 10)

    recommend_models(device, ["gpt-oss:20b"])

    assert device.ram_gb == 32
    assert device.gpus[0].memory_gb == 10


def test_ranking_is_deterministic():
    device = hardware(32, 10)

    first = recommend_models(device, ["gpt-oss:20b"])
    second = recommend_models(device, ["gpt-oss:20b"])

    assert first == second
