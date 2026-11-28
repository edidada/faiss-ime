import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from analyze_strong_rvv import analyze
from collect_strong_rvv import jobs, save, store_process
from strong_rvv_data import sha
from strong_rvv_fixture import artifact_directory
from test_strong_rvv_data import fixture


def cohort(root):
    """Synthetic I/O fixture, never used as hardware evidence."""
    for name in ('compile_commands.json', 'CMakeCache.txt'):
        (root/name).write_text('test-fixture', encoding='utf-8')
    identity = dict(source_commit='test-only', binary_sha256='test-only',
                    compile_commands_sha256=sha(root/'compile_commands.json'),
                    cache_sha256=sha(root/'CMakeCache.txt'))
    save(root/'verification.json', dict(status='native-verified', **identity))
    meta = dict(schema='strong-rvv-run-v1', status='validated', identity=identity,
                warmups=5, repetitions=30, process_replicates=5, guard_mode='word',
                raw_records=11550, measured_records=9900,
                verification_sha256=sha(root/'verification.json'), jobs=[])
    for index, (shape, replica) in enumerate(jobs()):
        key = 'r%d-d%d-m%d-n%d' % (replica, *shape)
        rows, events = fixture(replica, 5, 30, shape)
        command = ['test-only-binary', *map(str, shape), '5', '30', str(20260907+replica*101), str(replica)]
        result = dict(status='ok', returncode=0, signal=None, command=command,
                      stdout=''.join(json.dumps(r)+'\n' for r in rows),
                      stderr=''.join(json.dumps(e)+'\n' for e in events))
        counts = store_process(root/key, result, shape, replica)
        meta['jobs'].append(dict(key=key, shape=shape, replicate=replica,
                                 launch_index=index, command=command, **counts))
    save(root/'run-manifest.json', meta)
    return meta


class AnalysisTests(unittest.TestCase):
    def test_validated_full_fixture_has_correct_independent_counts(self):
        with artifact_directory() as root:
            cohort(root)
            result = analyze(root)
            self.assertEqual(result['raw_records'], 11550)
            self.assertEqual(result['measured_records'], 9900)
            self.assertEqual(len(result['shapes']), 6)
            self.assertTrue(all(s['processes'] == 5 for s in result['shapes']))

    def test_reject_tampered_raw_even_when_json_is_parseable(self):
        with artifact_directory() as root:
            meta = cohort(root)
            path = root/meta['jobs'][0]['key']/'samples.jsonl'
            path.write_text(path.read_text()+'\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'raw hash'):
                analyze(root)

    def test_reject_missing_job_and_failed_run(self):
        with artifact_directory() as root:
            meta = cohort(root)
            meta['jobs'].pop()
            save(root/'run-manifest.json', meta)
            with self.assertRaisesRegex(ValueError, 'job count'):
                analyze(root)
            save(root/'failure.json', {'error': 'test-only failure'})
            with self.assertRaisesRegex(ValueError, 'failed run'):
                analyze(root)

    def test_reject_changed_verification_and_wrong_launch_order(self):
        with artifact_directory() as root:
            meta = cohort(root)
            meta['jobs'][0]['launch_index'] = 2
            save(root/'run-manifest.json', meta)
            with self.assertRaisesRegex(ValueError, 'schedule identity'):
                analyze(root)
            (root/'verification.json').write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'verification provenance'):
                analyze(root)


if __name__ == '__main__':
    unittest.main()
