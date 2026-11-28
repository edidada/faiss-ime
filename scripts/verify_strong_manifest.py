#!/usr/bin/env python3
"""Bind successful native verification logs to a clean source/build identity."""
import json
import pathlib
import subprocess
import sys

from collect_strong_rvv import save, utc
from strong_rvv_data import need, sha, validate_process

EXECUTABLES = ('bench_strong_rvv', 'test_kernel_correctness', 'test_prepared',
               'test_workspace', 'test_schedules', 'test_capability', 'test_strong_rvv')


def build_identity(build, source_commit):
    return dict(source_commit=source_commit, binary_sha256=sha(build/'bench_strong_rvv'),
                compile_commands_sha256=sha(build/'compile_commands.json'),
                cache_sha256=sha(build/'CMakeCache.txt'),
                executables={name: sha(build/name) for name in EXECUTABLES},
                objects={p.name: sha(p) for p in sorted((build/'CMakeFiles/vector_ime_kernels.dir/src').glob('*.o'))})


def check_test_commands(logs, build):
    arguments = {
        'scalar': ('test_kernel_correctness',),
        'rvv': ('test_kernel_correctness', '--backend', 'rvv'),
        'rvv-accum': ('test_kernel_correctness', '--backend', 'rvv-accum'),
        'rvv-auto': ('test_kernel_correctness', '--backend', 'rvv-auto'),
        'ime': ('test_kernel_correctness', '--backend', 'ime'),
        'prepared': ('test_prepared',), 'workspace': ('test_workspace',),
        'schedules': ('test_schedules',),
        'capability': ('test_capability', '--expect-ime-supported'),
        'strong': ('test_strong_rvv',),
        'unsupported': ('test_strong_rvv', '--expect-unsupported')}
    for name, args in arguments.items():
        result = json.loads((logs/(name+'.json')).read_text())
        need(result['command'] == [str(build/args[0]), *args[1:]], 'test command identity: '+name)
        need(result['status'] == 'ok' and result['returncode'] == 0 and result['signal'] is None,
             'native test failed: '+name)
    return tuple(arguments)


def main():
    capture = len(sys.argv) == 4 and sys.argv[1] == '--capture'
    need(len(sys.argv) == 3 or capture, 'build and log directory required')
    paths = sys.argv[2:] if capture else sys.argv[1:]
    build, logs = (pathlib.Path(p).resolve() for p in paths)
    repo = pathlib.Path(__file__).resolve().parents[1]
    git = lambda *a: subprocess.check_output(['git', '-C', str(repo), *a], text=True).strip()
    need(not git('status', '--porcelain'), 'clean source required')
    need(not (logs/'verification.json').exists(), 'verification output already exists')
    identity = build_identity(build, git('rev-parse', 'HEAD'))
    need(len(identity['objects']) == 13, 'library object coverage')
    if capture:
        need(not (logs/'verification-start.json').exists(), 'verification already started')
        save(logs/'verification-start.json', dict(identity=identity, start_utc=utc()))
        return
    start = json.loads((logs/'verification-start.json').read_text())
    need(start['identity'] == identity, 'source/build changed during verification')
    need('100% tests passed, 0 tests failed' in (logs/'ctest.log').read_text(), 'CTest evidence')
    tests = check_test_commands(logs, build)
    native = json.loads(json.loads((logs/'strong.json').read_text())['stdout'])
    need(native['cases'] == 215 and native['scores_checked'] > 0 and native['failures'] == 0,
         'strong correctness coverage')
    unsupported = json.loads(json.loads((logs/'unsupported.json').read_text())['stdout'])
    need(unsupported['expect_supported'] is False and unsupported['rejected_calls'] > 0,
         'unsupported-domain evidence')
    smoke = [json.loads(line) for line in (logs/'smoke.jsonl').read_text().splitlines()]
    need(len(smoke) == 4 and smoke[-1] == dict(test='strong_rvv_smoke', cases=3, raw=99, failures=0),
         'smoke evidence')
    for record, shape in zip(smoke[:3], ((32, 1, 32), (128, 5, 33), (768, 4, 65))):
        need(tuple(record['shape']) == shape and record['process']['status'] == 'ok', 'smoke shape')
        process = record['process']
        need(process['command'] == [str(build/'bench_strong_rvv'), *map(str, shape),
                                     '1', '2', '20260907', '0'], 'smoke command identity')
        validate_process([json.loads(line) for line in process['stdout'].splitlines()],
                         [json.loads(line) for line in process['stderr'].splitlines()], shape, 0, 1, 2)
    cache = (build/'CMakeCache.txt').read_text()
    need('VECTOR_IME_WORD_MASK:BOOL=ON' in cache and
         'CMAKE_HOME_DIRECTORY:INTERNAL='+str(repo) in cache, 'build source/guard')
    files = [name+'.json' for name in tests] + ['ctest.log', 'smoke.jsonl', 'verification-start.json'] + [
        name+'.asm' for name in ('rvv_stock', 'rvv_batch4', 'rvv_packed')]
    hashes = {name: sha(logs/name) for name in files}
    save(logs/'verification.json', dict(status='native-verified', completed_utc=utc(),
        **identity,
        compiler=subprocess.check_output(['gcc', '--version'], text=True).splitlines()[0], logs=hashes))


if __name__ == '__main__':
    main()
