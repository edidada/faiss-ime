import json
import pathlib
import sys
import unittest
from strong_rvv_fixture import artifact_directory

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import collect_strong_rvv as collector
from strong_rvv_data import SHAPES


class CollectorTests(unittest.TestCase):
    def test_schedule_has_five_independent_replicates_per_shape(self):
        jobs = collector.jobs()
        self.assertEqual(len(jobs), 30)
        self.assertEqual(set(jobs), {(s, r) for s in SHAPES for r in range(5)})
        self.assertEqual(jobs, collector.jobs())
        for r in range(5):
            self.assertEqual({rep for _, rep in jobs[r*6:(r+1)*6]}, {r})

    def test_failure_keeps_partial_stdout_and_stderr(self):
        result = dict(status='timeout', returncode=None, signal=None,
                      stdout='partial\n', stderr='thermal stop\n', command=['bench'])
        with artifact_directory() as temp:
            target = pathlib.Path(temp) / 'failed'
            with self.assertRaises(ValueError):
                collector.store_process(target, result, (32, 1, 32), 0)
            self.assertEqual((target/'samples.jsonl').read_text(), 'partial\n')
            self.assertEqual(json.loads((target/'process.json').read_text()), result)
            self.assertEqual((target/'stderr.txt').read_text(), 'thermal stop\n')

    def test_refuses_overwriting_existing_job(self):
        with artifact_directory() as temp:
            with self.assertRaises(FileExistsError):
                collector.store_process(pathlib.Path(temp), {}, (32, 1, 32), 0)


if __name__ == '__main__':
    unittest.main()
