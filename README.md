---
title: "Strix Halo Inference Engine Benchmarks"
---

# Strix Halo Inference Engine Benchmarks

Reproducible, serial inference benchmarks for Qwen4-35B-A3B on an AMD Ryzen AI Max+ 395 / Radeon 8060S (`gfx1151`) system with 119 GiB unified memory.

Reference engine source: [strix-halo-engine-lab](https://github.com/hyukudan/strix-halo-engine-lab), local revision `aeed68ca18aa906cbaa38cdaaacd51b7ad4a4d90`.

> **Status:** campaign in progress. Values marked **pending** have not been measured in the current campaign and must not be treated as results.

## Hardware and test conditions

| Item | Value |
|---|---|
| CPU / APU | AMD Ryzen AI Max+ 395 |
| GPU | AMD Radeon 8060S, `gfx1151`, 40 compute units |
| Memory | 119 GiB unified memory |
| OS | Ubuntu 26.10, kernel 7.3.0-15-generic |
| ROCm | self-contained 7.14 wheels from the local Unsloth environment |
| Context under test | 131,072 tokens |
| Execution | one inference engine at a time |

## Measurement protocol

1. Stop Loom, Unsloth Studio, Halogen, and every other inference server.
2. Confirm that no inference process or benchmark listener remains and that the GPU is idle.
3. Start exactly one engine with the same model family, context, prompt, sampling policy, and generation budget.
4. Record cold prompt processing, TTFT, decode throughput, generated text, finish reason, and resource use.
5. While a test runs, inspect its log and GPU activity at least every 10 minutes. A quiet interval is not automatically a failure; correlate it with process state, log progress, and GPU utilization.
6. Stop the engine and verify that it exited before starting the next one.
7. Restore the production Loom service and verify a real completion after the campaign.

### Important measurement constraints

- Do not pass a large prompt through a shell command-line argument: the kernel argument-size limit can truncate or reject it. Use each engine's file-based prompt or HTTP API.
- Verify the actual `prompt_tokens` reported by the engine. A short default prompt silently invalidates a long-context quality test.
- Run long-context jobs outside a 4 GiB worker cgroup. The earlier Ternary 128k OOM was caused by the harness cgroup, not by the machine's memory limit.
- Compare engines on the same quantization where possible. Loom, ROCmFPX, Unsloth, and Strix use different weight layouts; Strix requires its documented Q4_K asset rather than automatically accepting Loom's UD-Q4_K_XL files.
- Record reasoning/thinking settings explicitly. Loom defaults to thinking enabled unless disabled.
- Treat output quality separately from throughput. Check compilation, task completion, looping, truncation, and marker recall.

## Current verified results

These are archived measurements from the 2026-12-18 campaign. They are not a substitute for the pending rerun.

### Mechanical 128k prefill/decode benchmark

| Engine | Weights | Prefill | Decode | Status / evidence |
|---|---|---:|---:|---|
| ROCmFPX Engine | UD-Q4_K_XL | 176.64 tok/s | 29.47 tok/s | Verified; TTFT 742.045 s, load 7.060 s |
| Loom 0.3.0 | UD-Q4_K_XL | 3,998 tok/s | 216.6 tok/s short-context reference | Archived result; rerun pending |
| Halogen | HT4 4-bit | 3,536 tok/s | 157.4 tok/s short-context reference | Archived result; service currently failed/retired |
| Unsloth + TernaryNet shim | UD-Q4_K_XL | 509.3 tok/s | 19.1 tok/s | Archived result; rerun pending |
| TernaryNet Vulkan | ternary 2.10 bpw | pending | pending | Previous 128k run stopped before measurement |
| Strix Halo Engine Lab | Q4_K required | pending | pending | Built locally; model asset preparation required |

### Short-context reference measurements

| Engine | Backend | Prefill pp512 | Decode tg128 / generation |
|---|---|---:|---:|
| ROCmFPX Engine | HIP | 415.7 tok/s | 49.8 tok/s |
| Unsloth + shim | HIP llama-server | 162.9 tok/s at 74 prompt tokens | 48.5–48.9 tok/s |
| TernaryNet | Vulkan/RADV | 73.3 tok/s | 15.6 tok/s |
| TernaryNet | HIP | hang | no valid result |

## RSA Rust quality task

The intended task asks for a complete Rust RSA key-generation program using `rsa` crate v0.9, Cargo dependencies, timing statistics over seven rounds, and a brief explanation of prime generation.

| Engine | Archived assessment | Current status |
|---|---|---|
| Loom | Complete Cargo.toml, program, and explanation | Rerun pending |
| Halogen | Correct but truncated at 512 tokens | Rerun pending |
| ROCmFPX Engine | Loop failure in archived result; earlier 17-token attempt invalid | Rerun pending |
| Unsloth | Complete program and normal finish | Rerun pending |
| TernaryNet | No valid 128k result | Pending |
| Strix Halo Engine Lab | Not yet tested | Pending |

**Do not use the archived ROCmFPX RSA result as a clean quality comparison.** A subsequent diagnostic showed that an attempted file-based invocation had received only 17 prompt tokens and produced the engine's default GPU-cache answer. The later TSV-based attempt must be checked for actual prompt token count and output before drawing a quality conclusion.

## CPU control test

A pure CPU Rust RSA key-generation control was run separately from GPU inference. It provides a system responsiveness reference and does not measure an LLM engine.

| Key size | Median | Observed range |
|---|---:|---:|
| RSA-1024 | 12 ms | 6–29 ms |
| RSA-2048 | 86–134 ms | 36–238 ms |
| RSA-4096 | 1.0–1.8 s | 509 ms–4.8 s |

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

Before inference, prepare the model files required by the [Qwen4 Strix guide](https://github.com/hyukudan/strix-halo-engine-lab/blob/main/docs/models/qwen4-35b-a3b.md). HTTP serving additionally requires the pinned 1207 MTP sidecar and startup calibration IDs.

## Evidence and reporting

Each completed run should retain:

- engine version/commit and backend;
- model filename, quantization, and actual token count;
- context, prompt hash, generation budget, and thinking setting;
- pre-start process and GPU idle checks;
- timestamped log/GPU observations at 10-minute intervals;
- final metrics, output text, finish reason, and exit status;
- post-test process cleanup verification.

No credentials, private model paths, API keys, or local environment dumps should be published.
