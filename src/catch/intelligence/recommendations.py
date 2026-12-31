
"""Hardware-aware ranked local coding model recommendations for KODE."""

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
    rank: int
    installed: bool
    fits_ram: bool | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class _Model:
    name: str
    estimated_memory_gb: float
    coding_score: int
    description: str


# Approximate memory estimates for planning, not measured runtime usage.
# Coding scores are heuristic priorities, not benchmark results.
_MODELS = (
    _Model("qwen2.5-coder:1.5b", 2.5, 40, "Lightweight coding assistance"),
    _Model("qwen2.5-coder:3b", 4.0, 55, "Fast coding assistance"),
    _Model("qwen2.5-coder:7b", 6.0, 80, "Strong everyday coding assistance"),
    _Model("qwen2.5-coder:14b", 11.0, 87, "Larger coding-focused model"),
    _Model("gpt-oss:20b", 16.0, 90, "Advanced reasoning and coding assistance"),
    _Model("qwen3-coder:30b", 22.0, 94, "Advanced coding and agentic tasks"),
)


def _score(
    model: _Model,
    gpu_memory: float | None,
    ram_memory: float | None,
    installed: bool,
) -> float:
    """Estimate practical suitability, not benchmark performance."""
    score = float(model.coding_score)

    if gpu_memory is not None:
        if model.estimated_memory_gb <= max(0.0, gpu_memory - 1.0):
            score += 25
        else:
            score -= 18

    if ram_memory is not None:
        if model.estimated_memory_gb <= max(0.0, ram_memory - 2.0):
            score += 8
        else:
            score -= 100

    if installed:
        score += 12

    return score


def recommend_models(
    hardware: HardwareInfo,
    installed_models: list[str] | None = None,
) -> list[ModelRecommendation]:
    """Rank supported coding models without downloading or running them."""
    gpu_memory = max(
        (gpu.memory_gb for gpu in hardware.gpus if gpu.memory_gb is not None),
        default=None,
    )
    ram_memory = hardware.ram_gb
    installed = set(installed_models or [])

    ranked = sorted(
        _MODELS,
        key=lambda model: (
            -_score(
                model,
                gpu_memory,
                ram_memory,
                model.name in installed,
            ),
            model.name,
        ),
    )

    recommendations: list[ModelRecommendation] = []

    for rank, model in enumerate(ranked, start=1):
        fits_gpu = (
            model.estimated_memory_gb <= max(0.0, gpu_memory - 1.0)
            if gpu_memory is not None
            else None
        )
        fits_ram = (
            model.estimated_memory_gb <= max(0.0, ram_memory - 2.0)
            if ram_memory is not None
            else None
        )

        if fits_ram is False:
            warning = (
                "Estimated memory requirement exceeds the system RAM budget. "
                "This model may not run reliably."
            )
            reason = "System RAM may be insufficient"
        elif fits_gpu is False:
            warning = (
                "System RAM may be sufficient, but this model may require "
                "CPU offloading because it exceeds available GPU memory."
            )
            reason = "Compatible with system RAM; partial GPU offloading likely"
        elif fits_gpu is True:
            warning = None
            reason = "Estimated to fit GPU memory for better acceleration"
        else:
            warning = None
            reason = "GPU memory unknown; performance cannot be estimated"

        if model.name in installed:
            reason = f"Already installed. {reason}"

        if model.estimated_memory_gb <= 4:
            tier = "Fast"
        elif model.estimated_memory_gb <= 11:
            tier = "Balanced"
        else:
            tier = "Powerful"

        recommendations.append(
            ModelRecommendation(
                tier=tier,
                model=model.name,
                description=model.description,
                estimated_memory_gb=model.estimated_memory_gb,
                fits_gpu=fits_gpu,
                warning=warning,
                rank=rank,
                installed=model.name in installed,
                fits_ram=fits_ram,
                reason=reason,
            )
        )

    return recommendations
