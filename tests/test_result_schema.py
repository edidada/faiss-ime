import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from matrix_data import METHODS, validate_shape, shape_grid


def fixture():
    rows = []
    for rep in range(2):
        for slot, method in enumerate(METHODS):
            life = method == 'ime-lifecycle'
            rows.append(dict(schema='matrix-v1', run_id='test', timestamp='2026-09-05T00:00:00+00:00',
                hostname='k3', kernel_commit='a'*40, compiler='gcc', backend=method, metric='IP', dtype='int8',
                dim=32, nq=1, nb=32, threads=1, cpu_list=[8], pack_mode='lifecycle' if life else 'online' if method=='ime-online' else 'prepacked' if method=='ime-prepacked' else 'none',
                warmup_count=1, warmup=rep==0, repetition=0, order_slot=slot,
                prepare_ns=10 if life else 0, calls_ns=100, release_ns=10 if life else 0,
                pack_ns=10, kernel_ns=50, launch_sync_ns=0, total_ns=140 if life else 110,
                checksum='123', expected_checksum='123', status='ok', scores_checked=32,
                cpu_start=8, cpu_end=8, cpu_freq_khz=1800000,
                environment_before=dict(frequency_khz=1800000,thermal_zones=[dict(zone='thermal_zone0',type='top',temperature_millic=60000)]),
                environment_after=dict(frequency_khz=1800000,thermal_zones=[dict(zone='thermal_zone0',type='top',temperature_millic=60000)]),
                temperature_millic=60000, minor_faults=0,major_faults=0,voluntary_switches=0,involuntary_switches=0,
                cycles=None,instructions=None,cache_misses=None,pmu_status='not_collected',
                db_prepare_reference_ns=100,db_prepared_bytes=1024, db_buffer_peak_bytes=2048 if method in ('ime-online','ime-lifecycle') else 1024))
    return rows


class SchemaTests(unittest.TestCase):
    def test_schema_required_fields_and_metadata_rules_are_exercised(self):
        schema=json.loads((pathlib.Path(__file__).resolve().parents[1]/'schema'/'sample.schema.json').read_text())
        for field in schema['required']:
            rows=fixture();del rows[0][field]
            with self.assertRaises(ValueError,msg=field):validate_shape(rows,(32,1,32),1,1)
        for field in ('run_id','timestamp','hostname','kernel_commit','compiler'):
            self.assertEqual(schema['properties'][field]['type'],'string')
            rows=fixture();rows[0][field]=None
            with self.assertRaises(ValueError):validate_shape(rows,(32,1,32),1,1)
    def test_reject_invalid_metadata_values(self):
        for key,value in [('run_id',''),('timestamp','not-a-date'),('timestamp','2026-09-05T00:00:00'),
                          ('kernel_commit',None),('kernel_commit','abc'),('compiler',None),('hostname','')]:
            rows=fixture();rows[0][key]=value
            with self.assertRaises(ValueError,msg=key):validate_shape(rows,(32,1,32),1,1)
    def test_coverage_and_cost_contract(self):
        self.assertEqual(len(shape_grid('pilot')),36)
        self.assertEqual(len(shape_grid('full')),420)
        self.assertEqual(len(validate_shape(fixture(),(32,1,32),1,1)),7)

    def test_reject_bad_evidence_not_just_missing_keys(self):
        for key, value in [('total_ns',float('nan')),('kernel_ns',1000),('status','wrong'),('checksum','0'),
                           ('cpu_end',0),('major_faults',-1),('cycles',0),('db_prepared_bytes',99)]:
            rows=fixture();rows[0][key]=value
            with self.assertRaises(ValueError,msg=key):validate_shape(rows,(32,1,32),1,1)
        rows=fixture();del rows[0]['temperature_millic']
        with self.assertRaises(ValueError):validate_shape(rows,(32,1,32),1,1)
        with self.assertRaises(ValueError):validate_shape(fixture()[:-1],(32,1,32),1,1)

    def test_nullable_sensors_are_not_zero_and_order_is_unique(self):
        rows=fixture()
        for row in rows:
            row['temperature_millic']=None
            row['environment_before']['thermal_zones'][0]['temperature_millic']=None
            row['environment_after']['thermal_zones'][0]['temperature_millic']=None
        self.assertEqual(len(validate_shape(rows,(32,1,32),1,1)),7)
        rows[-1]['order_slot']=0
        with self.assertRaises(ValueError):validate_shape(rows,(32,1,32),1,1)


if __name__ == '__main__':
    unittest.main()
