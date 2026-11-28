#!/usr/bin/env python3
"""Serial per-shape runner with durable raw outputs and early quality gates."""
import argparse
import datetime
import hashlib
import json
import pathlib
import platform
import random
import socket
import subprocess
import time

from matrix_data import METHODS, quality, shape_grid, validate_shape
from process_guard import run_checked


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def enrich(records, meta):
    rows=[]
    for original in records:
        r=dict(original)
        method=r['backend']
        temps=[z['temperature_millic'] for e in ('environment_before','environment_after') for z in r[e]['thermal_zones'] if z['temperature_millic'] is not None]
        r.update(run_id=meta['run_id'],timestamp=datetime.datetime.fromtimestamp(r['timestamp_ns']/1e9,datetime.timezone.utc).isoformat(),
                 hostname=meta['hostname'],kernel_commit=meta['source_commit'],compiler=meta['compiler'],
                 metric='IP',dtype='int8',threads=1,cpu_list=[8],
                 pack_mode='lifecycle' if method=='ime-lifecycle' else 'online' if method=='ime-online' else 'prepacked' if method=='ime-prepacked' else 'none',
                 cpu_freq_khz=r['environment_before']['frequency_khz'],temperature_millic=max(temps,default=None),
                 cycles=None,instructions=None,cache_misses=None,pmu_status='not_collected')
        rows.append(r)
    return rows


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--grid',choices=('smoke','budget','pilot','full'),required=True)
    parser.add_argument('--binary',type=pathlib.Path,required=True)
    parser.add_argument('--output',type=pathlib.Path,required=True)
    args=parser.parse_args()
    repo=pathlib.Path(__file__).resolve().parents[1]
    if subprocess.check_output(['git','-C',str(repo),'status','--porcelain'],text=True).strip():
        raise ValueError('clean source required')
    shapes=shape_grid(args.grid);random.Random(20260904).shuffle(shapes)
    warmups,repetitions=(1,3) if args.grid in ('smoke','budget') else (5,30)
    args.output.mkdir(parents=True,exist_ok=False)
    utc=lambda:datetime.datetime.now(datetime.timezone.utc).isoformat()
    meta=dict(schema='matrix-run-v1',run_id=args.output.name,grid=args.grid,start_utc=utc(),hostname=socket.gethostname(),kernel=platform.release(),
              source_commit=subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip(),
              compiler=subprocess.check_output(['gcc','--version'],text=True).splitlines()[0],binary=str(args.binary),binary_sha256=sha(args.binary),
              shapes=shapes,methods=METHODS,warmups=warmups,repetitions=repetitions,shape_order_seed=20260904,method_order_seed=20260904,input_seed=20260904,
              clock='CLOCK_MONOTONIC_RAW',cpu=8,threads=1,expected_frequency_khz=1800000,thermal_stop_policy_millic=85000,
              data_generator='splitmix64 high byte minus128; DB seed xor 0xd1b54a32d192ed03',
              counters='getrusage thread deltas around timed interval; no hardware PMU collected',
              scope='online/lifecycle full cost versus prepared steady call; common persistent prepared reference allocated in all conditions',
              limitations=['warm synthetic INT8/IP','not cold-cache or Faiss','same input/order seeds across independent rounds','sysfs/poison/check observers outside timed region still affect machine state','unavailable PMU is null, not zero','no empty-harness subtraction'])
    cache=args.binary.parent/'compile_commands.json'
    (args.output/'compile_commands.json').write_bytes(cache.read_bytes());meta['compile_commands_sha256']=sha(cache)
    (args.output/'start-manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
    (args.output/'environment.txt').write_text(json.dumps(meta,indent=2)+'\n')
    all_rows=[];quality_rows=[];shape_times=[];started=time.monotonic()
    with (args.output/'samples.jsonl').open('x') as samples, (args.output/'commands.jsonl').open('x') as commands:
        for index,shape in enumerate(shapes):
            key='d%d-m%d-n%d'%tuple(shape)
            command=[str(args.binary),*(str(x) for x in shape),str(warmups),str(repetitions),'20260904']
            commands.write(json.dumps(command)+'\n');commands.flush()
            step=time.monotonic();result=run_checked(command,timeout=900)
            (args.output/(key+'-process.json')).write_text(json.dumps(result,indent=2)+'\n')
            # Exact original stdout retained separately before any metadata enrichment.
            (args.output/(key+'-stdout.jsonl')).write_text(result['stdout'])
            try:
                records=[json.loads(line) for line in result['stdout'].splitlines()]
                rows=enrich(records,meta)
                for row in rows:samples.write(json.dumps(row,separators=(',',':'))+'\n')
                samples.flush();all_rows.extend(rows)
                if result['status']!='ok':raise ValueError('process failure: '+result['status'])
                validate_shape(rows,shape,warmups,repetitions)
                q=quality(rows);quality_rows.append(dict(shape=shape,**q))
                if q['frequency_mismatch_records'] or q['thermal_stop']:raise ValueError('environment stop gate')
            except (ValueError,KeyError,TypeError) as error:
                (args.output/'failure.json').write_text(json.dumps(dict(shape=shape,error=str(error),end_utc=utc(),retained_records=len(all_rows)),indent=2)+'\n')
                raise
            shape_times.append(dict(shape=shape,wall_seconds=time.monotonic()-step))
            print(json.dumps(dict(completed=index+1,shapes=len(shapes),shape=shape,records=len(rows),peak_millic=q['peak_temperature_millic'],elapsed_seconds=time.monotonic()-started)),flush=True)
    meta.update(end_utc=utc(),status='validated',raw_records=len(all_rows),measured_records=sum(not r['warmup'] for r in all_rows),
                samples_sha256=sha(args.output/'samples.jsonl'),wall_seconds=time.monotonic()-started,shape_times=shape_times,
                missing_sensor_readings=sum(q['missing_sensor_readings'] for q in quality_rows),thermal_drift_shapes=sum(q['thermal_drift_flag'] for q in quality_rows))
    if meta['raw_records']!=len(shapes)*len(METHODS)*(warmups+repetitions):raise ValueError('total count mismatch')
    (args.output/'quality.json').write_text(json.dumps(quality_rows,indent=2)+'\n');meta['quality_sha256']=sha(args.output/'quality.json')
    (args.output/'run-manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(json.dumps({k:meta[k] for k in ('run_id','raw_records','measured_records','samples_sha256','wall_seconds','thermal_drift_shapes','missing_sensor_readings')}))


if __name__=='__main__':
    main()
