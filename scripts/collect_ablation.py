#!/usr/bin/env python3
import argparse,datetime,hashlib,json,pathlib,platform,socket,subprocess
from process_guard import run_checked
from ablation_data import validate
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--binary',type=pathlib.Path,required=True);p.add_argument('--mode',choices=('alloc','workset'),required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
 repo=pathlib.Path(__file__).resolve().parents[1]
 if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True).strip():raise ValueError('commit source first')
 a.output.mkdir(parents=True,exist_ok=False)
 utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
 metadata=dict(schema='ablation-run-v1',run_id=a.output.name,experiment=a.mode,start_utc=utc(),hostname=socket.gethostname(),kernel=platform.release(),
  source_commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(),
  compiler=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],binary=str(a.binary),binary_sha256=sha(a.binary),
  clock='CLOCK_MONOTONIC_RAW',cpu=8,threads=1,warmups=5,repetitions=30,seed=20260904,order_seed=20260906,
  generator='splitmix64 top byte minus128; query seed=20260904+step*0x9e3779b97f4a7c15; DB seed=20260904 xor 0xd1b54a32d192ed03',
  timing_scope='whole R-call episode including setup/release' if a.mode=='alloc' else 'setup+sum(timed calls)+release, excludes per-call poison/check; not wall latency',
  counters='getrusage(RUSAGE_THREAD) over whole episode; workset includes untimed observer; not PMU cache events',
  limitations=['warm data','local buffers only','allocation/address/first-touch effects not separable by subtraction alone','observer changes cache state in workset factorial'])
 (a.output/'start-manifest.json').write_text(json.dumps(metadata,indent=2)+'\n')
 result=run_checked([str(a.binary),'--'+a.mode],timeout=900)
 (a.output/'process-result.json').write_text(json.dumps(result,indent=2)+'\n');(a.output/'samples.jsonl').write_text(result['stdout'])
 if result['status']!='ok':raise ValueError('failed run; process result retained')
 rows=[json.loads(line) for line in result['stdout'].splitlines()];groups=validate(rows,a.mode)
 metadata.update(end_utc=utc(),status='validated',raw_records=len(rows),measured_records=sum(not r['warmup'] for r in rows),groups=len(groups),samples_sha256=sha(a.output/'samples.jsonl'))
 cache=a.binary.parent/'compile_commands.json'
 (a.output/'compile_commands.json').write_bytes(cache.read_bytes());metadata['compile_commands_sha256']=sha(cache)
 (a.output/'run-manifest.json').write_text(json.dumps(metadata,indent=2)+'\n');print(json.dumps(metadata))
if __name__=='__main__':main()
