import importlib.util
from pathlib import Path
import subprocess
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

    def test_wsl_ignores_container_distros(self):
        result = subprocess.CompletedProcess([], 0,
                    "docker-desktop\r\nUbuntu-24.04\r\n".encode("utf-16-le"), b"")
        with patch.object(launcher.os, "name", "nt"), \
                patch.object(launcher.subprocess, "run", return_value=result):
            command = launcher.build_command()
        self.assertEqual(command[:4], ["wsl.exe", "--distribution", "Ubuntu-24.04", "--exec"])

    def test_no_ubuntu_instructions(self):
        result = subprocess.CompletedProcess([], 0, b"docker-desktop\n", b"")
        with patch.object(launcher.os, "name", "nt"), \
                patch.object(launcher.subprocess, "run", return_value=result):
            with self.assertRaisesRegex(ValueError, "wsl --install -d Ubuntu"):
                launcher.build_command()

    def test_legacy_loader_rejected(self):
        with self.assertRaises(ValueError):
            launcher.check_loader(b"upstream")
        launcher.check_loader(b"_ja2_auto_combat_protocol")

if __name__ == "__main__":
    unittest.main()
