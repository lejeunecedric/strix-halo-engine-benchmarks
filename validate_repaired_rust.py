#!/usr/bin/env python3
"""Compile and execute API-repaired variants; never modify generated originals."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUALITY = ROOT / "campaign" / "quality"
ENGINES = {
    "loom": QUALITY / "repaired" / "loom",
    "unsloth-hip": QUALITY / "repaired" / "unsloth-hip",
    "ternary-vulkan": QUALITY / "repaired" / "ternary-vulkan",
}


def validate_output(output: str) -> dict:
    rows = []
    for line in output.splitlines():
        fields = line.split(",")
        if len(fields) >= 3 and fields[0] in {"1024", "2048", "4096"} and fields[1].isdigit():
            rows.append((int(fields[0]), fields[1]))
    expected = {(bits, str(number)) for bits in (1024, 2048, 4096) for number in range(1, 8)}
    actual = {(row[0], row[1]) for row in rows}
    return {
        "sample_rows": len(rows),
        "missing_rounds": sorted(expected - actual),
        "unexpected_rounds": sorted(actual - expected),
        "complete_21_rounds": len(rows) == 21 and actual == expected,
    }


def main() -> int:
    results = {}
    for engine, project in ENGINES.items():
        result: dict = {"project": str(project), "source_policy": "API-repaired copy; original preserved"}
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
                    "stdout": completed.stdout[-20000:],
                    "stderr": completed.stderr[-20000:],
                }
                if phase == "run" and completed.returncode == 0:
                    result[phase]["output_validation"] = validate_output(completed.stdout)
                elif phase == "run":
                    result[phase]["output_validation"] = validate_output(completed.stdout)
            except subprocess.TimeoutExpired as exc:
                result[phase] = {"timeout_seconds": timeout}
            (project / f"{phase}.json").write_text(json.dumps(result[phase], indent=2) + "\n")
        results[engine] = result
        print(engine, json.dumps({
            phase: {
                "exit_code": data.get("exit_code"),
                "skipped": data.get("skipped"),
                "output_validation": data.get("output_validation"),
            }
            for phase, data in result.items() if phase in {"check", "run"}
        }), flush=True)
    (QUALITY / "repaired-results.json").write_text(json.dumps(results, indent=2) + "\n")
    return 0 if all(
        result.get("run", {}).get("output_validation", {}).get("complete_21_rounds")
        for result in results.values()
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
