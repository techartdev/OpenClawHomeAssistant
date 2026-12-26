import errno
import importlib.util
import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "openclaw_assistant" / "oc_config_helper.py"
spec = importlib.util.spec_from_file_location("config_helper", path)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class DoctorRecovery(unittest.TestCase):
    def test_failed_doctor(self):
        original = b'{"gateway":{}}'
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            for after in (None, b"", b"  ", b'{"new":1}', b'{a: 1}', b'{"partial":'):
                with self.subTest(after=after):
                    config.write_bytes(original)

                    def repair():
                        if after is None:
                            config.unlink()
                        else:
                            config.write_bytes(after)
                        return 1

                    self.assertEqual(helper.guarded_doctor(config, repair), 1)
                    self.assertEqual(config.read_bytes(), after if after and after.strip() else original)
                    self.assertEqual(list(config.parent.glob(".doctor-*")), [])

    def test_preserve_original_when_restore_fails(self):
        original = b'{"gateway":{"auth":{"token":"fixture-secret"}}}'
        for after, operation in ((None, "link"), (b"", "replace")):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as root:
                config = Path(root) / "openclaw.json"
                config.write_bytes(original)

                def repair():
                    if after is None:
                        config.unlink()
                    else:
                        config.write_bytes(after)
                    return 1

                stderr = io.StringIO()
                error = OSError(errno.ENOSPC, "No space left on device")
                target = helper.os if operation == "link" else Path
                with patch.object(target, operation, side_effect=error) as restore, redirect_stderr(stderr):
                    with self.assertRaises(OSError) as raised:
                        helper.guarded_doctor(config, repair)
                restore.assert_called_once()
                self.assertEqual(raised.exception.errno, errno.ENOSPC)
                staged, = Path(root).glob(".doctor-*/original")
                self.assertEqual(staged.read_bytes(), original)
                self.assertIn(str(staged), stderr.getvalue())
                self.assertNotIn("fixture-secret", stderr.getvalue())

    def test_exception_during_repair_preserves_original(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            original = b'{"gateway":{}}'
            config.write_bytes(original)

            def repair():
                config.unlink()
                raise OSError(errno.EIO, "Repair interrupted")

            stderr = io.StringIO()
            with redirect_stderr(stderr), self.assertRaises(OSError):
                helper.guarded_doctor(config, repair)
            staged, = Path(root).glob(".doctor-*/original")
            self.assertEqual(staged.read_bytes(), original)
            self.assertIn(str(staged), stderr.getvalue())

    def test_failed_staging_skips_repair_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            config.write_bytes(b"{}")
            error = OSError(errno.ENOSPC, "No space left on device")
            with patch.object(helper.os, "fsync", side_effect=error):
                with self.assertRaises(OSError):
                    helper.guarded_doctor(config, lambda: self.fail("repair ran without a backup"))
            self.assertEqual(config.read_bytes(), b"{}")
            self.assertEqual(list(config.parent.glob(".doctor-*")), [])

    def test_success_and_non_json_input(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            for before, status in ((b'{}', 0), (b'{key:1}', 1)):
                config.write_bytes(before)
                self.assertEqual(helper.guarded_doctor(config, lambda: config.write_bytes(b"") or status), status)
                self.assertEqual(config.read_bytes(), b"")
