import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import strong_rvv_data as data


def fixture(replica=0, warmups=1, repetitions=2, shape=(32, 1, 32)):
    d, m, n = shape
    env = {'frequency_khz': 1800000, 'thermal_zones': [
        {'zone': 'thermal_zone' + str(i), 'type': 'sensor' + str(i),
         'temperature_millic': 60000} for i in range(7)]}
    rows, events = [], [{'schema': 'strong-rvv-boundary-v1', 'kind': 'preflight',
                        'rep': -warmups, 'pid': 100 + replica, 'environment': env}]
    for rep in range(-warmups, repetitions):
        for kind in ('before', 'after'):
            events.append({'schema': 'strong-rvv-boundary-v1', 'kind': kind,
                           'rep': rep, 'pid': 100 + replica, 'environment': env})
        for slot, method in enumerate(data.METHODS):
            lifecycle = method in data.LIFECYCLE
            rows.append(dict(schema='strong-rvv-v1', backend=method,
                dim=d, nq=m, nb=n, guard_mode='word', process_replicate=replica,
                pid=100 + replica, order_seed=20260907 + replica * 101,
                warmup=rep < 0, repetition=rep + warmups if rep < 0 else rep,
                order_slot=slot, total_ns=120, calls_ns=80,
                prepare_ns=20 if lifecycle else 0, release_ns=10 if lifecycle else 0,
                pack_ns=10 if method.startswith('ime-') else 0, kernel_ns=60,
                cpu_start=8, cpu_end=8, frequency_before=1800000,
                frequency_after=1800000, checksum='42', expected_checksum='42',
                query_checksum='12', database_checksum='34', scores_checked=m*n,
                guard_ok=True, inputs_unchanged=True, status='ok', score_stride=n,
                db_prepared_bytes=((n+31)//32)*32*d, db_prepare_reference_ns=10,
                db_buffer_peak_bytes=((n+31)//32)*32*d*(2 if lifecycle or method=='ime-online' else 1),
                raw_db_bytes=n*d, query_bytes=m*d, output_bytes=(m*n+64)*4, oracle_bytes=m*n*4,
                output_address_low16=128, query_address_low16=256,
                database_address_low16=384, packed_address_low16=512))
    return rows, events


class DataTests(unittest.TestCase):
    def validate(self, rows, events):
        return data.validate_process(rows, events, (32, 1, 32), 0, 1, 2)

    def test_complete_process(self):
        self.assertEqual(self.validate(*fixture())['measured'], 22)

    def test_reject_missing_or_duplicate_method(self):
        rows, events = fixture()
        for invalid in (rows[:-1], rows[:-1] + [rows[0]]):
            with self.assertRaises(ValueError):
                self.validate(invalid, events)

    def test_reject_errors_and_accounting(self):
        for field, value in [('status', 'mismatch'), ('guard_ok', False),
                             ('inputs_unchanged', False), ('frequency_after', 1600000),
                             ('cpu_end', 0), ('checksum', 'wrong'),
                             ('query_checksum', 'changed'), ('db_prepared_bytes', 1),
                             ('total_ns', 1), ('calls_ns', float('nan')),
                             ('order_slot', 99), ('process_replicate', 9)]:
            rows, events = fixture()
            rows[-1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.validate(rows, events)

    def test_reject_false_memory_and_changing_addresses(self):
        for field, value in [('db_prepare_reference_ns', 0), ('db_buffer_peak_bytes', 1),
                             ('raw_db_bytes', 1), ('query_bytes', 1), ('output_bytes', 1),
                             ('output_address_low16', 129), ('packed_address_low16', 65536)]:
            rows, events = fixture()
            rows[-1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.validate(rows, events)

    def test_lifecycle_cost_cannot_be_free(self):
        rows, events = fixture()
        next(r for r in rows if r['backend'] == 'rvv-packed-lifecycle')['prepare_ns'] = 0
        with self.assertRaises(ValueError):
            self.validate(rows, events)

    def test_reject_missing_or_hot_thermal(self):
        for mutation in ('missing', 'null', 'hot', 'duplicate'):
            rows, events = copy.deepcopy(fixture())
            zones = events[-1]['environment']['thermal_zones']
            if mutation == 'missing':
                zones.pop()
            elif mutation == 'null':
                zones[0]['temperature_millic'] = None
            elif mutation == 'hot':
                zones[0]['temperature_millic'] = 85000
            else:
                zones[0]['zone'] = zones[1]['zone']
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.validate(rows, events)

    def test_reject_missing_boundary(self):
        rows, events = fixture()
        with self.assertRaises(ValueError):
            self.validate(rows, events[:-1])

    def test_reject_reordered_execution_records(self):
        rows, events = fixture()
        rows[0], rows[1] = rows[1], rows[0]
        with self.assertRaises(ValueError):
            self.validate(rows, events)

    def test_summary_independent_units_and_denominators(self):
        processes = []
        for replica in range(5):
            rows, events = fixture(replica, 0, 2)
            for row in rows:
                row['total_ns'] = (100 + 10*replica) if row['backend'] in data.NATIVE_RVV else 200
                if row['backend'] == 'rvv-packed-lifecycle':
                    row['total_ns'] = 400
            processes.append(rows)
        result = data.summarize_shape(processes)
        self.assertEqual(result['processes'], 5)
        self.assertAlmostEqual(result['methods']['ime-lifecycle']['native_rvv_speedup'], 0.6)
        self.assertAlmostEqual(result['methods']['ime-lifecycle']['matched_packed_rvv_speedup'], 2)
        self.assertIsNone(result['methods']['ime-online']['matched_packed_rvv_speedup'])
        self.assertEqual(len(result['methods']['ime-lifecycle']['process_medians_ns']), 5)
        with self.assertRaises(ValueError):
            data.summarize_shape(processes[:4])
        processes[-1][0]['pid'] = processes[0][0]['pid']
        with self.assertRaises(ValueError):
            data.summarize_shape(processes)


if __name__ == '__main__':
    unittest.main()
