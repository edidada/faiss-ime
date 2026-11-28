#!/usr/bin/env python3
"""Validate frozen raw evidence and emit descriptive, per-run comparisons."""
import argparse
import collections
import csv
import hashlib
import json
import pathlib
import random
import statistics as stats

from m1m4_data import pmu_quality, validate


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def percentile(values, q):
    values = sorted(values)
    index = (len(values) - 1) * q
    lower = int(index)
    return values[lower] + (values[min(lower + 1, len(values)-1)] - values[lower]) * (index-lower)


def paired_ratio(numerator, denominator, field, resamples=2000):
    a = {r['repetition']: r[field]/r['loops'] for r in numerator}
    b = {r['repetition']: r[field]/r['loops'] for r in denominator}
    if set(a) != set(b) or len(a) != len(numerator) or len(b) != len(denominator) or not a:
        raise ValueError('paired repetitions required')
    pairs = [(a[i], b[i]) for i in sorted(a)]
    if any(x <= 0 or y <= 0 for x, y in pairs):
        raise ValueError('positive ratio inputs required')
    ratio = stats.median(a.values())/stats.median(b.values())
    rng = random.Random(20260909)
    boot = []
    for _ in range(resamples):
        sample = rng.choices(pairs, k=len(pairs))
        boot.append(stats.median(x[0] for x in sample)/stats.median(x[1] for x in sample))
    return ratio, percentile(boot, .025), percentile(boot, .975)


def summarize_group(key, rows):
    row = dict(zip(('dim', 'nq', 'nb', 'method'), key))
    row['count'] = len(rows)
    for name in ('total', 'pack', 'kernel'):
        values = [r[name+'_ns']/r['loops'] for r in rows]
        row[name+'_median_ns'] = stats.median(values)
        row[name+'_p05_ns'] = percentile(values, .05)
        row[name+'_p95_ns'] = percentile(values, .95)
        row['cv_'+name] = stats.stdev(values)/stats.mean(values) if stats.mean(values) and len(values)>1 else 0
    freq = {r[k] for r in rows for k in ('frequency_before_khz', 'frequency_after_khz')}
    row.update(frequency_min_khz=min(freq), frequency_max_khz=max(freq),
               frequency_unstable=len(freq)!=1 or min(freq)<0)
    for name in ('db_prepared_bytes', 'db_prepare_ns_once', 'm1_calls_per_tile', 'm4_calls_per_tile', 'base_requested_bytes_estimate_per_call'):
        row[name] = rows[0][name]
    measured = [r for r in rows if r['pmu_measured']]
    good = [r for r in measured if r['time_running_ns']/r['time_enabled_ns'] >= .99]
    row.update(pmu_eligible_count=len(good), pmu_ineligible_count=len(measured)-len(good),
               pmu_min_running_fraction=min((r['time_running_ns']/r['time_enabled_ns'] for r in measured), default=None))
    for name in ('cycles', 'instructions', 'branches', 'branch_misses'):
        row[name+'_per_call'] = stats.median(r[name+'_raw']/r['loops'] for r in good) if good else None
    row['ipc'] = stats.median(r['instructions_raw']/r['cycles_raw'] for r in good) if good else None
    row['unstable'] = row['cv_total'] > .1 or row['frequency_unstable']
    return row


def load(path):
    manifest = json.loads((path/'run-manifest.json').read_text())
    for filename, field in (('samples.jsonl', 'samples_sha256'), ('compile_commands.json', 'compile_commands_sha256'), ('pmu-quality.json', 'pmu_quality_sha256')):
        if sha(path/filename) != manifest[field]:
            raise ValueError('SHA mismatch: '+filename)
    records = [json.loads(x) for x in (path/'samples.jsonl').read_text().splitlines()]
    if len(records) != manifest['raw_records'] or sum(not r['warmup'] for r in records) != manifest['measured_records']:
        raise ValueError('manifest count mismatch')
    groups = validate(records, manifest['mode'])
    quality = pmu_quality(records)
    if quality != json.loads((path/'pmu-quality.json').read_text()):
        raise ValueError('PMU quality mismatch')
    groups = {k: [r for r in v if not r['warmup']] for k, v in groups.items()}
    summaries = {k: summarize_group(k, v) for k, v in groups.items()}
    return manifest, groups, summaries


def contrasts(groups, summaries, mode):
    output = []
    shapes = sorted({key[:3] for key in groups})
    for shape in shapes:
        best = min(('rvv-ref', 'rvv-accum', 'rvv-auto'), key=lambda m: summaries[(*shape, m)]['total_median_ns'])
        specs = [('m1_over_m4_total', 'm1-only', 'm4-tail', 'total_ns'),
                 ('packcontrol_over_m4_total', 'm1-pack-control', 'm4-tail', 'total_ns'),
                 ('packcontrol_over_m1_total', 'm1-pack-control', 'm1-only', 'total_ns'),
                 ('m1_over_m4_kernel', 'm1-only', 'm4-tail', 'kernel_ns'),
                 ('best_rvv_over_m4_total', best, 'm4-tail', 'total_ns')]
        if mode == '--pmu':
            specs = [('m1_over_m4_cycles', 'm1-only', 'm4-tail', 'cycles_raw'),
                     ('m1_over_m4_instructions', 'm1-only', 'm4-tail', 'instructions_raw'),
                     ('packcontrol_over_m4_cycles', 'm1-pack-control', 'm4-tail', 'cycles_raw'),
                     ('packcontrol_over_m4_instructions', 'm1-pack-control', 'm4-tail', 'instructions_raw')]
        for name, num, den, field in specs:
            a, b = groups[(*shape, num)], groups[(*shape, den)]
            if mode == '--pmu':
                eligible = {r['repetition'] for r in a if r['time_running_ns']/r['time_enabled_ns'] >= .99} & {r['repetition'] for r in b if r['time_running_ns']/r['time_enabled_ns'] >= .99}
                a = [r for r in a if r['repetition'] in eligible]
                b = [r for r in b if r['repetition'] in eligible]
            if len(a) < 2:
                ratio, lo, hi = None, None, None
            else:
                ratio, lo, hi = paired_ratio(a, b, field)
            row = dict(zip(('dim', 'nq', 'nb'), shape))
            row.update(contrast=name, numerator=num, denominator=den, field=field, count=len(a), ratio=ratio, ci025=lo, ci975=hi,
                       unstable=any(summaries[(*shape, m)]['unstable'] for m in (num, den)),
                       best_rvv=best)
            output.append(row)
    return output


def boundary_comparisons(summaries):
    output = []
    for (d, m, n, method), a in sorted(summaries.items()):
        if n != 33 or (d, m, 32, method) not in summaries:
            continue
        b = summaries[d, m, 32, method]
        output.append(dict(dim=d, nq=m, method=method, candidate_33_over_32_total=a['total_median_ns']/b['total_median_ns'],
                           candidate_33_over_32_kernel=a['kernel_median_ns']/b['kernel_median_ns'],
                           unstable=a['unstable'] or b['unstable']))
    return output


def write_csv(path, rows):
    if not rows:
        raise ValueError('refuse empty output')
    with path.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--runs', nargs='+', type=pathlib.Path, required=True)
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    all_groups, all_contrasts, all_boundaries, manifests = [], [], [], []
    for path in args.runs:
        manifest, groups, summaries = load(path)
        manifests.append(manifest)
        for source, destination in ((list(summaries.values()), all_groups), (contrasts(groups, summaries, manifest['mode']), all_contrasts), (boundary_comparisons(summaries) if manifest['mode']=='--matrix' else [], all_boundaries)):
            for row in source:
                destination.append(dict(run_id=manifest['run_id'], mode=manifest['mode'], **row))
    if len({m['binary_sha256'] for m in manifests}) != 1 or len({m['source_commit'] for m in manifests}) != 1 or len({m['run_id'] for m in manifests}) != len(manifests):
        raise ValueError('unique runs of same source/binary required')
    args.output.mkdir(parents=True, exist_ok=False)
    for filename, rows in (('groups.csv', all_groups), ('contrasts.csv', all_contrasts), ('boundaries.csv', all_boundaries)):
        write_csv(args.output/filename, rows)
    summary = dict(source_commit=manifests[0]['source_commit'], binary_sha256=manifests[0]['binary_sha256'],
                   raw_records=sum(m['raw_records'] for m in manifests), measured_records=sum(m['measured_records'] for m in manifests),
                   pmu_measured_records=sum(m['pmu_measured_records'] for m in manifests),
                   pmu_ineligible_records=sum(m['pmu_ineligible_unscaled_records'] for m in manifests),
                   analysis_sha256=sha(pathlib.Path(__file__)), runs=[])
    for manifest in manifests:
        group = [r for r in all_groups if r['run_id'] == manifest['run_id']]
        comparison = [r for r in all_contrasts if r['run_id'] == manifest['run_id'] and r['contrast']=='m1_over_m4_total']
        summary['runs'].append(dict(run_id=manifest['run_id'], samples_sha256=manifest['samples_sha256'], groups=len(group),
                                    unstable_groups=sum(r['unstable'] for r in group),
                                    m4_total_wins=sum(r['ratio']>1 for r in comparison), m4_total_losses_or_ties=sum(r['ratio']<=1 for r in comparison)))
    summary['limitations'] = ['steady prepared-database call, not first-use lifecycle', 'warm synthetic INT8/IP on one A100 core',
                              'same input and shuffle seeds across independent processes', 'PMU loop profiles are distinct from single-call timing samples',
                              'all latency records retained; unscaled PMU ratios exclude running fractions below99%',
                              'exploratory paired bootstrap, 2000 resamples, 95% interval; no multiplicity correction or cross-run CI',
                              'best RVV selected from three tested implementations per shape/run; not optimal RVV',
                              'N33/N32 crosses shapes: descriptive ratios of medians, not paired-input causal intervals',
                              'instruction-requested base bytes are not DRAM traffic; cache events unsupported',
                              'small-call timings include API/clock overhead; no empty-harness subtraction']
    (args.output/'summary.json').write_text(json.dumps(summary, indent=2)+'\n')
    (args.output/'input-manifests.json').write_text(json.dumps(manifests, indent=2)+'\n')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
