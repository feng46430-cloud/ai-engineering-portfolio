#!/usr/bin/env python3
"""Cross-platform Python 3.11+ unittest runner for unity-offline-gates.

Invokes test_unity_offline_gates.ps1 using `pwsh` (Ubuntu Linux / macOS / PS 7)
or `powershell` (Windows PowerShell 5.1) and verifies clean-room hygiene invariants.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parent
PS_TEST_SCRIPT = MODULE_DIR / "test_unity_offline_gates.ps1"
PS_GATE_SCRIPT = MODULE_DIR / "unity-offline-roslyn-and-config-gate.ps1"
README_PATH = MODULE_DIR / "README.md"

GENERIC_LOCAL_PATH_RE = re.compile(r"(?:[A-Za-z]:\\Users\\|/Users/|/home/)", re.IGNORECASE)
GENERIC_SECRET_RE = re.compile(
    r"(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z\-_]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


def _find_powershell() -> str:
    for candidate in ("pwsh", "powershell", "powershell.exe"):
        found = shutil.which(candidate)
        if found:
            return found
    raise RuntimeError("Neither 'pwsh' nor 'powershell' was found on PATH.")


class TestUnityOfflineGates(unittest.TestCase):
    def test_controlled_red_to_green_powershell_suite(self) -> None:
        ps_exe = _find_powershell()
        cmd = [ps_exe, "-NoProfile"]
        if os.name == "nt":
            cmd.extend(["-ExecutionPolicy", "Bypass"])
        cmd.extend(["-File", str(PS_TEST_SCRIPT)])

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        self.assertEqual(proc.returncode, 0, f"PowerShell self-test failed:\n{combined}")
        for expected in (
            "[PASS] RED_1_fail_dead_and_phantom_config",
            "[PASS] RED_2_fail_main_thread_deadlocks",
            "[PASS] RED_3_require_roslyn_without_bee_cache",
            "[PASS] GREEN_1_pass_case_skip_roslyn",
            "[PASS] GREEN_2_honest_roslyn_skip_without_unity_bee",
            "UNITY_OFFLINE_GATES_SELF_TEST | Passed=5 | Failed=0",
        ):
            self.assertIn(expected, combined)

    def test_clean_room_hygiene_and_utf8_no_bom(self) -> None:
        targets = [PS_GATE_SCRIPT, PS_TEST_SCRIPT, README_PATH, *sorted((MODULE_DIR / "test-fixtures").rglob("*"))]
        for path in targets:
            if not path.is_file():
                continue
            raw = path.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM detected in {path}")
            self.assertNotIn(b"\x00", raw, f"NUL byte detected in {path}")
            text = raw.decode("utf-8")
            self.assertIsNone(GENERIC_LOCAL_PATH_RE.search(text), f"Local user path detected in {path}")
            self.assertIsNone(GENERIC_SECRET_RE.search(text), f"Generic secret pattern detected in {path}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
