import json
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from matrix_data import validate_shape
from run_matrix import enrich


class Smoke(unittest.TestCase):
    def test_real_benchmark_full_outputs_and_costs(self):
        binary=sys.argv[1]
        meta=dict(run_id='smoke-test',hostname='k3',source_commit='0'*40,compiler='gcc')
        result=subprocess.run([binary,'32','4','33','1','2','20260904'],capture_output=True,text=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stderr)
        rows=enrich([json.loads(x) for x in result.stdout.splitlines()],meta)
        self.assertEqual(len(rows),21)
        self.assertEqual(len(validate_shape(rows,(32,4,33),1,2)),7)
        for bad in (['0','4','33','1','2','1'],['33','4','33','1','2','1'],['32','4','8193','1','2','1'],['32','4','33','1','0','1']):
            r=subprocess.run([binary,*bad],capture_output=True,text=True,timeout=10)
            self.assertNotEqual(r.returncode,0)
            self.assertEqual(r.stdout,'')


if __name__=='__main__':
    unittest.main(argv=[sys.argv[0]])
