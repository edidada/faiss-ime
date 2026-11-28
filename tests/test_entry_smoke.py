import json
import pathlib
import subprocess
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from run_matrix import enrich
from entry_data import validate_entry,validate_guard

class Smoke(unittest.TestCase):
    def test_real_scopes(self):
        binary,guard=sys.argv[1:3]
        meta=dict(run_id='entry-smoke',hostname='k3',source_commit='0'*40,compiler='gcc')
        for observer in ('sample','shape'):
            r=subprocess.run([binary,'32','4','33','1','2','20260904',observer],capture_output=True,text=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr)
            rows=enrich([json.loads(x) for x in r.stdout.splitlines()],meta)
            env=json.loads(r.stderr)
            self.assertEqual(len(validate_entry(rows,env,(32,4,33),1,2,guard,observer)),7)
            self.assertEqual(len(rows),21)
    def test_validate_only_profile(self):
        binary=pathlib.Path(sys.argv[1]).parent/'bench_guard'
        r=subprocess.run([str(binary)],capture_output=True,text=True,timeout=60)
        self.assertEqual(r.returncode,0,r.stderr)
        rows=[json.loads(x) for x in r.stdout.splitlines()]
        self.assertEqual(len(validate_guard(rows,sys.argv[2])),2)
        self.assertEqual(len(rows),40)

if __name__=='__main__':unittest.main(argv=[sys.argv[0]])
