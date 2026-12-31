
"""Hardware-aware local coding model recommendations for KODE."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from catch.intelligence.hardware import HardwareInfo


@dataclass(frozen=True)
class ModelRecommendation:
    tier: str
    model: str
    description: str
    estimated_memory_gb: float
    fits_gpu: bool | None
    warning: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class _Model:
    name: str
    estimated_memory_gb: float


# Approximate planning estimates, not measured runtime VRAM.
_FAST = (
    _Model("qwen2.5-coder:1.5b", 2.5),
    _Model("qwen2.5-coder:3b", 4.0),
)

_BALANCED = (
    _Model("qwen2.5-coder:7b", 6.0),
    _Model("qwen2.5-coder:14b", 11.0),
)

_POWERFUL = (
    _Model("qwen2.5-coder:14b", 11.0),
    _Model("gpt-oss:20b", 16.0),
    _Model("qwen3-coder:30b", 22.0),
)


def _select(
    candidates: tuple[_Model, ...],
    gpu_memory: float | None,
    system_memory: float | None,
) -> _Model:
    if gpu_memory is not None:
        gpu_budget = max(0.0, gpu_memory - 1.0)
        fitting = [
            model
            for model in candidates
            if model.estimated_memory_gb <= gpu_budget
        ]
        if fitting:
            return fitting[-1]

    if system_memory is not None:
        ram_budget = max(0.0, system_memory - 2.0)
        fitting = [
            model
            for model in candidates
            if model.estimated_memory_gb <= ram_budget
        ]
        if fitting:
            return fitting[-1]

    return candidates[0]


def recommend_models(
    hardware: HardwareInfo,
    installed_models: list[str] | None = None,
) -> list[ModelRecommendation]:
    """Recommend hardware-aware tiers without downloading models."""
    gpu_memory = max(
        (gpu.memory_gb for gpu in hardware.gpus if gpu.memory_gb is not None),
        default=None,
    )
    installed = set(installed_models or [])

    tiers = (
        ("Fast", _FAST, "Responsive lightweight coding assistance"),
        ("Balanced", _BALANCED, "Everyday coding with practical performance"),
        ("Powerful", _POWERFUL, "Advanced coding and demanding tasks"),
    )

    recommendations: list[ModelRecommendation] = []

    for tier, candidates, description in tiers:
        model = _select(candidates, gpu_memory, hardware.ram_gb)

        if tier == "Powerful" and "gpt-oss:20b" in installed:
            installed_candidate = next(
                (item for item in candidates if item.name == "gpt-oss:20b"),
                None,
            )
            if (
                installed_candidate is not None
                and (
                    hardware.ram_gb is None
                    or hardware.ram_gb >= installed_candidate.estimated_memory_gb + 2.0
                )
            ):
                model = installed_candidate

        fits_gpu = (
            model.estimated_memory_gb <= gpu_memory - 1.0
            if gpu_memory is not None
            else None
        )

        warning = None

        if (
            hardware.ram_gb is not None
            and model.estimated_memory_gb > hardware.ram_gb - 2.0
        ):
            warning = (
                "Estimated memory requirements may exceed available system "
                "memory. This model is not recommended for this device."
            )
        elif fits_gpu is False:
            warning = (
                "This model may require CPU offloading, reducing performance."
            )

        recommendations.append(
            ModelRecommendation(
                tier=tier,
                model=model.name,
                description=description,
                estimated_memory_gb=model.estimated_memory_gb,
                fits_gpu=fits_gpu,
                warning=warning,
            )
        )

    return recommendations
