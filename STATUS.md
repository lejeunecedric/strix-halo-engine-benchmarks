# Campaign status

Only measurements with raw output in `campaign/runs/` are current results. Archived values are references, not evidence for this rerun. Invalid attempts are excluded from the throughput table.

## Context windows used in this campaign

Allocated test capacity is distinct from prompt size, generation budget, and native model capacity. Loom's native metadata declares 262,144 default and 1,048,576 native positions; its tested `vision-mtp-512k` preset configures `context_capacity: 524288`. The actual runtime allocation was not captured.

| Engine | Allocated context in the executed test | Actual prompt tokens | Generation budget / note |
|---|---:|---:|---|
| ROCmFPX | 131,072 requested; engine log reports ctx=131,392 | mechanical depth 131,072 | Mechanical prefill/decode benchmark; no RSA generation |
| Loom | **524,288 configured** via `vision-mtp-512k` `context_capacity` | 131,094 | Preset `max_tokens: 65,536`; HTTP request used 2,048 |
| Unsloth + direct HIP | 139,264 per slot | 131,095 | HTTP request used 4,096; uncapped systemd scope |
| TernaryNet Vulkan | 139,264 per slot | 131,095 | HTTP request used 4,096; uncapped systemd scope |
| Strix | 139,264 requested for smoke test | no valid decode | Failed before decode; no measurement |

The 139,264 allocation leaves 8,192 positions above the raw 131,072-token prompt, allowing for chat-template overhead and generation. The earlier Unsloth attempt at 131,072 was rejected because template overhead made the request exceed that context.

## Verified measurements

| Engine | 128k mechanical benchmark | RSA Rust quality task | Current status / evidence |
|---|---|---|---|
| ROCmFPX Engine | **180.30 prefill / 29.61 decode tok/s** at mechanical depth 131,072 | Pending valid rerun | `rocmfpx-128k-mechanical-v2`; exit 0, no surviving processes |
| Loom 0.3.0 | **3,732.18 prefill / 105.71 decode tok/s**; TTFT 35.125 s; wall 46.165 s; 131,094 prompt tokens | **Compilation failed**: `validate(None)` has the wrong arity; not executed | `loom-128k-rsa.json` and `.txt`; `campaign/quality/results.json`; server exit 0 |
| Unsloth + direct HIP | **567.14 prefill / 27.12 decode tok/s**; TTFT 231.149 s; wall 306.101 s; 131,095 prompt tokens | **Compilation failed**: nonexistent `test_private_components(64)`; not executed | `unsloth-hip-scoped-128k-rsa.json` and `.txt`; previous incomplete runs invalid |
| Halogen | Not rerun; retired by user decision | Not rerun | Archived values are not current-campaign results |
| TernaryNet Vulkan | **81.34 prefill / 13.99 decode tok/s**; TTFT 1,611.636 s; wall 1,759.502 s; 131,095 prompt tokens; 2,069 completion tokens | **Compilation failed**: nonexistent `size_bits()`; not executed | `ternary-vulkan-128k-rsa.json` and `.txt`; server stopped after measurement |
| Strix Halo Engine Lab | Smoke test passed: 32 prompt tokens, 4 generated tokens, exit 0. Full 128k run is in progress; no 128k throughput claimed | Not tested; no Strix Rust response | `strix-merged-smoke`; two GGUF shards merged without tensor changes |

## CPU control

The release Rust RSA control ran successfully with 7 rounds per key size: RSA-1024 mean 12 ms / median 11 ms; RSA-2048 mean 113 ms / median 96 ms; RSA-4096 mean 1,275 ms / median 1,303 ms. Total wall time 9.82 s, CPU 99%, maximum RSS 2,844 KiB. This does not validate LLM-generated Rust. All three original generated programs failed `cargo check --release` with `rsa 0.9.10`. Separate API-repaired copies pass a 512-bit CPU generate/validate test; their full 21-round benchmarks have not been executed.

## Invalid attempts

The earlier Unsloth 131,072-context request was rejected with HTTP 400. Unsloth v2 and direct-HIP attempts produced incomplete SSE streams without `finish_reason` or usage. The first ROCmFPX harness invocation had an argparse error, and the second was manually stopped with an empty log. None of these attempts is a valid performance result.

Raw prompts, raw responses, and detailed GPU/process dumps remain local and are not published to GitHub.
