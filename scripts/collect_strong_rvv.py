#!/usr/bin/env python3
"""Collect a frozen K3 pilot only after native verification."""
import argparse
import datetime
import json
import os
import pathlib
import random
import socket
import subprocess
import time

from strong_rvv_data import SHAPES, need, sha, validate_process


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def jobs():
    schedule = []
    for replica in range(5):
        block = [(shape, replica) for shape in SHAPES]
        random.Random(20260907+replica).shuffle(block)
        schedule.extend(block)
    return schedule


def store_process(target, result, shape, replica):
    target.mkdir(parents=True, exist_ok=False)
    save(target/'process.json', result)
    (target/'samples.jsonl').write_text(result['stdout'], encoding='utf-8')
    (target/'stderr.txt').write_text(result['stderr'], encoding='utf-8')
    need(result['status'] == 'ok', 'child failed: '+result['status'])
    rows = [json.loads(line) for line in result['stdout'].splitlines()]
    events = [json.loads(line) for line in result['stderr'].splitlines()]
    counts = validate_process(rows, events, shape, replica)
    return dict(**counts, samples_sha256=sha(target/'samples.jsonl'),
                stderr_sha256=sha(target/'stderr.txt'), process_sha256=sha(target/'process.json'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=pathlib.Path, required=True)
    parser.add_argument('--verification', type=pathlib.Path, required=True)
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    from process_guard import run_checked
    need(os.sched_getaffinity(0) == {8}, 'collector requires AllowedCPUs=8')
    repo = pathlib.Path(__file__).resolve().parents[1]
    git = lambda *a: subprocess.check_output(['git', '-C', str(repo), *a], text=True).strip()
    need(not git('status', '--porcelain'), 'clean source required')
    binary = args.build.resolve()/'bench_strong_rvv'
    verification = json.loads(args.verification.read_text())
    identity = dict(source_commit=git('rev-parse', 'HEAD'), binary_sha256=sha(binary),
                    compile_commands_sha256=sha(args.build/'compile_commands.json'),
                    cache_sha256=sha(args.build/'CMakeCache.txt'))
    need(verification['status'] == 'native-verified' and
         all(verification.get(k) == v for k, v in identity.items()), 'native verification mismatch')
    args.output.mkdir(parents=True, exist_ok=False)
    meta = dict(schema='strong-rvv-run-v1', start_utc=utc(), hostname=socket.gethostname(),
                identity=identity, verification_sha256=sha(args.verification),
                warmups=5, repetitions=30, process_replicates=5, guard_mode='word')
    save(args.output/'start-manifest.json', meta)
    (args.output/'verification.json').write_bytes(args.verification.read_bytes())
    for name in ('compile_commands.json', 'CMakeCache.txt'):
        (args.output/name).write_bytes((args.build/name).read_bytes())
    for name in ('cpuinfo', 'meminfo', 'version'):
        (args.output/('proc-'+name+'.txt')).write_bytes(pathlib.Path('/proc', name).read_bytes())
    started = time.monotonic()
    complete = []
    try:
        for index, (shape, replica) in enumerate(jobs()):
            key = 'r%d-d%d-m%d-n%d' % (replica, *shape)
            command = [str(binary), *map(str, shape), '5', '30', str(20260907+replica*101), str(replica)]
            launched = utc()
            result = run_checked(command, timeout=600)
            counts = store_process(args.output/key, result, shape, replica)
            need(all(j['pid'] != counts['pid'] for j in complete if tuple(j['shape']) == shape),
                 'reused PID within shape cohort')
            complete.append(dict(key=key, shape=shape, replicate=replica, launch_index=index,
                                 launch_utc=launched, command=command, **counts))
            save(args.output/'progress.json', complete)
            print(json.dumps(dict(completed=len(complete), total=30, key=key,
                                  wall_seconds=time.monotonic()-started)), flush=True)
        need(not git('status', '--porcelain') and git('rev-parse', 'HEAD') == identity['source_commit'],
             'source changed during measurement')
        need(sha(binary) == identity['binary_sha256'] and
             sha(args.build/'compile_commands.json') == identity['compile_commands_sha256'] and
             sha(args.build/'CMakeCache.txt') == identity['cache_sha256'], 'build changed')
        raw, measured = sum(j['raw'] for j in complete), sum(j['measured'] for j in complete)
        need(raw == 11550 and measured == 9900, 'cohort totals')
        meta.update(status='validated', end_utc=utc(), jobs=complete,
                    raw_records=raw, measured_records=measured, wall_seconds=time.monotonic()-started)
        save(args.output/'run-manifest.json', meta)
    except Exception as error:
        save(args.output/'failure.json', dict(error=str(error), completed=len(complete), end_utc=utc()))
        raise


if __name__ == '__main__':
    main()
