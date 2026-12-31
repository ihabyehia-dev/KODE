"""Verify a built distribution in a fresh, isolated environment."""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
import venv
from pathlib import Path


def verify(wheel: Path) -> None:
    wheel = wheel.resolve(strict=True)

    with tempfile.TemporaryDirectory(prefix="kode-wheel-") as directory:
        root = Path(directory)
        environment = root / "venv"

        venv.EnvBuilder(with_pip=True).create(environment)

        interpreter = environment / (
            "Scripts/python.exe" if os.name == "nt" else "bin/python"
        )

        subprocess.run(
            [
                str(interpreter),
                "-m",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                str(wheel),
            ],
            cwd=root,
            check=True,
            timeout=60,
        )

        subprocess.run(
            [
                str(interpreter),
                "-I",
                "-c",
                "from catch.lens import SCHEMA_VERSION; "
                "from catch import __version__; "
                "from importlib.metadata import version; "
                "assert version('kode-testing') == __version__; "
                "assert SCHEMA_VERSION == 1",
            ],
            cwd=root,
            check=True,
            timeout=30,
        )

        scripts = subprocess.check_output(
            [
                str(interpreter),
                "-I",
                "-c",
                "import sysconfig; print(sysconfig.get_path('scripts'))",
            ],
            cwd=root,
            text=True,
            timeout=30,
        ).strip()

        suffix = ".exe" if os.name == "nt" else ""

        kode_command = Path(scripts) / f"kode{suffix}"
        catch_command = Path(scripts) / f"catch{suffix}"

        expected_version = subprocess.check_output(
            [
                str(interpreter),
                "-I",
                "-c",
                "from importlib.metadata import version; "
                "print(version('kode-testing'))",
            ],
            cwd=root,
            text=True,
            timeout=30,
        ).strip()

        commands = [
            ("kode", [str(kode_command), "--version"]),
            ("catch", [str(catch_command), "--version"]),
            ("catch", [str(interpreter), "-I", "-m", "catch", "--version"]),
        ]

        for name, command in commands:
            output = subprocess.check_output(
                command,
                cwd=root,
                text=True,
                timeout=30,
            ).strip()

            expected = f"{name} {expected_version}"

            if output != expected:
                raise AssertionError(
                    f"CLI version mismatch: expected {expected!r}, got {output!r}"
                )

        print(
            "Installed wheel and CLI verified:",
            f"kode {expected_version}",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path)
    args = parser.parse_args()

    wheels = sorted(args.dist.glob("kode_testing-*.whl"))

    if len(wheels) != 1:
        parser.error("expected exactly one KODE wheel")

    verify(wheels[0])


if __name__ == "__main__":
    main()
