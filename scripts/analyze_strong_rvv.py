#!/usr/bin/env python3
"""Validate complete pilot provenance before writing descriptive statistics."""
import argparse
import json
import pathlib

from collect_strong_rvv import jobs, save
from strong_rvv_data import SHAPES, need, sha, summarize_shape, validate_process


def analyze(run):
    meta = json.loads((run/'run-manifest.json').read_text())
    need(not (run/'failure.json').exists(), 'failed run')
    need(meta['schema'] == 'strong-rvv-run-v1' and meta['status'] == 'validated', 'run status')
    need((meta['warmups'], meta['repetitions'], meta['process_replicates'], meta['guard_mode']) ==
         (5, 30, 5, 'word'), 'run protocol')
    need(meta['raw_records'] == 11550 and meta['measured_records'] == 9900, 'declared counts')
    verification = json.loads((run/'verification.json').read_text())
    need(sha(run/'verification.json') == meta['verification_sha256'] and
         verification['status'] == 'native-verified', 'verification provenance')
    need(all(verification.get(k) == v for k, v in meta['identity'].items()), 'binary/source identity')
    for name, key in [('compile_commands.json', 'compile_commands_sha256'), ('CMakeCache.txt', 'cache_sha256')]:
        need(sha(run/name) == meta['identity'][key], 'build metadata hash')
    expected = jobs()
    need(len(meta['jobs']) == len(expected), 'job count')
    by_shape = {s: [] for s in SHAPES}
    total_raw = total_measured = 0
    input_hashes = {}
    for index, (job, (shape, replica)) in enumerate(zip(meta['jobs'], expected)):
        key = 'r%d-d%d-m%d-n%d' % (replica, *shape)
        need(job['key'] == key and tuple(job['shape']) == shape and
             job['replicate'] == replica and job['launch_index'] == index, 'schedule identity')
        folder = run/key
        for name, field in [('samples.jsonl', 'samples_sha256'), ('stderr.txt', 'stderr_sha256'), ('process.json', 'process_sha256')]:
            need(sha(folder/name) == job[field], 'raw hash: '+key+'/'+name)
        raw_text, error_text = (folder/'samples.jsonl').read_text(), (folder/'stderr.txt').read_text()
        process = json.loads((folder/'process.json').read_text())
        need(process['status'] == 'ok' and process['returncode'] == 0 and
             process['stdout'] == raw_text and process['stderr'] == error_text and
             process['command'] == job['command'], 'process evidence mismatch')
        rows = [json.loads(line) for line in raw_text.splitlines()]
        events = [json.loads(line) for line in error_text.splitlines()]
        counts = validate_process(rows, events, shape, replica)
        need(all(job[k] == v for k, v in counts.items()), 'actual counts/PID')
        hashes = tuple(rows[0][k] for k in ('query_checksum', 'database_checksum', 'checksum'))
        need(input_hashes.setdefault(shape, hashes) == hashes, 'cross-process input mismatch')
        total_raw += counts['raw']
        total_measured += counts['measured']
        by_shape[shape].append(rows)
    need(total_raw == 11550 and total_measured == 9900, 'actual totals')
    return dict(schema='strong-rvv-analysis-v1', run_manifest_sha256=sha(run/'run-manifest.json'),
                identity=meta['identity'], raw_records=total_raw, measured_records=total_measured,
                shapes=[dict(dim=s[0], nq=s[1], nb=s[2], **summarize_shape(by_shape[s])) for s in SHAPES])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=pathlib.Path)
    parser.add_argument('output', type=pathlib.Path)
    args = parser.parse_args()
    result = analyze(args.run)
    args.output.mkdir(parents=True, exist_ok=False)
    save(args.output/'summary.json', result)
    print(json.dumps(dict(status='validated', raw=result['raw_records'], measured=result['measured_records'])))


if __name__ == '__main__':
    main()
