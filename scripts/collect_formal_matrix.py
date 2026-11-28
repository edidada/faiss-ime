#!/usr/bin/env python3
"""Collect a resumable strong-RVV map or independent-process confirmation."""
import argparse
import datetime
import json
import os
import pathlib
import random
import socket
import subprocess
import time

from formal_matrix_data import load_confirm_shapes, need, protocol, timeout_for
from strong_rvv_data import METHODS, sha, validate_process


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def load_shapes(mode, path):
    registered, warmups, repetitions, replicates = protocol(mode)
    if mode == "confirm":
        need(path is not None, "confirm requires --shapes")
        payload = json.loads(path.read_text(encoding="utf-8"))
        registered = load_confirm_shapes(payload["shapes"])
    else:
        need(path is None, "--shapes is confirm-only")
    return registered, warmups, repetitions, replicates


def schedule(shapes, replicates, mode):
    jobs = []
    for replica in range(replicates):
        block = [(shape, replica) for shape in shapes]
        random.Random(20260909 + replica).shuffle(block)
        jobs.extend(block)
    return jobs


def identity(repo, build):
    git = lambda *args: subprocess.check_output(
        ["git", "-C", str(repo), *args], text=True).strip()
    binary = build.resolve() / "bench_strong_rvv"
    return dict(
        source_commit=git("rev-parse", "HEAD"),
        binary_sha256=sha(binary),
        compile_commands_sha256=sha(build / "compile_commands.json"),
        cache_sha256=sha(build / "CMakeCache.txt"),
    )


def validate_verification(path, expected):
    value = json.loads(path.read_text(encoding="utf-8"))
    need(value["status"] == "native-verified", "native verification status")
    need(all(value.get(key) == item for key, item in expected.items()),
         "native verification identity")


def job_key(shape, replica):
    return "r%d-d%d-m%d-n%d" % (replica, *shape)


def validate_existing(target, shape, replica, warmups, repetitions):
    rows = [json.loads(line) for line in (target / "samples.jsonl").read_text().splitlines()]
    events = [json.loads(line) for line in (target / "stderr.txt").read_text().splitlines()]
    result = json.loads((target / "process.json").read_text())
    need(result["status"] == "ok", "existing job failed")
    counts = validate_process(rows, events, shape, replica, warmups, repetitions)
    need(sha(target / "samples.jsonl") == sha_bytes(result["stdout"]), "existing stdout hash")
    need(sha(target / "stderr.txt") == sha_bytes(result["stderr"]), "existing stderr hash")
    return dict(**counts, samples_sha256=sha(target / "samples.jsonl"),
                stderr_sha256=sha(target / "stderr.txt"),
                process_sha256=sha(target / "process.json"), resumed=True)


def sha_bytes(value):
    import hashlib
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def store(target, result, shape, replica, warmups, repetitions):
    target.mkdir(parents=True, exist_ok=False)
    save(target / "process.json", result)
    (target / "samples.jsonl").write_text(result["stdout"], encoding="utf-8")
    (target / "stderr.txt").write_text(result["stderr"], encoding="utf-8")
    need(result["status"] == "ok", "child failed: " + result["status"])
    rows = [json.loads(line) for line in result["stdout"].splitlines()]
    events = [json.loads(line) for line in result["stderr"].splitlines()]
    counts = validate_process(rows, events, shape, replica, warmups, repetitions)
    return dict(**counts, samples_sha256=sha(target / "samples.jsonl"),
                stderr_sha256=sha(target / "stderr.txt"),
                process_sha256=sha(target / "process.json"), resumed=False)


def main():
    from process_guard import run_checked

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("budget", "map", "confirm"), required=True)
    parser.add_argument("--build", type=pathlib.Path, required=True)
    parser.add_argument("--verification", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--shapes", type=pathlib.Path)
    args = parser.parse_args()

    need(os.sched_getaffinity(0) == {8}, "collector requires AllowedCPUs=8")
    repo = pathlib.Path(__file__).resolve().parents[1]
    git = lambda *values: subprocess.check_output(
        ["git", "-C", str(repo), *values], text=True).strip()
    need(not git("status", "--porcelain"), "clean source required")
    shapes, warmups, repetitions, replicates = load_shapes(args.mode, args.shapes)
    expected_identity = identity(repo, args.build)
    validate_verification(args.verification, expected_identity)
    binary = args.build.resolve() / "bench_strong_rvv"

    meta = dict(schema="strong-rvv-formal-matrix-v1", mode=args.mode,
                start_utc=utc(), hostname=socket.gethostname(), identity=expected_identity,
                verification_sha256=sha(args.verification), shapes=shapes,
                methods=METHODS, warmups=warmups, repetitions=repetitions,
                process_replicates=replicates, guard_mode="word",
                process_is_independent_unit=(args.mode == "confirm"),
                map_is_descriptive_only=(args.mode == "map"),
                schedule_seed=20260909)
    args.output.mkdir(parents=True, exist_ok=True)
    start_manifest = args.output / "start-manifest.json"
    if start_manifest.exists():
        existing = json.loads(start_manifest.read_text(encoding="utf-8"))
        for key in ("schema", "mode", "hostname", "identity", "verification_sha256",
                    "shapes", "methods", "warmups", "repetitions", "process_replicates"):
            need(existing[key] == meta[key], "resume manifest mismatch: " + key)
        meta = existing
    else:
        save(start_manifest, meta)
        (args.output / "verification.json").write_bytes(args.verification.read_bytes())
        for name in ("compile_commands.json", "CMakeCache.txt"):
            (args.output / name).write_bytes((args.build / name).read_bytes())

    jobs = schedule(shapes, replicates, args.mode)
    completed = []
    started = time.monotonic()
    try:
        for index, (shape, replica) in enumerate(jobs):
            key = job_key(shape, replica)
            target = args.output / key
            if target.exists():
                counts = validate_existing(target, shape, replica, warmups, repetitions)
            else:
                command = [str(binary), *map(str, shape), str(warmups), str(repetitions),
                           str(20260907 + replica * 101), str(replica)]
                result = run_checked(command, timeout=timeout_for(shape, args.mode))
                counts = store(target, result, shape, replica, warmups, repetitions)
            need(all(job["pid"] != counts["pid"] for job in completed
                     if tuple(job["shape"]) == tuple(shape)), "reused PID within shape cohort")
            completed.append(dict(key=key, shape=shape, replicate=replica,
                                  launch_index=index, timeout_seconds=timeout_for(shape, args.mode),
                                  **counts))
            save(args.output / "progress.json", completed)
            print(json.dumps(dict(completed=len(completed), total=len(jobs), key=key,
                                  resumed=counts["resumed"],
                                  wall_seconds=time.monotonic() - started)), flush=True)
        need(not git("status", "--porcelain") and
             git("rev-parse", "HEAD") == expected_identity["source_commit"],
             "source changed during measurement")
        need(identity(repo, args.build) == expected_identity, "build changed")
        raw = sum(job["raw"] for job in completed)
        measured = sum(job["measured"] for job in completed)
        need(raw == len(jobs) * len(METHODS) * (warmups + repetitions), "raw total")
        need(measured == len(jobs) * len(METHODS) * repetitions, "measured total")
        meta.update(status="validated", end_utc=utc(), jobs=completed,
                    raw_records=raw, measured_records=measured,
                    wall_seconds=time.monotonic() - started)
        save(args.output / "run-manifest.json", meta)
    except Exception as error:
        save(args.output / "failure.json", dict(error=str(error), completed=len(completed),
                                                 end_utc=utc()))
        raise


if __name__ == "__main__":
    main()
