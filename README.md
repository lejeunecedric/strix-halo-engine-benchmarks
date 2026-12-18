---
title: "Strix Halo Inference Engine Benchmarks"
---

# Strix Halo Inference Engine Benchmarks

Reproducible, serial inference benchmarks for Qwen4-35B-A3B on an AMD Ryzen AI Max+ 395 / Radeon 8060S (`gfx1151`) system with 119 GiB unified memory.

Reference engine source: [strix-halo-engine-lab](https://github.com/hyukudan/strix-halo-engine-lab), local revision `aeed68ca18aa906cbaa38cdaaacd51b7ad4a4d90`.

> **Status:** the 2026-12-18 MTP A/B campaign has verified results for Loom, ROCmFPX, Strix, and the Halogen MTP-on arm. The Halogen MTP-off attempt failed before the HTTP request and has no performance measurement. Invalid cached runs and incomplete attempts are excluded. Historical non-`medium` measurements are kept separately and are not presented as `medium` results.

## Hardware and test conditions

| Item | Value |
|---|---|
| CPU / APU | AMD Ryzen AI Max+ 395 |
| GPU | AMD Radeon 8060S, `gfx1151`, 40 compute units |
| Memory | 119 GiB unified memory |
| OS | Ubuntu 26.10, kernel 7.3.0-15-generic |
| ROCm | self-contained 7.14 wheels from the local Unsloth environment |
| Common raw prompt | 131,072 tokens before chat templates; 582,344 characters; 4,000 technical review notes followed by a Rust RSA task |
| Common allocated context | **139,264 positions** |
| Execution | one inference engine at a time |
| MTP A/B output budget | 256 tokens |
| Thinking setting for the MTP A/B campaign | `medium` |

## Measurement protocol

1. Stop Loom, Unsloth Studio, Halogen, and every other inference server.
2. Confirm that no inference process or benchmark listener remains and that the GPU is idle.
3. Start exactly one engine with the same model family, prompt, context, and generation budget. Record the actual context and prompt token count separately.
4. Record cold prompt processing, TTFT, decode throughput, generated output, finish reason, and resource use.
5. While a test runs, inspect its log and GPU activity at least every 10 minutes. Correlate quiet intervals with process state, log progress, and GPU utilization. The harness takes samples every 600 seconds; it is not a continuous GPU trace.
6. Stop the engine and verify that it exited before starting the next one.
7. Require a terminal `finish_reason` and `usage` from each HTTP stream. HTTP 200, partial SSE, or content fragments alone are invalid.
8. For cold-cache A/B comparisons, require `cached_tokens=0`. A warm run is retained as evidence but excluded from the comparison.
9. Restore the production Loom service after the campaign and verify a real completion.

### MTP and thinking are separate dimensions

- **MTP** is speculative Multi-Token Prediction during decoding.
- **Thinking / reasoning effort** is the chat-template reasoning mode. `medium` does not mean MTP is enabled.
- Loom requests used `drafter: "mtp"` or `drafter: "off"` with `reasoning_effort: "medium"`.
- Halogen 0.23.5 used the same custom `medium` Jinja template. The MTP-on request used `drafter: "mtp"`; the MTP-off attempt requested `drafter: "serial"` but the CLI rejected that value before sending the request, so no Halogen-off measurement is claimed.
- ROCmFPX server commands used `--spec mtp-greedy --draft-len 5` or `--spec none`, with the same custom `medium` Jinja template.
- Strix CLI arms used the same rendered `medium` token IDs, with and without `--no-mtp`.

## Verified MTP A/B results

These are single-run measurements from the 2026-12-18 campaign, not a normalized leaderboard. Backends and weight layouts differ between engines. The Loom, ROCmFPX, and Halogen MTP-on rows used a 139,264-position context, 256 completion tokens, `medium` thinking, and `cached_tokens=0`. Halogen has no MTP-off row because that attempt failed before the HTTP request.

| Engine | Interface | MTP | Prompt tokens | Cached tokens | TTFT (s) | Wall (s) | Prefill (tok/s) | Decode (tok/s) | Finish |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| Loom | HTTP | on | 131,093 | 0 | 32.305 | 34.739 | 4,058.03 | **105.15** | `length` |
| Loom | HTTP | off | 131,093 | 0 | 33.266 | 37.671 | 3,940.80 | **58.12** | `length` |
| ROCmFPX | HTTP | on | 131,094 | 0 | 707.755 | 718.650 | 185.23 | **23.50** | `length` |
| ROCmFPX | HTTP | off | 131,094 | 0 | 707.279 | 716.056 | 185.35 | **29.16** | `length` |
| Halogen 0.23.5 | HTTP | on | 131,094 | 0 | 35.438 | 37.608 | 3,699.30 | **117.94** | `length` |

The Loom, ROCmFPX, and Halogen MTP-on client measurements are reported above. Halogen's engine timings independently reported 3,712.68 prefill tok/s and 118.349 predicted tok/s; the table retains the client's calculated values.

For Loom, the measured decode ratio `on/off` is **1.81×**. For ROCmFPX, it is **0.81×**: in this run, MTP was slower than the non-speculative configuration. These ratios describe these runs only; they are not universal engine claims.

The Halogen MTP-on run reported **47 speculation rounds**, **240 drafted tokens**, and **185 accepted draft tokens**. Its engine timing counters are retained in `evidence/verified-results.json`. These counters are evidence that speculative decoding ran; no Halogen-off decode ratio is calculated because that arm did not run.

A separate Loom run with `cached_tokens=114,688` produced a very short TTFT and is **excluded** from the cold-cache comparison. An earlier Loom MTP-on run with zero cached tokens measured 105.02 tok/s decode; it is retained as a separate server run, not silently merged with the cold pair above.

### Strix CLI pair

Strix used the same 131,094-token rendered `medium` input IDs for both arms. Both runs produced exactly the same 256 generated token IDs (SHA-256 of the serialized ID sequence: `6c2be8018ee578c71e9379c487d98b2e08af8c12f636fba299c878dfc59f3c8f`). The engine reported 255 generation calls for the non-MTP arm and 255 consumed generation input rows for the MTP arm.

| Strix arm | Prompt tokens | Generated tokens | Prefill (tok/s) | Decode / MTP generation (tok/s) | Process wall (s) | MTP evidence |
|---|---:|---:|---:|---:|---:|---|
| MTP off | 131,094 | 256 | 585.36 | 26.46 | 233.591 | `--no-mtp` |
| MTP on | 131,094 | 256 | 569.87 | 32.95 | 253.243 | 91 cycles; 270 proposed candidates; 164 accepted (60.74%); 49/81 target windows accepted |

The Strix decode ratio is **1.25×** on this pair, while its prefill was about **2.7% slower** with MTP enabled. The MTP timing field is host-completed generation wall time, not a GPU-kernel-only measurement. Both processes exited with code 0 and no surviving inference processes.

The earlier Strix HTTP `off` attempt did not produce a final result and is not used in this table. No Strix HTTP `off` measurement is claimed.

## Historical measurements with different settings

These runs used different reasoning settings, output budgets, or interfaces. They are reference measurements, not part of the `medium` MTP A/B table.

| Engine/test | Context | Prompt / completion tokens | TTFT (s) | Wall (s) | Prefill (tok/s) | Decode (tok/s) | Settings / finish |
|---|---:|---:|---:|---:|---:|---:|---|
| ROCmFPX mechanical run | 131,392 logged | mechanical depth 131,072 / 256 | n/a | n/a | 180.30 | 29.61 | mechanical benchmark; engine exit 0 |
| Loom | 524,288 configured | 131,094 / 1,167 | 35.125 | 46.165 | 3,732.18 | 105.71 | thinking off; `stop` |
| Loom `medium` | 139,264 configured | 131,093 / 4,096 | 30.139 | 66.834 | 4,349.67 | 111.62 | `medium`; `length` |
| Unsloth + direct HIP | 139,264 per slot | 131,095 / 2,033 | 231.149 | 306.101 | 567.14 | 27.12 | thinking off; `stop` |
| TernaryNet Vulkan | 139,264 per slot | 131,095 / 2,069 | 1,611.636 | 1,759.502 | 81.34 | 13.99 | thinking off; `stop` |

The 139,264-position allocation leaves 8,192 positions above the raw 131,072-token prompt for chat-template overhead and generation. An earlier Unsloth attempt at 131,072 was rejected because template overhead made the request exceed that context.

## RSA Rust quality task

The task asks for a complete Rust RSA key-generation program using the `rsa` crate, Cargo dependencies, timing statistics over seven rounds, and an explanation of prime generation.

| Engine | Original generated program | API-repaired copy |
|---|---|---|
| Loom | `cargo check --release` failed: `RsaPrivateKey::validate(None)` has the wrong arity; execution skipped | compiled and ran; **21/21 rounds validated** |
| Unsloth/HIP | `cargo check --release` failed: `test_private_components(64)` does not exist; execution skipped | compiled and ran; **21/21 rounds validated** |
| TernaryNet Vulkan | `cargo check --release` failed: `RsaPublicKey::size_bits()` does not exist; execution skipped | compiled and ran; **21/21 rounds validated** |
| ROCmFPX | No valid 128k RSA generation in the retained run | not applicable |
| Strix | The CLI A/B pair produced identical generated IDs, but no RSA source-quality validation was performed | not applicable |
| Halogen | MTP-on generated 256 tokens; no RSA source-quality validation was performed | not applicable |
| Halogen MTP-off | Request not sent; CLI rejected `serial` before measurement | not applicable |

The repaired copies are CPU control tests of the generated RSA programs after API corrections. They do **not** prove that the original generated responses were correct, and they are not GPU inference throughput results. The original programs remain unchanged and their compilation failures are preserved as evidence.

## CPU control test

A pure CPU Rust RSA key-generation control was run separately from GPU inference. It provides a system responsiveness reference and does not measure an LLM engine.

| Key size | Rounds | Mean | Median | Observed range |
|---|---:|---:|---:|---:|
| RSA-1024 | 7 | 12 ms | 11 ms | 5–21 ms |
| RSA-2048 | 7 | 113 ms | 96 ms | 28–210 ms |
| RSA-4096 | 7 | 1,275 ms | 1,303 ms | 563–2,087 ms |

Total wall time was **9.82 s**, CPU utilization **99%**, and maximum RSS **2,844 KiB**. The executable control, not a Rust test harness, supplied these measurements.

## Invalid and blocked attempts

| Attempt | Observed failure | Disposition |
|---|---|---|
| First ROCmFPX harness invocation | argparse rejected engine options | Harness argument handling fixed; later valid run used |
| Second ROCmFPX attempt | SIGTERM, empty log, GPU idle | Invalid; no metrics retained |
| Unsloth at 131,072 context | HTTP 400: 131,095 request tokens exceed 131,072 context | Invalid; context increased to 139,264 |
| Unsloth v2 / direct HIP | Incomplete SSE after prefill, missing finish reason and usage | Invalid; no throughput claimed |
| Loom warm MTP-off run | 114,688 cached tokens; short TTFT | Excluded from cold-cache A/B comparison |
| Strix HTTP `off` v1/v2 | Server route/admission rejected the requested configuration | No result claimed |
| Strix HTTP `off` v3 | Long request remained active without a final JSON result and was stopped | Excluded; no throughput claimed |
| Strix smoke test, initial single-shard invocation | `exactly-one tensor requirement is missing or ambiguous`; zero tokens | Invalid invocation; superseded by merged-file smoke test |
| Strix merged-file smoke test | Passed: 32 prompt tokens, generated output, exit 0 | Valid smoke test only; not a 128k performance result |
| Repaired Rust CPU API tests | Earlier 512-bit smoke tests passed | Superseded by full 21-round repaired-copy runs |
| Halogen MTP-off | CLI rejected `drafter=serial` before sending the HTTP request | Invalid attempt; no throughput claimed |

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

The build completed successfully. A smoke test using a GGUF file merged from both original shards completed successfully. Before HTTP serving, prepare the model files required by the [Qwen4 Strix guide](https://github.com/hyukudan/strix-halo-engine-lab/blob/main/docs/models/qwen4-35b-a3b.md), including the documented MTP sidecar and startup calibration IDs.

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

## Production restore

The production Loom service was stopped temporarily for this benchmark campaign. A previous campaign restore is recorded here as historical evidence, but it does not establish the state after the Halogen runs. No post-Halogen production restore is claimed.
