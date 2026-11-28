import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from analyze_m1m4 import paired_ratio, summarize_group


class AnalysisTest(unittest.TestCase):
    def test_ratio_of_medians_keeps_pairing_and_direction(self):
        a = [{'repetition': i, 'total_ns': 2*x, 'loops': 1} for i, x in enumerate([1, 2, 10, 20, 30])]
        b = [{'repetition': i, 'total_ns': x, 'loops': 1} for i, x in enumerate([1, 2, 10, 20, 30])]
        self.assertEqual(paired_ratio(a, list(reversed(b)), 'total_ns', 200), (2, 2, 2))
        with self.assertRaises(ValueError):
            paired_ratio(a, b[:-1], 'total_ns', 200)

    def test_pmu_bad_running_fraction_excluded_from_counts_not_timing(self):
        rows = []
        for i in range(3):
            rows.append(dict(repetition=i, loops=2, total_ns=200, pack_ns=20, kernel_ns=100,
                             frequency_before_khz=1800000, frequency_after_khz=1800000,
                             db_prepared_bytes=4096, db_prepare_ns_once=100,
                             m1_calls_per_tile=4, m4_calls_per_tile=0,
                             base_requested_bytes_estimate_per_call=16384,
                             pmu_measured=True, time_enabled_ns=100, time_running_ns=100 if i<2 else 1,
                             cycles_raw=20 if i<2 else 10000, instructions_raw=40,
                             branches_raw=10, branch_misses_raw=0))
        result = summarize_group((128, 4, 32, 'm1-only'), rows)
        self.assertEqual(result['count'], 3)
        self.assertEqual(result['pmu_eligible_count'], 2)
        self.assertEqual(result['pmu_ineligible_count'], 1)
        self.assertEqual(result['cycles_per_call'], 10)
        self.assertEqual(result['ipc'], 2)
        self.assertEqual(result['total_median_ns'], 100)


if __name__ == '__main__':
    unittest.main()
