import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("launcher", Path(__file__).resolve().parents[1] / "play-local.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)

class NativeBuildTests(unittest.TestCase):
    def test_native_command(self):
        with patch.object(launcher.os, "name", "posix"):
            command = launcher.build_command()
        self.assertEqual(command[0], "bash")
        self.assertTrue(command[1].endswith("build-local.sh"))

    def test_windows_native_command(self):
        with patch.object(launcher.os, "name", "nt"):
            command = launcher.build_command()
        self.assertEqual(command[0], launcher.sys.executable)
        self.assertTrue(command[1].endswith("build-windows.py"))
        self.assertEqual(command[2], str(launcher.SITE))

    def test_legacy_loader_rejected(self):
        with self.assertRaises(ValueError):
            launcher.check_loader(b"upstream")
        launcher.check_loader(b"_ja2_auto_combat_protocol")

if __name__ == "__main__":
    unittest.main()
