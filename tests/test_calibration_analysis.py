import importlib.util
import pathlib
import unittest

SCRIPT=pathlib.Path(__file__).resolve().parents[1]/'scripts'/'analyze_calibration.py'
spec=importlib.util.spec_from_file_location('calibration_analysis',SCRIPT)
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

def fixture():
    return [dict(dim=32,nq=4,nb=32,backend=b,correct=True,status_code=0,cpu_start=8,cpu_end=8,
        total_ns=t,kernel_ns=t//2,pack_ns=0,warmup=i<0,repetition=i+5 if i<0 else i,
        score_checksum='42',frequency_before_khz=1800000,frequency_after_khz=1800000)
        for b,t in [('scalar',40),('rvv',20),('ime-online',10)] for i in range(-5,30)]

class AnalysisTest(unittest.TestCase):
    def test_known_ratio_and_missing_or_wrong_samples(self):
        rows,pairs=module.summarize(fixture())
        self.assertEqual(len(rows),3)
        self.assertEqual(pairs[0]['total_speedup'],2)
        self.assertFalse(pairs[0]['unstable'])
        with self.assertRaisesRegex(ValueError,'missing/duplicate'):
            module.summarize(fixture()[:-1])
        damaged=fixture()
        damaged[-1]['correct']=False
        with self.assertRaises(ValueError):
            module.summarize(damaged)

if __name__=='__main__': unittest.main()
