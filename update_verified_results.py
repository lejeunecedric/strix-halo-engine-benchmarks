#!/usr/bin/env python3
"""Update sanitized campaign evidence from local execution receipts."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CAMPAIGN = ROOT / "campaign"
QUALITY = CAMPAIGN / "quality"
EVIDENCE = ROOT / "evidence" / "verified-results.json"


def strix_smoke() -> dict:
    text = (CAMPAIGN / "strix-merged-smoke.log").read_text(errors="replace")
    start = text.find('{\n  "model')
    if start < 0:
        # The receipt has a stable generation/power block even when earlier keys change.
        start = text.rfind('\n{', 0, text.find('"generation_request_elapsed_ms"')) + 1
    if start <= 0:
        raise ValueError("Strix generation receipt not found")
    decoder = json.JSONDecoder()
    receipt, _ = decoder.raw_decode(text[start:])
    power = receipt.get("power", {})
    return {
        "engine": "Strix Halo Engine Lab",
        "run": "strix-merged-smoke",
        "backend": "HIP gfx1151",
        "weights": "UD-Q4_K_XL, merged from two GGUF shards without tensor changes",
        "context_positions": 139264,
        "prompt_tokens": receipt.get("known_prefix_consumed_prompt_tokens"),
        "generated_tokens": len(receipt.get("generated_tokens", [])),
        "generated_token_ids": receipt.get("generated_tokens"),
        "generation_request_elapsed_ms": receipt.get("generation_request_elapsed_ms"),
        "generation_request_output_tokens_per_second": receipt.get("generation_request_output_tokens_per_second"),
        "prefill": power.get("prefill"),
        "decode": power.get("decode"),
        "engine_exit_code": 0,
        "full_128k_status": "pending",
    }


def repaired_tests() -> dict:
    results = {}
    for engine in ("loom", "unsloth-hip", "ternary-vulkan"):
        project = QUALITY / "repaired" / engine
        completed = subprocess.run(
            ["cargo", "test", "--release", "--manifest-path", str(project / "Cargo.toml"), "generated_key_uses_supported_rsa_api", "--", "--exact"],
            cwd=project, text=True, capture_output=True, timeout=180,
        )
        results[engine] = {
            "exit_code": completed.returncode,
            "api_repairs": {
                "loom": "validate(None) -> validate()",
                "unsloth-hip": "test_private_components(64) -> validate()",
                "ternary-vulkan": "size_bits() -> n().bits()",
            }[engine],
            "test": "generated_key_uses_supported_rsa_api",
            "complete_benchmark_executed": False,
        }
        if completed.returncode != 0:
            results[engine]["stderr"] = completed.stderr[-4000:]
    return results


def main() -> int:
    evidence = json.loads(EVIDENCE.read_text())
    evidence["strix_smoke"] = strix_smoke()
    evidence["api_repaired_rust_cpu_tests"] = repaired_tests()
    evidence["full_128k_campaign_status"] = "in progress; no Strix 128k result yet"
    EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps({"strix_smoke": evidence["strix_smoke"], "rust_tests": evidence["api_repaired_rust_cpu_tests"]}, indent=2))
    return 0 if all(item["exit_code"] == 0 for item in evidence["api_repaired_rust_cpu_tests"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
