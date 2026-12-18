# Campaign status

Only measurements with raw output in `campaign/runs/` are current results. Archived values are references, not evidence for this rerun. Invalid attempts are excluded from the throughput table.

The common allocated context for the MTP A/B campaign is **139,264 positions**. The raw prompt contains 131,072 tokens before chat templates. The MTP A/B runs use 256 completion tokens and `medium` thinking. MTP and thinking are independent settings.

## Verified MTP A/B measurements

| Engine | Interface | MTP | Prompt tokens | Cached tokens | Prefill (tok/s) | Decode (tok/s) | Finish / evidence |
|---|---|---|---:|---:|---:|---:|---|
| Loom | HTTP | on | 131,093 | 0 | 4,058.03 | **105.15** | `length`; TTFT 32.305 s; wall 34.739 s |
| Loom | HTTP | off | 131,093 | 0 | 3,940.80 | **58.12** | `length`; TTFT 33.266 s; wall 37.671 s |
| ROCmFPX | HTTP | on | 131,094 | 0 | 185.23 | **23.50** | `length`; TTFT 707.755 s; wall 718.650 s |
| ROCmFPX | HTTP | off | 131,094 | 0 | 185.35 | **29.16** | `length`; TTFT 707.279 s; wall 716.056 s |
| Strix | CLI | off | 131,094 | n/a | 585.36 | **26.46** | exit 0; process wall 233.591 s |
| Strix | CLI | on | 131,094 | n/a | 569.87 | **32.95** | exit 0; process wall 253.243 s; 164/270 candidates accepted |
| Halogen | HTTP | on | 131,094 | 0 | 3,699.30 | **117.94** | `length`; TTFT 35.438 s; wall 37.608 s; 47 rounds; 185/240 draft tokens accepted |
| Halogen | HTTP | off | not measured | — | — | — | request not sent; CLI rejected `serial` |

The Loom cold decode ratio is **1.81×** for MTP on versus off. The ROCmFPX ratio is **0.81×** in this run. The Strix CLI decode ratio is **1.25×**, with identical rendered input IDs and identical generated token IDs in both arms.

The Halogen MTP-on run reported 47 rounds and 185 accepted draft tokens out of 240 drafted tokens. Its MTP-off attempt failed before the HTTP request because the CLI rejected `drafter=serial`; no off measurement or on/off ratio is claimed.

A Loom run with `cached_tokens=114,688` is excluded from the cold-cache comparison. The earlier Strix HTTP `off` long request did not produce a final result and is not a measurement.

## Historical measurements with different settings

| Engine | Context | Prompt / completion tokens | Prefill / decode (tok/s) | Settings |
|---|---:|---:|---:|---|
| ROCmFPX mechanical | 131,392 logged | mechanical depth 131,072 / 256 | 180.30 / 29.61 | mechanical benchmark; engine exit 0 |
| Loom | 524,288 configured | 131,094 / 1,167 | 3,732.18 / 105.71 | thinking off; `stop` |
| Loom `medium` | 139,264 configured | 131,093 / 4,096 | 4,349.67 / 111.62 | `medium`; `length` |
| Unsloth + direct HIP | 139,264 per slot | 131,095 / 2,033 | 567.14 / 27.12 | thinking off; `stop` |
| TernaryNet Vulkan | 139,264 per slot | 131,095 / 2,069 | 81.34 / 13.99 | thinking off; `stop` |

These rows are not mixed into the `medium` MTP A/B comparison.

## RSA Rust quality

The three original generated Rust programs fail `cargo check --release` with `rsa 0.9.10` and were not executed in their original form.

| Engine | Original | API-repaired copy |
|---|---|---|
| Loom | compilation failed; execution skipped | compiled and ran; **21/21 rounds validated** |
| Unsloth/HIP | compilation failed; execution skipped | compiled and ran; **21/21 rounds validated** |
| TernaryNet Vulkan | compilation failed; execution skipped | compiled and ran; **21/21 rounds validated** |

The repaired copies are CPU control tests after API corrections. They do not prove that the original generated responses were correct. The original sources remain unchanged.

## CPU control

The release Rust RSA control ran successfully with seven rounds per key size: RSA-1024 mean 12 ms / median 11 ms; RSA-2048 mean 113 ms / median 96 ms; RSA-4096 mean 1,275 ms / median 1,303 ms. Total wall time was 9.82 s, CPU utilization 99%, and maximum RSS 2,844 KiB. This does not measure an LLM engine.

## Invalid attempts

The earlier Unsloth 131,072-context request was rejected with HTTP 400. Unsloth v2 and direct-HIP attempts produced incomplete SSE streams without `finish_reason` or usage. The first ROCmFPX harness invocation had an argparse error, and the second was manually stopped with an empty log. None of these attempts is a valid performance result.

The Halogen MTP-off attempt was rejected by the client CLI before sending an HTTP request because `serial` was not an accepted `--drafter` choice. No Halogen-off metrics are claimed.

The Loom warm run with 114,688 cached tokens is excluded from the cold-cache A/B comparison. The Strix HTTP `off` v3 long request was stopped without a final JSON result and is excluded.

## Production restore

The production Loom service was stopped temporarily for this benchmark campaign. No post-Halogen production restore is claimed.

Raw prompts, raw responses, and detailed GPU/process dumps remain local and are not published to GitHub.
