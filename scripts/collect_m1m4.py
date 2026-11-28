#!/usr/bin/env python3
import argparse,datetime,hashlib,json,pathlib,platform,socket,subprocess
from process_guard import run_checked
from m1m4_data import validate,pmu_quality
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument('--binary',type=pathlib.Path,required=True);p.add_argument('--mode',choices=('matrix','pmu'),required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
 repo=pathlib.Path(__file__).resolve().parents[1]
 if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True).strip():raise ValueError('source must be clean')
 a.output.mkdir(parents=True,exist_ok=False);utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
 meta=dict(schema='m1m4-run-v1',run_id=a.output.name,mode='--'+a.mode,start_utc=utc(),hostname=socket.gethostname(),kernel=platform.release(),source_commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(),
  compiler=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],binary=str(a.binary),binary_sha256=sha(a.binary),cpu=8,threads=1,clock='CLOCK_MONOTONIC_RAW',seed=20260904,order_seed=20260908,
  warmups=5,measured_repetitions=5 if a.mode=='pmu' else 30,generator='splitmix64 high byte minus128; DB seed xor 0xd1b54a32d192ed03',
  scope='steady query call including query preparation/free; one-time DB preparation recorded separately, not charged per sample',
  pmu_scope='per-thread hardware group; user+kernel, excludes HV; brackets repeated API calls and loop/clock overhead; enabled/running are interval deltas',
  profile_validation='final repeated-loop output plus independent full correctness tests; observer outside PMU',
  unsupported_events=['cache-references','cache-misses'],limitations=['warm data','not whole database lifecycle','load-byte estimate is instruction-requested bytes, not DRAM traffic','PMU samples below99% running fraction must be flagged'])
 (a.output/'start-manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
 result=run_checked([str(a.binary),'--'+a.mode],timeout=900);(a.output/'process-result.json').write_text(json.dumps(result,indent=2)+'\n');(a.output/'samples.jsonl').write_text(result['stdout'])
 if result['status']!='ok':raise ValueError('run failed; raw process output retained')
 rows=[json.loads(x) for x in result['stdout'].splitlines()];groups=validate(rows,meta['mode'])
 quality=pmu_quality(rows);(a.output/'pmu-quality.json').write_text(json.dumps(quality,indent=2)+'\n')
 meta.update(end_utc=utc(),status='validated',raw_records=len(rows),measured_records=sum(not r['warmup'] for r in rows),groups=len(groups),samples_sha256=sha(a.output/'samples.jsonl'))
 meta.update(pmu_measured_records=len(quality),pmu_ineligible_unscaled_records=sum(not r['eligible_unscaled_comparison'] for r in quality),pmu_min_running_fraction=min((r['running_fraction'] for r in quality),default=None),pmu_quality_sha256=sha(a.output/'pmu-quality.json'))
 cache=a.binary.parent/'compile_commands.json';(a.output/'compile_commands.json').write_bytes(cache.read_bytes());meta['compile_commands_sha256']=sha(cache)
 (a.output/'run-manifest.json').write_text(json.dumps(meta,indent=2)+'\n');print(json.dumps(meta))
if __name__=='__main__':main()
