import importlib.util
import pathlib
import signal
import sys
import unittest

GUARD = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "process_guard.py"

class ProcessGuardTest(unittest.TestCase):
    def test_real_child_success_signal_and_timeout(self):
        self.assertTrue(GUARD.is_file(), "process guard not implemented")
        spec = importlib.util.spec_from_file_location("process_guard", GUARD)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        ok = module.run_checked([sys.executable, "-c", "print('child-ok')"], timeout=5)
        self.assertEqual(ok["status"], "ok")
        self.assertIn("child-ok", ok["stdout"])
        crashed = module.run_checked([sys.executable, "-c", "import os,signal; os.kill(os.getpid(),signal.SIGILL)"], timeout=5)
        self.assertEqual(crashed["status"], "execution_failed")
        self.assertEqual(crashed["signal"], signal.SIGILL)
        failed = module.run_checked([sys.executable, "-c", "raise SystemExit(7)"], timeout=5)
        self.assertEqual(failed["status"], "execution_failed")
        self.assertEqual(failed["returncode"], 7)
        slow = module.run_checked([sys.executable, "-c", "import time; time.sleep(20)"], timeout=0.1)
        self.assertEqual(slow["status"], "timeout")

if __name__ == "__main__":
    unittest.main()
