"""Tests for read-only environment capability detection."""

import json
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from khquant_devkit.environment import detect_environment


class EnvironmentTests(unittest.TestCase):
    def test_macos_is_reported_as_validation_only(self) -> None:
        with ExitStack() as stack:
            stack.enter_context(
                patch(
                    "khquant_devkit.environment.platform.system",
                    return_value="Darwin",
                )
            )
            stack.enter_context(
                patch(
                    "khquant_devkit.environment.platform.release",
                    return_value="test",
                )
            )
            stack.enter_context(
                patch(
                    "khquant_devkit.environment.platform.machine",
                    return_value="arm64",
                )
            )
            stack.enter_context(
                patch(
                "khquant_devkit.environment.platform.python_version",
                return_value="3.9.6",
                )
            )
            stack.enter_context(
                patch(
                    "khquant_devkit.environment.importlib.util.find_spec",
                    return_value=None,
                )
            )
            info = detect_environment()

        self.assertTrue(info.is_macos)
        self.assertFalse(info.is_windows)
        self.assertFalse(info.xtquant_available)
        self.assertFalse(info.can_run_backtest)
        self.assertEqual(info.details["detection_mode"], "read_only")
        self.assertTrue(
            any("Windows" in warning for warning in info.warnings)
        )

    def test_complete_windows_paths_enable_backtest_capability(self) -> None:
        with tempfile.TemporaryDirectory() as temp_directory:
            root = Path(temp_directory)
            project = root / "OSkhQuant"
            userdata = root / "userdata_mini"
            project.mkdir()
            userdata.mkdir()
            for filename in ("khFrame.py", "khConfig.py", "khTrade.py"):
                (project / filename).write_text("", encoding="utf-8")

            with ExitStack() as stack:
                stack.enter_context(
                    patch(
                    "khquant_devkit.environment.platform.system",
                    return_value="Windows",
                    )
                )
                stack.enter_context(
                    patch(
                        "khquant_devkit.environment.importlib.util.find_spec",
                        return_value=object(),
                    )
                )
                info = detect_environment(
                    oskhquant_root=project,
                    qmt_userdata_path=userdata,
                )

        self.assertTrue(info.is_windows)
        self.assertTrue(info.xtquant_available)
        self.assertTrue(info.oskhquant_available)
        self.assertTrue(info.qmt_available)
        self.assertTrue(info.can_run_backtest)

    def test_environment_info_is_json_serializable(self) -> None:
        with patch(
            "khquant_devkit.environment.importlib.util.find_spec",
            return_value=None,
        ):
            info = detect_environment()

        payload = json.loads(info.to_json())

        self.assertIn("system", payload)
        self.assertIn("can_run_backtest", payload)


if __name__ == "__main__":
    unittest.main()
