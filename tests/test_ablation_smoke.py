import json,pathlib,subprocess,sys
binary=pathlib.Path(sys.argv[1]);assert binary.is_file()
p=subprocess.run([str(binary),'--smoke'],text=True,capture_output=True,check=True)
rows=[json.loads(line) for line in p.stdout.splitlines()]
assert len(rows)==69
for r in rows:
 assert r['correct'] and r['cpu_start']==r['cpu_end']==8
 assert r['total_ns']>=r['setup_ns']+r['calls_ns']+r['release_ns']
 assert r['calls_ns']>=r['pack_ns']+r['kernel_ns']
 assert r['minor_faults']>=0 and r['major_faults']>=0
 if r['experiment']=='workset':
  assert r['total_ns']==r['setup_ns']+r['calls_ns']+r['release_ns']
  assert r['wall_episode_ns']>=r['total_ns']
 for output_mode in ('rolling','retained'):
  subset=[v for v in rows if v['experiment']==r['experiment'] and v['query_mode']==r['query_mode']]
  assert len({v['score_checksum'] for v in subset})==1
print(json.dumps({'records':len(rows),'status':'pass'}))
