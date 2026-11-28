#!/usr/bin/env python3
"""Analyze retained full-call INT8 samples; fail on missing/invalid measurements."""
import argparse
import collections
import csv
import hashlib
import json
import math
import pathlib
import statistics

def summarize(records):
    groups = collections.defaultdict(list)
    for r in records:
        if not r['correct'] or r['status_code'] != 0 or r['cpu_start'] != 8 or r['cpu_end'] != 8:
            raise ValueError('incorrect result or execution domain')
        for field in ('total_ns','kernel_ns','pack_ns'):
            if not isinstance(r[field], int) or r[field] < 0:
                raise ValueError('invalid duration')
        if r['total_ns'] <= 0 or r['total_ns'] < r['kernel_ns'] + r['pack_ns']:
            raise ValueError('phase durations exceed full call')
        groups[(r['dim'],r['nq'],r['nb'],r['backend'])].append(r)
    rows=[]
    for (dim,nq,nb,backend),samples in sorted(groups.items()):
        measured=[r for r in samples if not r['warmup']]
        warm=[r for r in samples if r['warmup']]
        if sorted(r['repetition'] for r in measured) != list(range(30)) or sorted(r['repetition'] for r in warm) != list(range(5)):
            raise ValueError('missing/duplicate warmups or repetitions')
        if len({r['score_checksum'] for r in samples}) != 1:
            raise ValueError('unstable result checksum')
        total=[r['total_ns'] for r in measured]
        cv=statistics.stdev(total)/statistics.mean(total)
        freq=[r[key] for r in samples for key in ('frequency_before_khz','frequency_after_khz')]
        rows.append(dict(dim=dim,nq=nq,nb=nb,backend=backend,count=len(measured),
            total_median_ns=statistics.median(total),total_mean_ns=statistics.mean(total),
            kernel_median_ns=statistics.median(r['kernel_ns'] for r in measured),
            pack_median_ns=statistics.median(r['pack_ns'] for r in measured),
            pack_fraction_median=statistics.median(r['pack_ns']/r['total_ns'] for r in measured),
            cv=cv,unstable=cv>0.1,frequency_min_khz=min(freq),frequency_max_khz=max(freq),
            score_checksum=samples[0]['score_checksum']))
    pairs=[]
    by_shape=collections.defaultdict(dict)
    for row in rows:
        by_shape[row['dim'],row['nq'],row['nb']][row['backend']]=row
    for shape,backends in sorted(by_shape.items()):
        if set(backends) != {'scalar','rvv','ime-online'}:
            raise ValueError('incomplete backend comparison')
        if len({r['score_checksum'] for r in backends.values()}) != 1:
            raise ValueError('cross-backend result mismatch')
        rvv,ime=backends['rvv'],backends['ime-online']
        pairs.append(dict(dim=shape[0],nq=shape[1],nb=shape[2],
            rvv_total_ns=rvv['total_median_ns'],ime_total_ns=ime['total_median_ns'],
            total_speedup=rvv['total_median_ns']/ime['total_median_ns'],
            kernel_phase_ratio=rvv['kernel_median_ns']/ime['kernel_median_ns'],
            ime_pack_fraction=ime['pack_fraction_median'],rvv_cv=rvv['cv'],ime_cv=ime['cv'],
            unstable=rvv['unstable'] or ime['unstable'],
            frequency_min_khz=min(rvv['frequency_min_khz'],ime['frequency_min_khz']),
            frequency_max_khz=max(rvv['frequency_max_khz'],ime['frequency_max_khz'])))
    return rows,pairs

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=pathlib.Path)
    parser.add_argument('output',type=pathlib.Path)
    args=parser.parse_args()
    payload=(args.run/'samples.jsonl').read_bytes()
    manifest=json.loads((args.run/'run-manifest.json').read_text())
    sha=hashlib.sha256(payload).hexdigest()
    if sha != manifest['sha256_samples']:
        raise ValueError('raw SHA-256 mismatch')
    samples=[json.loads(line) for line in payload.splitlines()]
    if len(samples)!=manifest['raw_samples']:
        raise ValueError('raw count mismatch')
    rows,pairs=summarize(samples)
    expected={(d,m,n) for d in (32,128,768) for m in (1,4,16,64) for n in (32,128,512)}
    if {(p['dim'],p['nq'],p['nb']) for p in pairs} != expected:
        raise ValueError('shape matrix mismatch')
    args.output.mkdir(parents=True,exist_ok=False)
    for filename,values in [('groups.csv',rows),('comparisons.csv',pairs)]:
        with (args.output/filename).open('x',newline='') as out:
            writer=csv.DictWriter(out,fieldnames=list(values[0]))
            writer.writeheader();writer.writerows(values)
    stable=[p for p in pairs if not p['unstable']]
    summary=dict(source_commit=manifest['source_commit'],raw_sha256=sha,raw_samples=len(samples),
        measured_samples=sum(not r['warmup'] for r in samples),groups=len(rows),shapes=len(pairs),
        unstable_groups=sum(r['unstable'] for r in rows),unstable_pairs=len(pairs)-len(stable),
        ime_wins_all=sum(p['total_speedup']>1 for p in pairs),ime_losses_all=sum(p['total_speedup']<1 for p in pairs),
        ime_wins_stable=sum(p['total_speedup']>1 for p in stable),stable_pairs=len(stable),
        speedup_range_all=[min(p['total_speedup'] for p in pairs),max(p['total_speedup'] for p in pairs)],
        frequency_values_khz=sorted({r[k] for r in samples for k in ('frequency_before_khz','frequency_after_khz')}),
        analyst_script_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        caveats=['preliminary warm-data kernel calibration','no prepacked path','no Faiss FP32 speedup claim',
                 'only 30 repeated timings per point; no tail-SLO inference','thermal sensors and PMU not captured',
                 'total includes allocator/free; kernel phase includes loop/copy-back but excludes pack',
                 'CV>10% points retained and flagged'])
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary))

if __name__=='__main__':
    main()
