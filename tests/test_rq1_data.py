import copy,pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from rq1_data import BACKENDS,shapes,validate

def fixture():
    records=[]
    for d,m,n,reuse in shapes('--slice'):
        for backend in BACKENDS:
            for warm,count in [(True,5),(False,30)]:
                for repetition in range(count):
                    records.append(dict(schema='rq1-v1',mode='--slice',dim=d,nq=m,nb=n,reuse=reuse,backend=backend,
                      correct=True,cpu_start=8,cpu_end=8,warmup=warm,repetition=repetition,score_checksum='123',
                      calls_ns=100,episode_ns=200,prepare_ns=20 if backend=='ime-prepacked' else 0,prepare_inner_ns=0,
                      release_ns=10 if backend=='ime-prepacked' else 0,pack_sum_ns=5,kernel_sum_ns=10,
                      prepared_bytes=((n+31)//32)*32*d if backend=='ime-prepacked' else 0))
    return records

class DataTest(unittest.TestCase):
    def test_complete_and_damaged_experiment(self):
        good=fixture(); self.assertEqual(len(validate(good,'--slice')),102)
        with self.assertRaises(ValueError): validate(good[:-1],'--slice')
        bad=copy.deepcopy(good);bad[0]['score_checksum']='456'
        with self.assertRaises(ValueError): validate(bad,'--slice')
        bad=copy.deepcopy(good);bad[0]['episode_ns']=0
        with self.assertRaises(ValueError): validate(bad,'--slice')
        bad=copy.deepcopy(good);bad[0]['correct']=False
        with self.assertRaises(ValueError): validate(bad,'--slice')
        bad=copy.deepcopy(good);bad[0]['calls_ns']=float('nan')
        with self.assertRaises(ValueError): validate(bad,'--slice')

if __name__=='__main__': unittest.main()
