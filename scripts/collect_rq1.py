#!/usr/bin/env python3
import argparse,datetime,hashlib,json,pathlib,platform,socket,subprocess
from process_guard import run_checked
from rq1_data import validate

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--binary',type=pathlib.Path,required=True)
    parser.add_argument('--mode',choices=['slice','reuse','reuse-zoom'],required=True)
    parser.add_argument('--output',type=pathlib.Path,required=True)
    args=parser.parse_args()
    repo=pathlib.Path(__file__).resolve().parents[1]
    if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True).strip():
        raise ValueError('source must be committed and clean')
    args.output.mkdir(parents=True,exist_ok=False)
    utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
    metadata={'schema':'rq1-run-v1','run_id':args.output.name,'start_utc':utc(),'hostname':socket.gethostname(),
      'kernel':platform.release(),'source_commit':subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(),
      'compiler':subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],
      'binary':str(args.binary),'binary_sha256':sha(args.binary),'clock':'CLOCK_MONOTONIC_RAW',
      'mode':'--'+args.mode,'threads':1,'cpu':8,'metric':'IP','dtype':'signed-int8 / int32-accumulation',
      'seed':20260904,'order_seed':20260905,'warmups':5,'repetitions':30,
      'generator':'splitmix64 top byte minus 128; query seed=20260904+step*0x9e3779b97f4a7c15; db seed=20260904 xor 0xd1b54a32d192ed03',
      'query_sequence':'reuse episodes use distinct step query buffers; same sequence for every backend',
      'counting':'episode includes preparation, R calls and final release; single-call steady state is calls_ns',
      'limitations':['warm reused data','no PMU or thermal attribution','best tested RVV is an offline bound, not an optimality claim']}
    (args.output/'start-manifest.json').write_text(json.dumps(metadata,indent=2)+'\n')
    command=[str(args.binary),'--'+args.mode]
    metadata['command']=command
    result=run_checked(command,timeout=900)
    (args.output/'process-result.json').write_text(json.dumps(result,indent=2)+'\n')
    (args.output/'samples.jsonl').write_text(result['stdout'])
    if result['status']!='ok': raise RuntimeError('run failed; full process result retained')
    rows=[json.loads(line) for line in result['stdout'].splitlines()]
    grouped=validate(rows,metadata['mode'])
    metadata.update(end_utc=utc(),status='validated',raw_records=len(rows),measured_records=sum(not r['warmup'] for r in rows),
      groups=len(grouped),samples_sha256=sha(args.output/'samples.jsonl'))
    cache=args.binary.parent/'compile_commands.json'
    if cache.is_file():
        (args.output/'compile_commands.json').write_bytes(cache.read_bytes())
        metadata['compile_commands_sha256']=sha(cache)
    (args.output/'run-manifest.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(json.dumps(metadata))

if __name__=='__main__': main()
