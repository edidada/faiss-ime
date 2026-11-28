import json
import pathlib
import subprocess
import sys
import unittest

class CalibrationTest(unittest.TestCase):
    def test_three_backends_emit_measured_full_cost_and_equal_scores(self):
        binary = pathlib.Path(sys.argv_binary)
        self.assertTrue(binary.is_file(), "calibration binary missing")
        result = subprocess.run([str(binary), "--smoke"], text=True, capture_output=True, check=True)
        samples = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(samples), 9)
        self.assertEqual(sum(not x["warmup"] for x in samples), 6)
        self.assertEqual({x["backend"] for x in samples}, {"scalar", "rvv", "ime-online"})
        self.assertEqual(len({x["score_checksum"] for x in samples}), 1)
        for sample in samples:
            self.assertTrue(sample["correct"])
            self.assertGreater(sample["total_ns"], 0)
            self.assertGreaterEqual(sample["total_ns"], sample["kernel_ns"] + sample["pack_ns"])
            self.assertEqual(sample["cpu_start"], 8)
            self.assertEqual(sample["cpu_end"], 8)
            self.assertEqual((sample["nq"], sample["nb"], sample["dim"]), (4,33,32))

if __name__ == "__main__":
    sys.argv_binary = sys.argv.pop(1)
    unittest.main()
