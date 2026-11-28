import json,pathlib,subprocess,sys
binary=pathlib.Path(sys.argv[1])
assert binary.is_file(),'RQ1 benchmark missing'
p=subprocess.run([str(binary),'--smoke'],capture_output=True,text=True,check=True)
samples=[json.loads(x) for x in p.stdout.splitlines()]
assert len(samples)==18
assert len({r['backend'] for r in samples})==6
assert len({r['score_checksum'] for r in samples})==1
for r in samples:
    assert r['correct'] and r['cpu_start']==r['cpu_end']==8
    assert r['episode_ns']>=r['prepare_ns']+r['calls_ns']+r['release_ns']
    assert r['calls_ns']>=r['pack_sum_ns']+r['kernel_sum_ns']
    if r['backend']=='ime-prepacked':
        assert r['prepared_bytes']==64*32 and r['prepare_ns']>0 and r['release_ns']>0
    else:
        assert r['prepared_bytes']==r['prepare_ns']==r['release_ns']==0
print(json.dumps({'samples':len(samples),'backends':6,'status':'pass'}))
