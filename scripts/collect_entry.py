#!/usr/bin/env python3
import argparse
import datetime
import hashlib
import itertools
import json
import pathlib
import random
import socket
import subprocess
import time

from entry_data import SHAPES,validate_entry,validate_guard
from run_matrix import enrich
from process_guard import run_checked

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def identities(builds):
    result={}
    for guard,build in builds.items():
        cache=(build/'CMakeCache.txt').read_text()
        if 'VECTOR_IME_WORD_MASK:BOOL='+('ON' if guard=='word' else 'OFF') not in cache:
            raise ValueError('build guard option mismatch')
        objects={p.name:sha(p) for p in (build/'CMakeFiles/vector_ime_kernels.dir/src').glob('*.o')}
        if len(objects)!=10 or 'capability.cpp.o' not in objects:raise ValueError('object coverage')
        result[guard]=dict(build=str(build),benchmark_sha256=sha(build/'bench_entry_observer'),probe_sha256=sha(build/'bench_guard'),
                           object_sha256=objects,compile_commands_sha256=sha(build/'compile_commands.json'),cache_sha256=sha(build/'CMakeCache.txt'))
    a,b=(result[g]['object_sha256'] for g in ('scan','word'))
    if set(a)!=set(b) or any(a[k]!=b[k] for k in a if k!='capability.cpp.o') or a['capability.cpp.o']==b['capability.cpp.o']:
        raise ValueError('expected only capability object to differ')
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--scan',type=pathlib.Path,required=True);p.add_argument('--word',type=pathlib.Path,required=True)
    p.add_argument('--round',type=int,choices=(1,2),default=1);p.add_argument('--output',type=pathlib.Path);p.add_argument('--audit',action='store_true');a=p.parse_args()
    repo=pathlib.Path(__file__).resolve().parents[1]
    builds={'scan':a.scan,'word':a.word};identity=identities(builds)
    if a.audit:print(json.dumps(identity,indent=2));return
    if a.output is None:p.error('--output required unless --audit')
    if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True).strip():raise ValueError('clean source required')
    a.output.mkdir(parents=True,exist_ok=False);utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
    meta=dict(schema='entry-run-v1',run_id=a.output.name,round=a.round,start_utc=utc(),hostname=socket.gethostname(),
              source_commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(),
              compiler=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],builds=identity,
              seed=20260904,warmups=5,repetitions=30,probe_loops=4096,probe_repetitions=15,
              scope='fresh same safety contract; unchanged numerical objects; sample vs shape-boundary temperature observation',
              caveats=['shape temperature does not establish within-shape peak','poison/check/printing remain per call in both modes','cross-condition repetitions are unpaired','validation PMU is not a matrix-compute measurement','same seeds; one platform; no cache PMU'])
    (a.output/'start-manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
    for guard,build in builds.items():
        for file in ('compile_commands.json','CMakeCache.txt'):(a.output/(guard+'-'+file)).write_bytes((build/file).read_bytes())
    jobs=list(itertools.product(SHAPES,('sample','shape'),('scan','word')));random.Random(20260904).shuffle(jobs)
    if a.round==2:jobs.reverse()
    complete=[];start=time.monotonic()
    for index,(shape,observer,guard) in enumerate(jobs):
        key='d%d-m%d-n%d-%s-%s'%(*shape,observer,guard);out=a.output/key;out.mkdir()
        command=[str(builds[guard]/'bench_entry_observer'),*(str(x) for x in shape),'5','30','20260904',observer]
        result=run_checked(command,timeout=900)
        (out/'process.json').write_text(json.dumps(result,indent=2)+'\n');(out/'stdout.jsonl').write_text(result['stdout'])
        try:
            if result['status']!='ok':raise ValueError('process failed: '+result['status'])
            rows=enrich([json.loads(x) for x in result['stdout'].splitlines()],meta);env=json.loads(result['stderr'])
            (out/'samples.jsonl').write_text(''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rows));(out/'boundary.json').write_text(json.dumps(env,indent=2)+'\n')
            validate_entry(rows,env,shape,5,30,guard,observer)
        except (ValueError,KeyError,TypeError) as error:
            (a.output/'failure.json').write_text(json.dumps(dict(job=key,error=str(error),end_utc=utc()),indent=2)+'\n');raise
        complete.append(dict(key=key,shape=shape,guard=guard,observer=observer,records=len(rows),samples_sha256=sha(out/'samples.jsonl'),boundary_sha256=sha(out/'boundary.json')))
        print(json.dumps(dict(completed=index+1,total=len(jobs),job=key,loop_seconds=env['loop_wall_ns']/1e9,observation_seconds=env['loop_observation_ns']/1e9,elapsed_seconds=time.monotonic()-start)),flush=True)
    profiles=[]
    for guard in (('scan','word') if a.round==1 else ('word','scan')):
        result=run_checked([str(builds[guard]/'bench_guard')],timeout=180);out=a.output/('pmu-'+guard);out.mkdir()
        (out/'process.json').write_text(json.dumps(result,indent=2)+'\n');(out/'samples.jsonl').write_text(result['stdout'])
        if result['status']!='ok':raise ValueError('PMU probe failed; process output retained')
        rows=[json.loads(x) for x in result['stdout'].splitlines()];validate_guard(rows,guard)
        fractions=[r['running_ns']/r['enabled_ns'] for r in rows if not r['warmup']]
        profiles.append(dict(key=out.name,guard=guard,records=len(rows),samples_sha256=sha(out/'samples.jsonl'),min_running_fraction=min(fractions),ineligible_count=sum(f<.99 for f in fractions)))
    meta.update(end_utc=utc(),status='validated',jobs=complete,profiles=profiles,timing_records=sum(j['records'] for j in complete),
                pmu_records=sum(j['records'] for j in profiles),measured_records=2580,wall_seconds=time.monotonic()-start)
    if meta['timing_records']!=2940 or meta['pmu_records']!=80:raise ValueError('coverage total mismatch')
    (a.output/'run-manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(json.dumps({k:meta[k] for k in ('run_id','timing_records','pmu_records','measured_records','wall_seconds')}))

if __name__=='__main__':main()
