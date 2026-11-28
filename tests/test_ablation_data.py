import copy,pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from ablation_data import expected_keys,validate
def fixture(experiment):
 rows=[]
 for d,m,n,r,b,q,o in expected_keys(experiment):
  for warm,count in ((True,5),(False,30)):
   for rep in range(count):
    rows.append(dict(schema='ablation-v1',experiment=experiment,dim=d,nq=m,nb=n,reuse=r,method=b,query_mode=q,output_mode=o,
     warmup=warm,repetition=rep,correct=True,cpu_start=8,cpu_end=8,setup_ns=10 if b in ('ime-workspace','ime-prepacked','ime-online-reserved') else 0,
     release_ns=5 if b in ('ime-workspace','ime-prepacked','ime-online-reserved') else 0,calls_ns=100,
     total_ns=115 if b in ('ime-workspace','ime-prepacked','ime-online-reserved') else 100,
     wall_episode_ns=(115 if b in ('ime-workspace','ime-prepacked','ime-online-reserved') else 100) if experiment=='alloc' else 200,pack_ns=10,kernel_ns=30,minor_faults=0,major_faults=0,
     voluntary_switches=0,involuntary_switches=0,extra_db_bytes=((n+31)//32)*32*d if b in ('ime-workspace','ime-prepacked','ime-online-reserved') else 0,
     transient_db_peak_bytes=((n+31)//32)*32*d if b in ('ime-online','ime-online-reserved') else 0,
     db_buffer_peak_bytes=(2 if b=='ime-online-reserved' else 1 if b.startswith('ime-') else 0)*((n+31)//32)*32*d,
     active_query_bytes=(r if q=='distinct' else 1)*m*d,active_output_bytes=(r if o=='retained' else 1)*m*n*4,
     query_capacity_bytes=(16 if experiment=='alloc' else 32)*m*d,output_capacity_bytes=(16 if experiment=='alloc' else 32)*m*n*4,
     active_reference_bytes=r*m*n*4 if experiment=='workset' else 0,reference_capacity_bytes=(16 if experiment=='alloc' else 32)*m*n*4,
     score_checksum='test'))
 return rows
class TestData(unittest.TestCase):
 def test_factorial_coverage_and_corruptions(self):
  for experiment,count in [('alloc',63),('workset',192)]:
   rows=fixture(experiment);self.assertEqual(len(validate(rows,experiment)),count)
   with self.assertRaises(ValueError):validate(rows[:-1],experiment)
   for key,value in [('score_checksum','wrong'),('correct',False),('total_ns',float('nan')),('query_capacity_bytes',1)]:
    bad=copy.deepcopy(rows);bad[0][key]=value
    with self.assertRaises(ValueError):validate(bad,experiment)
if __name__=='__main__':unittest.main()
