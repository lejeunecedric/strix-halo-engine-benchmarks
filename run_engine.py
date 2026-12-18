#!/usr/bin/env python3
"""Run one inference engine at a time, with preflight and 10-minute health observations."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / 'campaign' / 'runs'
RUNS.mkdir(parents=True, exist_ok=True)
AMD_SMI = Path(os.environ.get('AMD_SMI', '/home/c/unsloth-env/bin/amd-smi'))
EXPECTED_PID_FILE = RUNS / 'active_engine.pid'


def log(message: str) -> None:
    print(f'{datetime.now(timezone.utc).isoformat()} {message}', flush=True)


def process_rows() -> list[dict]:
    # Match executable basenames, not command-line text in build scripts or shells.
    executable_names = re.compile(
        r'^(loom-serve|llama-server|llama-bench|rocmfpx-engine|strix-serve|'
        r'strix-hip-decode-token|halogen|flash_serve.*|qwen4exp|vllm|text-generation-launcher)$', re.I)
    rows = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            argv = [part.decode(errors='replace') for part in (entry / 'cmdline').read_bytes().split(b'\0') if part]
            stat = (entry / 'stat').read_text().split()
            comm = Path(entry / 'comm').read_text().strip()
        except (OSError, PermissionError):
            continue
        candidates = [Path(arg).name for arg in argv[:2]] + [comm]
        if any(executable_names.fullmatch(candidate) for candidate in candidates):
            rows.append({'pid': int(entry.name), 'state': stat[2], 'comm': comm, 'cmdline': ' '.join(argv)[:1000]})
    return rows


def gpu_sample() -> dict:
    try:
        result = subprocess.run(
            [str(AMD_SMI), 'monitor', '-u', '-t', '-p', '-v', '-q', '--json'],
            text=True, capture_output=True, timeout=30)
        return {'returncode': result.returncode, 'stdout': result.stdout[-12000:], 'stderr': result.stderr[-2000:]}
    except Exception as exc:
        return {'error': repr(exc)}


def memory_sample() -> dict:
    result = subprocess.run(['free', '-b'], text=True, capture_output=True, check=True)
    lines = result.stdout.strip().splitlines()
    values = dict(zip(lines[0].split()[1:], map(int, lines[1].split()[1:])))
    return values


def preflight(engine: str) -> dict:
    subprocess.run(['systemctl', '--user', 'stop', 'loom-qwen4.service', 'unsloth-studio.service'],
                   capture_output=True, timeout=30)
    time.sleep(2)
    rows = process_rows()
    listeners = subprocess.run(['ss', '-ltnp'], text=True, capture_output=True).stdout
    benchmark_ports = [line for line in listeners.splitlines() if re.search(
        r':(8080|8095|8731|8732|8888|9931|18080|18081|18082|18083|18084|18880)\b', line)]
    gpu = gpu_sample()
    report = {
        'engine': engine,
        'time_utc': datetime.now(timezone.utc).isoformat(),
        'inference_processes': rows,
        'benchmark_listeners': benchmark_ports,
        'gpu': gpu,
        'memory_bytes': memory_sample(),
    }
    (RUNS / f'{engine}-preflight.json').write_text(json.dumps(report, indent=2) + '\n')
    (RUNS / f'{engine}-preflight.log').write_text(json.dumps(report, indent=2) + '\n')
    if rows or benchmark_ports:
        raise RuntimeError(f'Preflight failed: processes={rows}, listeners={benchmark_ports}')
    log(f'PREFLIGHT PASS {engine}: no inference process or benchmark listener')
    return report


def observation(engine: str, run_dir: Path, process: subprocess.Popen, sequence: int) -> dict:
    gpu = gpu_sample()
    rows = process_rows()
    own_alive = process.poll() is None
    recent_log = ''
    log_path = run_dir / 'engine.log'
    if log_path.exists():
        with log_path.open('rb') as handle:
            handle.seek(max(0, log_path.stat().st_size - 12000))
            recent_log = handle.read().decode(errors='replace')
    report = {
        'sequence': sequence,
        'time_utc': datetime.now(timezone.utc).isoformat(),
        'elapsed_seconds': round(time.time() - float((run_dir / 'started_epoch').read_text()), 1),
        'process_alive': own_alive,
        'returncode': process.poll(),
        'inference_processes': rows,
        'gpu': gpu,
        'memory_bytes': memory_sample(),
        'recent_log_tail': recent_log,
    }
    with (run_dir / 'observations.jsonl').open('a') as handle:
        handle.write(json.dumps(report) + '\n')
    log(f'OBSERVATION {engine} #{sequence}: alive={own_alive}, rc={process.poll()}, '
        f'GPU={gpu.get("stdout", gpu.get("error", ""))[-500:]!r}, log_bytes={log_path.stat().st_size if log_path.exists() else 0}')
    return report


def run(engine: str, command: list[str], cwd: Path, env: dict, timeout_s: int) -> int:
    preflight(engine)
    run_dir = RUNS / engine
    run_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    (run_dir / 'started_epoch').write_text(str(started))
    (run_dir / 'command.json').write_text(json.dumps({'command': command, 'cwd': str(cwd)}, indent=2) + '\n')
    log_file = (run_dir / 'engine.log').open('wb')
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=log_file, stderr=subprocess.STDOUT,
                               start_new_session=True)
    EXPECTED_PID_FILE.write_text(str(process.pid) + '\n')
    log(f'START {engine}: pid={process.pid}, timeout={timeout_s}s')
    next_observation = started
    sequence = 0
    timed_out = False
    try:
        while True:
            now = time.time()
            if now >= next_observation:
                sequence += 1
                observation(engine, run_dir, process, sequence)
                next_observation = now + 600
            if process.poll() is not None:
                break
            if now - started > timeout_s:
                timed_out = True
                log(f'TIMEOUT {engine}: terminating process group {process.pid}')
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=10)
                break
            time.sleep(5)
    finally:
        log_file.close()
        EXPECTED_PID_FILE.unlink(missing_ok=True)
    time.sleep(3)
    survivors = process_rows()
    report = {
        'engine': engine,
        'started_epoch': started,
        'ended_epoch': time.time(),
        'returncode': process.returncode,
        'timed_out': timed_out,
        'surviving_inference_processes': survivors,
        'observations': sequence,
    }
    (run_dir / 'run_summary.json').write_text(json.dumps(report, indent=2) + '\n')
    log(f'END {engine}: rc={process.returncode}, timeout={timed_out}, observations={sequence}, survivors={survivors}')
    if survivors:
        raise RuntimeError(f'Engine children survived: {survivors}')
    return 124 if timed_out else (process.returncode or 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('engine')
    parser.add_argument('--command', required=True, nargs=argparse.REMAINDER,
                    help='Command and arguments after --command; place -- before engine options')
    parser.add_argument('--cwd', default=str(ROOT))
    parser.add_argument('--timeout', type=int, default=1800)
    parser.add_argument('--set', action='append', default=[], help='Environment KEY=VALUE')
    args = parser.parse_args()
    if args.command == '--':
        parser.error('missing command')
    env = os.environ.copy()
    for item in args.set:
        key, value = item.split('=', 1)
        env[key] = value
    return run(args.engine, args.command, Path(args.cwd), env, args.timeout)


if __name__ == '__main__':
    raise SystemExit(main())
