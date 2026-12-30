# SPDX-License-Identifier: MIT
"""Type checkers: ``name: str = StringValidator()`` is the store type."""

from pathlib import Path
import os
import subprocess
import sys

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_STR = Path(__file__).resolve().parent / "typing" / "field_str.py"
_DESC = Path(__file__).resolve().parent / "typing" / "field_user.py"
_CUSTOM = Path(__file__).resolve().parent / "typing" / "field_custom.py"
_FORM = Path(__file__).resolve().parent / "typing" / "form_fill.py"


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_ROOT)
    return env


def _mypy(sample: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            str(sample),
            "--python-version",
            "3.14",
            "--show-error-codes",
            "--config-file",
            str(_ROOT / "pyproject.toml"),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=_env(),
        cwd=_ROOT,
    )


def _pyright(sample: Path) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["pyright", str(sample)],
            check=False,
            capture_output=True,
            text=True,
            env=_env(),
            cwd=_ROOT,
        )
    except FileNotFoundError:
        return None


def test_mypy_accepts_str_field_annotation():
    proc = _mypy(_STR)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_mypy_accepts_descriptor_field_annotation():
    proc = _mypy(_DESC)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_pyright_accepts_str_field_annotation():
    pyright = _pyright(_STR)
    if pyright is None or pyright.returncode == 127:
        pytest.skip("pyright not installed")
    assert pyright.returncode == 0, pyright.stdout + pyright.stderr


def test_pyright_accepts_descriptor_field_annotation():
    pyright = _pyright(_DESC)
    if pyright is None or pyright.returncode == 127:
        pytest.skip("pyright not installed")
    assert pyright.returncode == 0, pyright.stdout + pyright.stderr


def test_mypy_accepts_custom_store_type():
    proc = _mypy(_CUSTOM)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_mypy_knows_a_filled_form():
    proc = _mypy(_FORM)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_pyright_knows_a_filled_form():
    pyright = _pyright(_FORM)
    if pyright is None or pyright.returncode == 127:
        pytest.skip("pyright not installed")
    assert pyright.returncode == 0, pyright.stdout + pyright.stderr


def test_pyright_accepts_custom_store_type():
    pyright = _pyright(_CUSTOM)
    if pyright is None or pyright.returncode == 127:
        pytest.skip("pyright not installed")
    assert pyright.returncode == 0, pyright.stdout + pyright.stderr
