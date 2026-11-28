import json,pathlib,subprocess,sys
p=subprocess.run([str(pathlib.Path(sys.argv[1])),'--smoke'],capture_output=True,text=True,check=True)
rows=[json.loads(x) for x in p.stdout.splitlines()];assert len(rows)==18
assert len({r['method'] for r in rows})==6
assert len({r['score_checksum'] for r in rows})==1
for r in rows:
 assert r['correct'] and r['score_checksum']==r['expected_checksum'] and r['cpu_start']==r['cpu_end']==8
 assert r['total_ns']>=r['pack_ns']+r['kernel_ns'] and r['total_ns']>0
 if r['method']=='m4-tail':assert r['m4_calls_per_tile']==1 and r['m1_calls_per_tile']==1
 if r['method']=='m1-only':assert r['m4_calls_per_tile']==0 and r['m1_calls_per_tile']==5
print(json.dumps({'samples':len(rows),'status':'pass'}))
