#!/usr/bin/env python3
"""Per-shape pilot evidence, with distinct full-lifecycle and steady scopes."""
import argparse
import collections
import csv
import hashlib
import json
import pathlib
import statistics as stats

from analyze_m1m4 import paired_ratio, percentile
from matrix_data import METHODS, shape_grid, validate_shape, quality


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def summarize(rows):
    first=rows[0]
    result={k:first[k] for k in ('dim','nq','nb','backend','db_prepared_bytes','db_buffer_peak_bytes')}
    result['count']=len(rows)
    result['call_unattributed_median_ns']=stats.median(r['calls_ns']-r['pack_ns']-r['kernel_ns']-r.get('launch_sync_ns',0) for r in rows)
    for metric in ('total','calls','prepare','release','pack','kernel'):
        values=[r[metric+'_ns'] for r in rows]
        result[metric+'_median_ns']=stats.median(values)
        result[metric+'_p05_ns']=percentile(values,.05)
        result[metric+'_p95_ns']=percentile(values,.95)
        result['cv_'+metric]=stats.stdev(values)/stats.mean(values) if len(values)>1 and stats.mean(values)>0 else 0
    for metric in ('minor_faults','major_faults','voluntary_switches','involuntary_switches'):
        result[metric+'_sum']=sum(r[metric] for r in rows)
        result[metric+'_max']=max(r[metric] for r in rows)
        result[metric+'_median']=stats.median(r[metric] for r in rows)
    result['minor_fault_records']=sum(r['minor_faults']>0 for r in rows)
    result['switch_records']=sum(r['voluntary_switches']>0 or r['involuntary_switches']>0 for r in rows)
    no_os=[r for r in rows if all(r[k]==0 for k in ('minor_faults','major_faults','voluntary_switches','involuntary_switches'))]
    result['no_os_event_records']=len(no_os)
    result['no_os_event_total_median_ns']=stats.median(r['total_ns'] for r in no_os) if no_os else None
    temps=[r['temperature_millic'] for r in rows if r['temperature_millic'] is not None]
    result.update(peak_sensor_min_millic=min(temps,default=None),peak_sensor_max_millic=max(temps,default=None),
                  missing_temperature_records=sum(r['temperature_millic'] is None for r in rows),
                  unstable=result['cv_total']>.1)
    return result


def compare(groups):
    best=min(('rvv-ref','rvv-accum','rvv-auto'),key=lambda k:stats.median(r['total_ns'] for r in groups[k]))
    baseline=min(('scalar','rvv-ref','rvv-accum','rvv-auto'),key=lambda k:stats.median(r['total_ns'] for r in groups[k]))
    result=[]
    for name,num,den in [('rvv_over_online',best,'ime-online'),('rvv_over_lifecycle',best,'ime-lifecycle'),
                         ('rvv_over_prepacked',best,'ime-prepacked'),('lifecycle_over_prepacked','ime-lifecycle','ime-prepacked'),
                         ('online_over_lifecycle','ime-online','ime-lifecycle'),
                         ('best_baseline_over_lifecycle',baseline,'ime-lifecycle'),
                         ('best_baseline_over_prepacked',baseline,'ime-prepacked')]:
        a=[dict(r,loops=1) for r in groups[num]];b=[dict(r,loops=1) for r in groups[den]]
        ratio,low,high=paired_ratio(a,b,'total_ns')
        row={k:a[0][k] for k in ('dim','nq','nb')}
        row.update(contrast=name,numerator=num,denominator=den,best_rvv=best,best_baseline=baseline,ratio=ratio,ci025=low,ci975=high,
                   unstable=summarize(a)['unstable'] or summarize(b)['unstable'])
        result.append(row)
    return result


def scale_diagnostics(groups):
    """Exploratory leave-scale-out affine extrapolation, not a physical model."""
    cells=collections.defaultdict(dict)
    for g in groups:cells[g['dim'],g['nq'],g['backend']][g['nb']]=g
    output=[]
    for (d,m,method),by_n in sorted(cells.items()):
        if not {32,512,8192} <= set(by_n):continue
        a,b,large=(by_n[n] for n in (32,512,8192))
        prediction=b['total_median_ns']+(8192-512)*(b['total_median_ns']-a['total_median_ns'])/(512-32)
        actual=large['total_median_ns']
        output.append(dict(dim=d,nq=m,backend=method,training_candidates='32;512',evaluated_candidates=8192,
                           prediction_ns=prediction,actual_ns=actual,positive_prediction=prediction>0,
                           actual_over_prediction=actual/prediction if prediction>0 else None,
                           relative_prediction_error=(prediction-actual)/actual,
                           unstable=any(x['unstable'] for x in (a,b,large))))
    return output


def load(path):
    meta=json.loads((path/'run-manifest.json').read_text())
    if meta['status']!='validated' or meta['grid'] not in ('pilot','full'):
        raise ValueError('formal validated run required, not smoke/budget')
    for file,key in [('samples.jsonl','samples_sha256'),('compile_commands.json','compile_commands_sha256'),('quality.json','quality_sha256')]:
        if sha(path/file)!=meta[key]:raise ValueError('hash mismatch: '+file)
    records=[json.loads(line) for line in (path/'samples.jsonl').read_text().splitlines()]
    if len(records)!=meta['raw_records'] or sum(not r['warmup'] for r in records)!=meta['measured_records']:
        raise ValueError('raw count mismatch')
    by_shape=collections.defaultdict(list)
    for row in records:by_shape[row['dim'],row['nq'],row['nb']].append(row)
    if set(by_shape)!=set(shape_grid(meta['grid'])) or set(by_shape)!={tuple(s) for s in meta['shapes']}:
        raise ValueError('shape coverage')
    expected_quality=[];group_rows=[];contrast_rows=[]
    for shape in meta['shapes']:
        rows=by_shape[tuple(shape)]
        for row in rows:
            if row['run_id']!=meta['run_id'] or row['kernel_commit']!=meta['source_commit'] or row['compiler']!=meta['compiler']:
                raise ValueError('sample provenance')
        groups=validate_shape(rows,shape,meta['warmups'],meta['repetitions'])
        expected_quality.append(dict(shape=shape,**quality(rows)))
        measured={k:[r for r in v if not r['warmup']] for k,v in groups.items()}
        group_rows.extend(summarize(measured[m]) for m in METHODS)
        contrast_rows.extend(compare(measured))
    if expected_quality!=json.loads((path/'quality.json').read_text()):raise ValueError('quality recomputation mismatch')
    return meta,group_rows,contrast_rows


def write_csv(path,rows):
    with path.open('x',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--runs',nargs='+',type=pathlib.Path,required=True)
    parser.add_argument('--output',type=pathlib.Path,required=True)
    args=parser.parse_args()
    manifests=[];all_groups=[];all_contrasts=[];all_scale=[]
    for path in args.runs:
        meta,groups,contrasts=load(path);manifests.append(meta)
        all_groups.extend(dict(run_id=meta['run_id'],**r) for r in groups)
        all_contrasts.extend(dict(run_id=meta['run_id'],**r) for r in contrasts)
        all_scale.extend(dict(run_id=meta['run_id'],**r) for r in scale_diagnostics(groups))
    for key in ('source_commit','binary_sha256','grid','warmups','repetitions'):
        if len({m[key] for m in manifests})!=1:raise ValueError('matched runs required: '+key)
    if len({m['run_id'] for m in manifests})!=len(manifests):raise ValueError('duplicate run')
    args.output.mkdir(parents=True,exist_ok=False)
    write_csv(args.output/'groups.csv',all_groups);write_csv(args.output/'contrasts.csv',all_contrasts)
    if all_scale:write_csv(args.output/'scale-diagnostics.csv',all_scale)
    summary=dict(raw_records=sum(m['raw_records'] for m in manifests),measured_records=sum(m['measured_records'] for m in manifests),
                 source_commit=manifests[0]['source_commit'],binary_sha256=manifests[0]['binary_sha256'],analysis_sha256=sha(pathlib.Path(__file__)),runs=[])
    for m in manifests:
        groups=[r for r in all_groups if r['run_id']==m['run_id']]
        contrast=[r for r in all_contrasts if r['run_id']==m['run_id']]
        summary['runs'].append(dict(run_id=m['run_id'],raw_sha256=m['samples_sha256'],groups=len(groups),unstable_groups=sum(g['unstable'] for g in groups),
                                   minor_fault_records=sum(g['minor_fault_records'] for g in groups),switch_records=sum(g['switch_records'] for g in groups),
                                   peak_millic=max((g['peak_sensor_max_millic'] for g in groups if g['peak_sensor_max_millic'] is not None),default=None),
                                   median_ratio_wins={name:sum(r['ratio']>1 for r in contrast if r['contrast']==name) for name in ('rvv_over_online','rvv_over_lifecycle','rvv_over_prepacked','best_baseline_over_lifecycle','best_baseline_over_prepacked')}))
    summary['limitations']=['same seeds, warm synthetic INT8/IP, one A100 core','no hardware PMU collected in this pilot',
                            'online/lifecycle total charges prepare+call+free; prepared total excludes DB preparation','all raw samples retained; no-OS subset is descriptive conditioning, not causal removal',
                            'best of three tested RVV references, not optimal RVV','paired bootstrap 2000resamples/95% interval, no multiplicity or cross-run guarantee',
                            'sysfs and poison/check observer outside timing can still affect cache/thermal state','pilot36 does not equal full420-shape matrix']
    summary['limitations'].append('scale extrapolation is exploratory within this dataset; not externally validated or a cache/DRAM model')
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    (args.output/'input-manifests.json').write_text(json.dumps(manifests,indent=2)+'\n')
    print(json.dumps(summary))


if __name__=='__main__':main()
