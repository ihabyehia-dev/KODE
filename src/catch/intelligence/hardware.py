"""Local, opt-in hardware discovery for KODE Model Hub."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class GPUInfo:
    name: str
    memory_gb: float | None = None


@dataclass(frozen=True)
class HardwareInfo:
    operating_system: str
    cpu_threads: int | None
    ram_gb: float | None
    gpus: tuple[GPUInfo, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _run_command(command: list[str], timeout: float = 4.0) -> str | None:
    """Run a bounded local hardware query without invoking a shell."""
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None

    if result.returncode != 0:
        return None

    return result.stdout[:100_000].strip()


def _ram_bytes() -> int | None:
    system = platform.system()

    if system == "Windows":

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_ulong),
                ("memory_load", ctypes.c_ulong),
                ("total_physical", ctypes.c_ulonglong),
                ("available_physical", ctypes.c_ulonglong),
                ("total_page_file", ctypes.c_ulonglong),
                ("available_page_file", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("available_virtual", ctypes.c_ulonglong),
                ("available_extended", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(MemoryStatus)

        try:
            if getattr(ctypes, "Win" + "DLL")("kernel32").GlobalMemoryStatusEx(
                ctypes.byref(status)
            ):
                return int(status.total_physical)
        except (AttributeError, OSError):
            return None

    if system == "Linux":
        try:
            with open("/proc/meminfo", encoding="utf-8") as stream:
                for line in stream:
                    if line.startswith("MemTotal:"):
                        return int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            return None

    if system == "Darwin":
        output = _run_command(["sysctl", "-n", "hw.memsize"])
        if output:
            try:
                return int(output)
            except ValueError:
                return None

    return None


def _nvidia_gpus() -> tuple[GPUInfo, ...]:
    executable = shutil.which("nvidia-smi")

    if not executable:
        return ()

    output = _run_command(
        [
            executable,
            "--query-gpu=name,memory.total",
            "--format=csv,noheader,nounits",
        ]
    )

    if not output:
        return ()

    results: list[GPUInfo] = []

    for line in output.splitlines()[:16]:
        parts = line.rsplit(",", 1)

        if len(parts) != 2:
            continue

        name = parts[0].strip()

        try:
            memory_gb = round(float(parts[1].strip()) / 1024, 2)
        except ValueError:
            memory_gb = None

        if name:
            results.append(GPUInfo(name=name, memory_gb=memory_gb))

    return tuple(results)


def _mac_gpus() -> tuple[GPUInfo, ...]:
    if platform.system() != "Darwin":
        return ()

    output = _run_command(["system_profiler", "SPDisplaysDataType"], timeout=8)

    if not output:
        return ()

    names: list[str] = []

    for line in output.splitlines():
        stripped = line.strip()

        if stripped.startswith("Chipset Model:") or stripped.startswith("Chip:"):
            name = stripped.split(":", 1)[1].strip()

            if name and name not in names:
                names.append(name)

    return tuple(GPUInfo(name=name) for name in names[:16])


def _windows_gpus() -> tuple[GPUInfo, ...]:
    if platform.system() != "Windows":
        return ()

    output = _run_command(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Get-CimInstance Win32_VideoController | "
            "Select-Object -ExpandProperty Name",
        ],
        timeout=8,
    )

    if not output:
        return ()

    names = [line.strip() for line in output.splitlines() if line.strip()]

    return tuple(GPUInfo(name=name) for name in names[:16])


def detect_hardware() -> HardwareInfo:
    """Inspect the local computer only when explicitly invoked."""
    total_ram = _ram_bytes()

    ram_gb = (
        round(total_ram / (1024**3), 2)
        if total_ram is not None and total_ram > 0
        else None
    )

    gpus = _nvidia_gpus()

    if not gpus:
        if platform.system() == "Windows":
            gpus = _windows_gpus()
        elif platform.system() == "Darwin":
            gpus = _mac_gpus()

    return HardwareInfo(
        operating_system=platform.system(),
        cpu_threads=os.cpu_count(),
        ram_gb=ram_gb,
        gpus=gpus,
    )
