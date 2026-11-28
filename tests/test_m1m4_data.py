import copy,pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from m1m4_data import METHODS,shapes,validate,pmu_quality
def fixture(mode):
 rows=[]
 for d,m,n in shapes(mode):
  for method in METHODS:
   for warm,count in ((True,5),(False,5 if mode=='--pmu' else 30)):
    for rep in range(count):
     padded=((n+31)//32)*32;m4=m//4 if method=='m4-tail' else 0;m1=m%4 if method=='m4-tail' else m if method.startswith('m1-') else 0
     measured=mode=='--pmu' and not warm
     rows.append(dict(schema='m1m4-v1',mode=mode,method=method,dim=d,nq=m,nb=n,warmup=warm,repetition=rep,correct=True,score_checksum='123',expected_checksum='123',cpu_start=8,cpu_end=8,
      total_ns=100,pack_ns=10,kernel_ns=20,db_prepare_ns_once=10,db_prepared_bytes=padded*d,padded_candidates=padded,m1_calls_per_tile=m1,m4_calls_per_tile=m4,base_requested_bytes_estimate_per_call=(m1+m4)*padded*d,
      loops=(256 if n>=512 else 2048) if mode=='--pmu' else 1,pmu_measured=measured,time_enabled_ns=100 if measured else 0,time_running_ns=100 if measured else 0,cycles_raw=100 if measured else 0,instructions_raw=200 if measured else 0,branches_raw=30 if measured else 0,branch_misses_raw=1 if measured else 0))
 return rows
class DataTest(unittest.TestCase):
 def test_pmu_partial_counts_are_retained_but_flagged(self):
  rows=fixture('--pmu');measured=[r for r in rows if r['pmu_measured']]
  measured[0]['time_running_ns']=1
  measured[1]['time_running_ns']=99
  self.assertEqual(len(validate(rows,'--pmu')),18)
  quality=pmu_quality(rows)
  self.assertEqual(len(quality),90)
  self.assertEqual(sum(not r['eligible_unscaled_comparison'] for r in quality),1)
  self.assertEqual(quality[0]['running_fraction'],0.01)
  self.assertTrue(quality[1]['eligible_unscaled_comparison'])
  self.assertEqual(pmu_quality(fixture('--matrix')),[])
 def test_nonmeasured_counters_must_be_zero(self):
  rows=fixture('--pmu');rows[0]['cycles_raw']=1
  with self.assertRaises(ValueError):validate(rows,'--pmu')
 def test_matrix_and_pmu_contracts(self):
  self.assertEqual(len(shapes('--matrix')),80)
  for mode,groups in (('--matrix',480),('--pmu',18)):
   rows=fixture(mode);self.assertEqual(len(validate(rows,mode)),groups)
   for key,value in [('correct',False),('total_ns',float('nan')),('m4_calls_per_tile',99),('expected_checksum','wrong')]:
    bad=copy.deepcopy(rows);bad[0][key]=value
    with self.assertRaises(ValueError):validate(bad,mode)
   with self.assertRaises(ValueError):validate(rows[:-1],mode)
if __name__=='__main__':unittest.main()
