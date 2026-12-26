import importlib.util
import tempfile
import unittest
from pathlib import Path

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

    def test_success_and_non_json_input(self):
        with tempfile.TemporaryDirectory() as root:
            config = Path(root) / "openclaw.json"
            for before, status in ((b'{}', 0), (b'{key:1}', 1)):
                config.write_bytes(before)
                self.assertEqual(helper.guarded_doctor(config, lambda: config.write_bytes(b"") or status), status)
                self.assertEqual(config.read_bytes(), b"")
