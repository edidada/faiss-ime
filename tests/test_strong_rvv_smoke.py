#!/usr/bin/env python3
"""Native smoke: invoke real RVV/IME binaries and validate every record."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from strong_rvv_data import need, validate_process


def main():
    from process_guard import run_checked
    need(len(sys.argv) == 2, 'benchmark path required')
    for shape in ((32, 1, 32), (128, 5, 33), (768, 4, 65)):
        command = [sys.argv[1], *map(str, shape), '1', '2', '20260907', '0']
        result = run_checked(command, timeout=120)
        # Keep native raw evidence inside the verification log.
        print(json.dumps(dict(shape=shape, process=result)), flush=True)
        need(result['status'] == 'ok', 'native smoke failed')
        rows = [json.loads(line) for line in result['stdout'].splitlines()]
        boundaries = [json.loads(line) for line in result['stderr'].splitlines()]
        validate_process(rows, boundaries, shape, 0, 1, 2)
    print(json.dumps(dict(test='strong_rvv_smoke', cases=3, raw=99, failures=0)))


if __name__ == '__main__':
    main()
