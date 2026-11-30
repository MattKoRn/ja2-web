import importlib.util
from pathlib import Path
import unittest
import tempfile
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

    def test_copy_unchanged_preserves_mtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, dest = Path(tmp) / "source", Path(tmp) / "dest"
            source.write_bytes(b"same")
            self.assertTrue(launcher.copy_changed(source, dest))
            before = dest.stat().st_mtime_ns
            self.assertFalse(launcher.copy_changed(source, dest))
            self.assertEqual(dest.stat().st_mtime_ns, before)
            source.write_bytes(b"new!")
            self.assertTrue(launcher.copy_changed(source, dest))
            self.assertEqual(dest.read_bytes(), b"new!")

    def test_data_only_update_changes_engine_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = root / "engine"
            engine.mkdir()
            (engine / "ja2.js").write_bytes(b"_ja2_auto_combat_protocol")
            (engine / "ja2.wasm").write_bytes(b"\0asm")
            (engine / "ja2.data").write_bytes(b"data")
            with patch.object(launcher, "SITE", root / "site"):
                first = launcher.publish_engine(engine)
                before = (first / "ja2.js").stat().st_mtime_ns
                self.assertEqual(first, launcher.publish_engine(engine))
                self.assertEqual(before, (first / "ja2.js").stat().st_mtime_ns)
                (engine / "ja2.data").write_bytes(b"changed")
                self.assertNotEqual(first, launcher.publish_engine(engine))

    def test_preload_stamp_tracks_add_change_delete(self):
        from incremental import preload_stamp
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            data = work / "fsroot" / "asset.json"
            data.parent.mkdir()
            data.write_text("a")
            stamp = preload_stamp(work)
            first = stamp.read_bytes()
            before = stamp.stat().st_mtime_ns
            preload_stamp(work)
            self.assertEqual(before, stamp.stat().st_mtime_ns)
            data.write_text("b")
            preload_stamp(work)
            self.assertNotEqual(first, stamp.read_bytes())
            data.unlink()
            preload_stamp(work)
            self.assertEqual(stamp.read_bytes(), b"\n")

if __name__ == "__main__":
    unittest.main()
