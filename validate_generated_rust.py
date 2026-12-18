#!/usr/bin/env python3
"""Extract and validate the saved LLM-generated Rust RSA programs without editing them."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "campaign" / "runs"
QUALITY = ROOT / "campaign" / "quality"
ENGINES = {
    "loom": "loom-128k-rsa.txt",
    "unsloth-hip": "unsloth-hip-scoped-128k-rsa.txt",
    "ternary-vulkan": "ternary-vulkan-128k-rsa.txt",
}


def extract(text: str, language: str) -> str:
    match = re.search(rf"```{language}\s*\n(.*?)```", text, re.DOTALL)
    if not match:
        raise ValueError(f"missing {language} code block")
    return match.group(1)


def validate_output(output: str) -> dict:
    rows = []
    for line in output.splitlines():
        if not line or line.startswith("key_bits,"):
            continue
        fields = line.split(",")
        if len(fields) >= 3 and fields[0] in {"1024", "2048", "4096"}:
            rows.append((int(fields[0]), fields[1]))
    samples = [row for row in rows if row[1].isdigit()]
    expected = {(bits, str(round_number)) for bits in (1024, 2048, 4096) for round_number in range(1, 8)}
    actual = {(row[0], row[1]) for row in samples}
    return {
        "data_rows": len(rows),
        "sample_rows": len(samples),
        "missing_rounds": sorted(expected - actual),
        "unexpected_rounds": sorted(actual - expected),
        "complete_21_rounds": len(samples) == 21 and actual == expected,
    }


def main() -> int:
    QUALITY.mkdir(parents=True, exist_ok=True)
    results = {}
    for engine, filename in ENGINES.items():
        source = (RUNS / filename).read_text()
        project = QUALITY / engine
        (project / "src").mkdir(parents=True, exist_ok=True)
        (project / "Cargo.toml").write_text(extract(source, "toml"))
        (project / "src" / "main.rs").write_text(extract(source, "rust"))
        result = {"source": filename, "project": str(project)}
        for phase, command, timeout in (
            ("check", ["cargo", "check", "--release"], 180),
            ("run", ["cargo", "run", "--release"], 600),
        ):
            if phase == "run" and result.get("check", {}).get("exit_code") != 0:
                result[phase] = {"skipped": "compilation failed"}
                continue
            try:
                completed = subprocess.run(command, cwd=project, text=True, capture_output=True, timeout=timeout)
                result[phase] = {
                    "exit_code": completed.returncode,
                    "stdout": completed.stdout[-12000:],
                    "stderr": completed.stderr[-12000:],
                }
                if phase == "run" and completed.returncode == 0:
                    result[phase]["output_validation"] = validate_output(completed.stdout)
            except subprocess.TimeoutExpired as exc:
                result[phase] = {"timeout_seconds": timeout, "stdout": (exc.stdout or b"").decode()[-12000:] if isinstance(exc.stdout, bytes) else (exc.stdout or "")[-12000:], "stderr": (exc.stderr or b"").decode()[-12000:] if isinstance(exc.stderr, bytes) else (exc.stderr or "")[-12000:]}
        results[engine] = result
        print(engine, json.dumps({phase: {key: value for key, value in data.items() if key not in {"stdout", "stderr"}} for phase, data in result.items() if phase in {"check", "run"}}, indent=2), flush=True)
    (QUALITY / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
