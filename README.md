---
title: "Strix Halo Inference Engine Benchmarks"
---

# Strix Halo Inference Engine Benchmarks

Reproducible, serial inference benchmarks for Qwen4-35B-A3B on an AMD Ryzen AI Max+ 395 / Radeon 8060S (`gfx1151`) system with 119 GiB unified memory.

Reference engine source: [strix-halo-engine-lab](https://github.com/hyukudan/strix-halo-engine-lab), local revision `aeed68ca18aa906cbaa38cdaaacd51b7ad4a4d90`.

> **Status:** campaign in progress. The table below contains current measurements with raw local evidence. Pending or invalid runs are listed separately and are not performance results.

## Hardware and test conditions

| Item | Value |
|---|---|
| CPU / APU | AMD Ryzen AI Max+ 395 |
| GPU | AMD Radeon 8060S, `gfx1151`, 40 compute units |
| Memory | 119 GiB unified memory |
| OS | Ubuntu 26.10, kernel 7.3.0-15-generic |
| ROCm | self-contained 7.14 wheels from the local Unsloth environment |
| Common synthetic prompt | 131,072 tokens before engine-specific chat templates; 582,344 characters; 4,000 technical review notes followed by a Rust RSA task |
| Execution | one inference engine at a time |

## Measurement protocol

1. Stop Loom, Unsloth Studio, Halogen, and every other inference server.
2. Confirm that no inference process or benchmark listener remains and that the GPU is idle.
3. Start exactly one engine with the same model family and prompt. Record the actual context, prompt token count, sampling policy, and generation budget separately.
4. Record cold prompt processing, TTFT, decode throughput, generated text, finish reason, and resource use.
5. While a test runs, inspect its log and GPU activity at least every 10 minutes. A quiet interval is not automatically a failure; correlate it with process state, log progress, and GPU utilization. The harness takes samples every 600 seconds; it is not a continuous GPU trace.
6. Stop the engine and verify that it exited before starting the next one.
7. Run long-context Unsloth/Ternary jobs outside the worker cgroup memory cap when required. Preserve failed attempts as evidence, but exclude them from throughput tables.
8. Restore the production Loom service after the campaign and verify a real completion.

### Important measurement constraints

- Do not pass a large prompt through a shell command-line argument. Use each engine's file-based prompt or HTTP API.
- Verify the actual `prompt_tokens` reported by the engine. A short default prompt silently invalidates a long-context quality test.
- Require a terminal `finish_reason` and `usage` from the HTTP stream. HTTP 200, partial SSE, or content fragments alone are invalid.
- Compare engines on the same quantization where possible. Loom, ROCmFPX, Unsloth, and Strix use different weight layouts and backends.
- Record reasoning/thinking settings explicitly. Loom defaults to thinking enabled unless disabled.
- Treat output quality separately from throughput. Compilation and execution of generated Rust are required before calling a response functionally correct.

## Context windows used in this campaign

Allocated test capacity is distinct from prompt size, generation budget, and native model capacity.

| Engine/test | Configured context | Runtime/logged or declared capacity | Prompt and generation |
|---|---|---|---|
| ROCmFPX mechanical run | `--ctx 131072` | Engine log reports `ctx=131392/1048576` | `pp131072 / tg256`; no RSA generation |
| Loom | preset `vision-mtp-512k`, `execution.context_capacity=524288` | Model metadata declares `context_length=262144` and `native_context_length=1048576`; runtime allocation was not captured | 131,094 prompt tokens; HTTP `max_tokens=2048` |
| Unsloth + direct HIP | `--ctx-size 139264`, `--parallel 1` | Server context is 139,264 positions per slot | 131,095 prompt tokens; HTTP `max_tokens=4096` |
| TernaryNet Vulkan | `--ctx-size 139264`, `--parallel 1` | Server log reports `n_ctx_slot=139264` | 131,095 prompt tokens; HTTP `max_tokens=4096` |
| Strix smoke test | `--context 139264` | Model contract declares `max_context=1048576` | 32-token smoke prompt; 4 tokens generated; full 128k run pending |
| Strix 128k | `--context 139264` | Model contract declares `max_context=1048576` | Raw-ID prompt of 131,072 tokens; 256-token generation budget; run in progress |
| Halogen | Not rerun | Archived values only | Not rerun; retired by user decision |

The 139,264 allocation leaves 8,192 positions above the raw 131,072-token prompt for chat-template overhead and generation. The earlier Unsloth attempt at 131,072 was rejected because template overhead made the request exceed that context.

## Current verified results

These are measurements from the 2026-12-18 campaign with raw local evidence. They are not a normalized leaderboard: weights, backends, context settings, and generation budgets differ.

| Engine | Backend / weights | Prompt tokens | TTFT (s) | Wall (s) | Prefill (tok/s) | Decode (tok/s) | Finish |
|---|---|---:|---:|---:|---:|---:|---|
| ROCmFPX Engine | HIP / UD-Q4_K_XL | mechanical depth 131,072 | not applicable to mechanical benchmark | not applicable | **180.30** | **29.61** | engine exit 0 |
| Loom 0.3.0 | AMD / UD-Q4_K_XL | 131,094 | 35.125 | 46.165 | **3,732.18** | **105.71** | `stop` |
| Unsloth + direct HIP llama-server | HIP / UD-Q4_K_XL | 131,095 | 231.149 | 306.101 | **567.14** | **27.12** | `stop` |
| TernaryNet Vulkan | Vulkan / ternary Qwen4 | 131,095 | 1,611.636 | 1,759.502 | **81.34** | **13.99** | `stop` |

The Unsloth/HIP and Ternary Vulkan HTTP runs completed in uncapped systemd scopes. The earlier in-worker failures are retained as invalid evidence, not as throughput measurements.

### RSA Rust quality task

The task asks for a complete Rust RSA key-generation program using the `rsa` crate, Cargo dependencies, timing statistics over seven rounds, and an explanation of prime generation.

| Engine | Current assessment |
|---|---|
| Loom | **Compilation failed**: `RsaPrivateKey::validate(None)` takes no argument in `rsa 0.9.10`; execution skipped. |
| Unsloth/HIP | **Compilation failed**: `test_private_components(64)` does not exist on `RsaPrivateKey`; execution skipped. |
| TernaryNet Vulkan | **Compilation failed**: `RsaPublicKey::size_bits()` does not exist; execution skipped. |
| ROCmFPX | No valid 128k RSA generation; the mechanical run did not produce an RSA response. |
| Strix | No generated Rust response; full 128k run in progress; not tested |
| Halogen | Not rerun. |

Structural checks are not sufficient. All three original generated programs failed `cargo check --release` with `rsa 0.9.10`; none of those originals was executed. Separate API-repaired copies now pass a 512-bit CPU generate/validate test for Loom, Unsloth/HIP and Ternary Vulkan. These tests verify the corrected API calls only: the full 21-round benchmarks have not been executed and are not presented as LLM quality results.

## CPU control test

A pure CPU Rust RSA key-generation control was run separately from GPU inference. It provides a system responsiveness reference and does not measure an LLM engine. The release binary completed successfully with seven rounds per key size.

| Key size | Rounds | Mean | Median | Observed range |
|---|---:|---:|---:|---:|
| RSA-1024 | 7 | 12 ms | 11 ms | 5–21 ms |
| RSA-2048 | 7 | 113 ms | 96 ms | 28–210 ms |
| RSA-4096 | 7 | 1,275 ms | 1,303 ms | 563–2,087 ms |

Total wall time was **9.82 s**, CPU utilization **99%**, and maximum RSS **2,844 KiB**. `cargo test --release` compiled successfully but reported **0 tests defined**; the executable control, not the test harness, supplied the measurements above.

## Invalid and blocked attempts

| Attempt | Observed failure | Disposition |
|---|---|---|
| First ROCmFPX harness invocation | argparse rejected engine options | Harness argument handling fixed; later valid run used |
| Second ROCmFPX attempt | SIGTERM, empty log, GPU idle | Invalid; no metrics retained |
| Unsloth at 131,072 context | HTTP 400: 131,095 request tokens exceed 131,072 context | Invalid; context increased to 139,264 |
| Unsloth v2 / direct HIP | Incomplete SSE after prefill, missing finish reason and usage | Invalid; no throughput claimed |
| Strix smoke test, initial single-shard invocation | `exactly-one tensor requirement is missing or ambiguous`; zero tokens | Invalid invocation: first shard omitted PLE; superseded by merged-file smoke test |
| Strix merged-file smoke test | Passed: 32 prompt tokens, 4 generated tokens, exit 0 | Valid smoke test only; not a 128k performance result |
| Strix 128k merged-file test | Running with 131,072 prompt IDs and 256-token budget | No result until exit and receipt validation |
| Repaired Rust CPU API tests | One 512-bit generate/validate test passed for each repaired variant | Compilation and API smoke tests only; full 21-round benchmarks not executed |
| Halogen | Not rerun | Retired by user decision; archived values excluded |

## Strix Halo Engine Lab build

The local source was configured for HIP `gfx1151` with OpenSSL SHA-256 and the experimental Q4K A8 runtime. Unneeded DeepSeek, Qwen3.8 dense, and MiniMax families were disabled to reduce the build scope.

```bash
export ROCM_PREFIX="$HOME/unsloth-env/lib/python3.11/site-packages/_rocm_sdk_devel"
export ROCM_CORE="$HOME/unsloth-env/lib/python3.11/site-packages/_rocm_sdk_core"
export PATH="$ROCM_PREFIX/bin:$PATH"
export LD_LIBRARY_PATH="$ROCM_CORE/lib:$ROCM_PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

cmake -S . -B build -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_HIP_ARCHITECTURES=gfx1151 \
  -DCMAKE_HIP_COMPILER="$ROCM_PREFIX/bin/amdclang++" \
  -DSTRIX_ENABLE_HIP_RUNTIME=ON \
  -DSTRIX_USE_OPENSSL_SHA256=ON \
  -DSTRIX_ENABLE_EXPERIMENTAL_Q4K_A8_RUNTIME=ON \
  -DSTRIX_FAMILY_DEEPSEEK41=OFF \
  -DSTRIX_FAMILY_QWEN35=OFF \
  -DSTRIX_FAMILY_MINIMAX=OFF \
  -DSTRIX_USE_RDMA_TRANSPORT=OFF

ninja -C build strix-tokenize strix-hip-decode-token strix strix-serve
```

The build completed successfully. A smoke test using a GGUF file merged from both original shards completed successfully: 32 prompt tokens, 4 generated tokens, exit 0, with prefill and decode power receipts. This verifies model admission and basic decoding; it is not a 128k performance measurement. The 131,072-token Strix run is still in progress. Before HTTP serving, prepare the model files required by the [Qwen4 Strix guide](https://github.com/hyukudan/strix-halo-engine-lab/blob/main/docs/models/qwen4-35b-a3b.md), including the documented MTP sidecar and startup calibration IDs.

## Evidence and reporting

Each completed run should retain:

- engine version/commit and backend;
- model filename, quantization, and actual token count;
- context, prompt hash, generation budget, and thinking setting;
- pre-start process and GPU idle checks;
- timestamped log/GPU observations at 10-minute intervals;
- final metrics, output text, finish reason, and exit status;
- post-test process cleanup verification.

This repository publishes sanitized summaries and harness code only. No credentials, private model paths, API keys, prompt bodies, raw model responses, or local environment dumps should be published. Raw campaign evidence remains local under `campaign/runs/` and is excluded by `.gitignore`.
