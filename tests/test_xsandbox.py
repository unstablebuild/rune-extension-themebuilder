"""Run the extension end-to-end against Rune's WIP xsandbox host."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_SPEC = _ROOT / "spec.star"


def _find_xsandbox() -> str | None:
    """Find xsandbox using an override, PATH, or common Rune checkouts."""
    override = os.environ.get("XSANDBOX")
    if override and Path(override).is_file():
        return override

    found = shutil.which("xsandbox")
    if found:
        return found

    candidates = (
        Path.home() / ".rune" / "bin" / "xsandbox",
        _ROOT.parent / "rune" / "bin" / "xsandbox",
        _ROOT.parent / "unstablebuild" / "rune" / "bin" / "xsandbox",
    )
    return next((str(path) for path in candidates if path.is_file()), None)


_XSANDBOX = _find_xsandbox()


@pytest.mark.skipif(_XSANDBOX is None, reason="xsandbox is not installed")
def test_extension_passes_xsandbox_spec(tmp_path: Path) -> None:
    """Exercise handshake, command, floating handler, render, and input RPCs."""
    assert _XSANDBOX is not None
    if " " in sys.executable or " " in str(_ROOT / "main.py"):
        pytest.skip("xsandbox currently splits the extension command on spaces")

    report_path = tmp_path / "xsandbox-report.json"
    clipboard_path = tmp_path / "clipboard.yaml"
    bin_path = tmp_path / "bin"
    bin_path.mkdir()
    for command in ("pbcopy", "wl-copy", "xclip", "xsel", "clip.exe"):
        executable = bin_path / command
        executable.write_text(f"#!/bin/sh\ncat > {clipboard_path}\n")
        executable.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{bin_path}{os.pathsep}{env.get('PATH', '')}"
    proc = subprocess.run(
        [
            _XSANDBOX,
            "--spec",
            str(_SPEC),
            "--timeout",
            "45s",
            "--json",
            str(report_path),
            "--",
            sys.executable,
            str(_ROOT / "main.py"),
        ],
        capture_output=True,
        env=env,
        text=True,
        timeout=55,
        check=False,
    )

    if proc.returncode != 0:
        pytest.fail(_failure_report(proc, report_path), pytrace=False)

    report: dict[str, Any] = json.loads(report_path.read_text())
    assert report["pass"] is True
    assert [
        expectation["name"]
        for expectation in report["expectations"]
        if not expectation["pass"]
    ] == []
    copied = clipboard_path.read_text()
    assert "default_theme: mytheme" in copied
    assert '      maroon: "#123abc"' in copied


def _failure_report(proc: subprocess.CompletedProcess[str], report_path: Path) -> str:
    parts = [
        "xsandbox spec failed",
        "--- stdout ---",
        proc.stdout,
        "--- stderr ---",
        proc.stderr,
    ]
    if report_path.is_file():
        parts.extend(("--- report ---", report_path.read_text()))
    return "\n".join(parts)
