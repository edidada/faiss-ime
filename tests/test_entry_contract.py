import copy
import pathlib
import sys
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from test_result_schema import fixture
from entry_data import validate_entry,validate_guard


def entry_fixture(observer):
    rows=fixture()
    env=copy.deepcopy(rows[0]['environment_before'])
    for row in rows:
        row.update(guard_mode='scan',observer=observer)
        if observer=='shape':
            row['environment_before']['thermal_zones']=[]
            row['environment_after']['thermal_zones']=[]
            row['temperature_millic']=None
    boundary=dict(schema='entry-env-v1',observer=observer,guard_mode='scan',before=env,after=env,
                  full_reads=3+2*len(rows) if observer=='sample' else 3,
                  frequency_reads=2*len(rows) if observer=='shape' else 0,
                  loop_wall_ns=100000,loop_observation_ns=1000,total_observation_ns=2000)
    return rows,boundary


class EntryTests(unittest.TestCase):
    def test_guard_profiles_retain_multiplexed_but_reject_bad_environment(self):
        snapshot=entry_fixture('sample')[1]['before'];rows=[]
        for method in ('scalar-validate','rvv-validate'):
            for warm,count in ((True,5),(False,15)):
                for rep in range(count):
                    rows.append(dict(schema='guard-v1',guard_mode='scan',method=method,warmup=warm,repetition=rep,
                                     loops=4096,status_ok=4096,cpu_start=8,cpu_end=8,total_ns=100,
                                     enabled_ns=0 if warm else 100,running_ns=0 if warm else 1,
                                     cycles=0 if warm else 10,instructions=0 if warm else 20,branches=0,branch_misses=0,
                                     environment_before=copy.deepcopy(snapshot),environment_after=copy.deepcopy(snapshot)))
        self.assertEqual(len(validate_guard(rows,'scan')),2)
        rows[0]['environment_before']['frequency_khz']=1500000
        with self.assertRaises(ValueError):validate_guard(rows,'scan')
    def test_both_scopes_are_explicit(self):
        for mode in ('sample','shape'):
            rows,env=entry_fixture(mode)
            self.assertEqual(len(validate_entry(rows,env,(32,1,32),1,1,'scan',mode)),7)
    def test_no_stale_temperatures_or_missing_boundary(self):
        rows,env=entry_fixture('shape');rows[0]['environment_after']['thermal_zones']=env['after']['thermal_zones']
        with self.assertRaises(ValueError):validate_entry(rows,env,(32,1,32),1,1,'scan','shape')
        rows,env=entry_fixture('sample');env['after']['thermal_zones']=[]
        with self.assertRaises(ValueError):validate_entry(rows,env,(32,1,32),1,1,'scan','sample')
    def test_guard_mode_counts_and_nested_time(self):
        for key,value in [('guard_mode','word'),('full_reads',0),('loop_wall_ns',10)]:
            rows,env=entry_fixture('sample');env[key]=value
            with self.assertRaises(ValueError):validate_entry(rows,env,(32,1,32),1,1,'scan','sample')


if __name__=='__main__':unittest.main()
