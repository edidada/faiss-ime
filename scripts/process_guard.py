#!/usr/bin/env python3
"""Run a single test child, preserving signals/exit status without core dumps.

This is a test-process boundary, not a signal recovery mechanism in the kernel
API. Production callers must maintain an A100-only affinity throughout run().
"""
import argparse
import json
import resource
import subprocess

def run_checked(command, timeout=120):
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        return {"status": "timeout", "command": command, "returncode": None,
                "signal": None, "stdout": _text(error.stdout), "stderr": _text(error.stderr)}
    except OSError as error:
        return {"status": "execution_failed", "command": command, "returncode": None,
                "signal": None, "stdout": "", "stderr": str(error)}
    return {"status": "ok" if result.returncode == 0 else "execution_failed",
            "command": command, "returncode": result.returncode,
            "signal": -result.returncode if result.returncode < 0 else None,
            "stdout": result.stdout, "stderr": result.stderr}

def _text(value):
    return value.decode(errors="replace") if isinstance(value, bytes) else value or ""

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.command:
        parser.error("a child command is required")
    result = run_checked(args.command, args.timeout)
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["status"] == "ok" else 1)
