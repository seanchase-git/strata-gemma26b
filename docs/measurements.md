# On-device checks

Measured on a 128 GiB M5 Max with a 7,168 MiB Metal budget, a 256 MiB read workspace and separate model profiles. The laptop has much less physical RAM, a different GPU and a different SSD. Only an on-device run can establish its speed and memory headroom.

## Long chat

A synthetic 65,003-token input repeated a line about waves between a secret word and a writing instruction. Greedy decoding, 48 output tokens, then a 16-token maximum follow-up. The second request included the entire first reply. Both models recalled the word twice. This checks attention and cache reuse on a long prompt. It says little about comprehension of a book.

| Measurement | Q8_0 | QAT Q4_0 |
| --- | ---: | ---: |
| Cold first token | 149.70 s | 97.07 s |
| Writing speed | 6.8 tok/s | 12.3 tok/s |
| Reused on follow-up | 65,050 / 65,080 | 65,050 / 65,080 |
| Follow-up first token | 1.96 s | 1.33 s |
| Sampled peak process footprint | 8,899 MiB | 9,227 MiB |
| Process disk reads, first request | 967,379 MiB | 288,843 MiB |
| Expert cache hit rate during writing | 49.9% | 84.1% |

One run each, with previously trained expert profiles and no measured swap increase during the requests. No skipped or deferred experts or fallback read bytes were reported. The kernel's inner loops revisit weights during prefill. Disk reads can greatly exceed the file size. This measures reads. It does not measure SSD writes. An earlier Q8 run using the larger host's automatic read workspace produced 7.1 tok/s, 156.55 seconds cold and 1.92 seconds to the next reply. The default now fixes the workspace at the 16 GiB target's setting.

## Correctness checks

* Before the global attention optimization, fully resident and bounded runs agreed on two small greedy probes for both models. A llama.cpp run on each GGUF also returned Paris on the capital probe. These are smoke checks only.
* The new FP16 Metal prefill kernel handles dense, causal 512-wide global heads. Other shapes and decode use upstream paths. CPU reference comparisons with half-rounded queries tested offsets 0, 5, 191, 2,048 and 65,023. Maximum absolute difference across the tested outputs was 0.000546 or less. Compilation failure falls back to the upstream path.
* After a 1,524-token Q8 prompt and 64 generated tokens, the native snapshot saved 1,587 tokens. A clean server restart restored all 1,587. The live and restored follow-ups agreed. Deletion succeeded. An oversized prompt returned HTTP 400.
* The memory guard checks system-wide swap and wired memory. Other running apps can trigger it. The Metal budget does not emulate a 16 GiB system or include every allocation. Startup and between-request transients can exceed sampled figures.

Use `./Benchmark.command --quick` for short prompts or `./Benchmark.command` for the complete sweep, ideally with no other inference running. A full sweep can read terabytes and take several minutes or longer. The speed gate checks recall, read counters, reuse, swap growth and at least 8 tok/s for each measured writing request. It never changes the selected model.

## Short repeat after the fiction test

The fresh install's quick run measured 21.6 Q8 and 24.7 QAT tokens/s over 64 generated tokens. The Mac had just run both models fully resident. Q8 requested 68,441 MiB of uncached reads while macOS charged only 1,526 MiB of disk reads to the processes. Both follow-ups reused 300 tokens out of 325. Treat this as a warm functional test. A 16 GiB laptop cannot hold the same file cache. The longer tests above are much more useful for understanding sustained disk pressure.

## M1 Pro laptop • December 19, 2026

Apple M1 Pro, 16 GPU cores, 16 GiB, macOS 26.7.3, internal 1 TB AP1024R NVMe with TRIM. About 409 GiB available at inspection. The running Q8 server had just produced 27 tokens at 4.2 tok/s with 32.8% expert hits. Pressure was at warning with 490 MiB already swapped. There was no prior benchmark JSON. After stopping this server, pressure returned to normal and swap later measured 386 MiB. No unrelated server was stopped.

### Fiction on this laptop

Two scenes (Kitchen and Orchard) each start with the same private system instructions, then a 64-token continuation after 128 generated tokens. The inputs were 3,685 and 3,682 tokens. All runs used seed 391, temperature 0.9, top-p 0.95, top-k 64, thinking off, full routing, FP16 KV, a 7,168 MiB Metal ceiling and a 256 MiB read workspace. Each row is one run. Speed is total output / sum of estimated decode seconds from rounded per-turn speeds. Hit percentages are output-weighted native route hit rates. Reads include both prompts and both replies. Peak is sampled server tree physical footprint in MiB.

| Model | Context limit | Window | tok/s | Drafts accepted / offered | First text s | Follow-up s | Hits | Reads MiB | Peak |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Q8 | 64K | off | 4.70 | — | 25.50 | 2.80 / 2.72 | 66.3% | 428,950 | 8,250 |
| Q8 | 64K | 2 | 5.96 | 147 / 236 | 25.91 | 2.81 / 2.83 | 63.4% | 464,140 | 8,393 |
| Q8 | 64K | 3 | 5.54 | 174 / 308 | 26.13 | 2.87 / 2.85 | 63.2% | 480,162 | 8,464 |
| Q8 | 64K | 4 | 5.59 | 179 / 331 | 25.92 | 2.84 / 2.84 | 65.1% | 473,987 | 8,418 |
| Q8 | 32K | 2 | 5.64 | 137 / 239 | 25.99 | 2.84 / 2.81 | 62.3% | 477,741 | 8,471 |
| QAT | 64K | off | 9.65 | — | 14.38 | 1.38 / 1.40 | 90.1% | 183,586 | 8,284 |
| QAT | 64K | 2 | 9.56 | 129 / 193 | 13.78 | 1.50 / 1.54 | 89.6% | 188,357 | 8,422 |
| QAT | 64K | 3 | 10.24 | 171 / 294 | 13.77 | 1.56 / 1.55 | 90.2% | 193,423 | 8,385 |
| QAT | 64K | 4 | 10.34 | 179 / 318 | 13.75 | 1.55 / 1.54 | 90.5% | 194,078 | 8,398 |

Both baseline follow-ups reused 99.19% of tokens. Q8 prefilled the first scene at 144.8 tok/s and QAT at 257.1. No row had net swap growth. The first combined window-2 report stopped before QAT on a wired headroom check. All four Q8 requests had completed. QAT was run separately after release. The launcher now retries benchmark admission for up to ten seconds at the same safety threshold.

Window includes the known token. The engine may draft fewer than the maximum. It samples the target at each verified position and accepts a proposal only when it matches that draw. At a mismatch it keeps the target sample, discards the speculative suffix and rolls KV back. No greedy target override or approximate routing. Floating-point order and scheduling can still affect a seeded replay. See the pinned [Gemma assistant loader](https://github.com/simplexai-labs/PolyStrata/blob/5a39517351373ec01d7db772089bea0608e41509/engine/src/poly/gemma4.cpp) and [verification loop](https://github.com/simplexai-labs/PolyStrata/blob/5a39517351373ec01d7db772089bea0608e41509/engine/src/poly/main.cpp).

These measurements used adaptive benchmark profiles, in baseline then ascending window order. Cache learning, thermals and run order can affect small differences. A smaller context ceiling kept the same 496 Q8 experts resident with MTP. The original Q8 launch held 555. Process disk reads were substantial throughout. More tokens per second did not mean fewer total disk reads. The two scenes were measured without a shared system-prefix cache, so each new scene reread the instructions.

### Near the limit on Q8

The 65,003-token synthetic recall request on Q8 window 2 took 481.43 s to first text (135.0 prompt tok/s) and wrote 128 tokens at **2.7 tok/s**. It accepted 51/66 proposals. The follow-up reused 65,130/65,155 tokens (99.96%) and started in 6.31 s. Both replies recalled the word. Peak sampled footprint was 8,226 MiB, peak sampled pressure normal and session swap growth zero. The first turn incurred 1,301,859 MiB in process disk reads, including 111,437 MiB after first text. The follow-up incurred 15,433 MiB. The native expert hit rate was 41.6% during the first answer. Zero expert skips, deferrals or fallback read bytes were recorded. This tests one long synthetic input, with no shared system prompt. It cannot establish novel comprehension or speed throughout a day.

### System and conversation caches

In an isolated Q8 window-2 check with a fresh expert profile, a new scene took 29.92 s to first text. A second scene reused 3,596 system-prefix tokens and started in 3.62 s. The engine wrote a 270 MiB shared cache. A different scene after a server restart reused the same prefix and started in 3.31 s. These times exclude server startup. A separate saved conversation restored all 3,707 tokens in 403 ms and the request reused them with 2.06 s to first text. Peak sampled footprint reached 8,759 MiB. Use `PYTHONPATH=. .runtime/venv/bin/python tests/prefix_smoke.py` with the installed ~3,600-token default to check this path. It uses temporary conversation and cache directories.

### IQ4_XS compatibility check

The existing Bartowski IQ4_XS matched the pinned release. One 237-token smoke prompt with 64 output tokens on Strata, before changing the sampler, measured 9.8 tok/s and 2.56 s to first text. The follow-up reused 300/325 tokens and started in 0.87 s. Both recalled the word. Peak sampled footprint was 8,248 MiB with zero observed swap growth. This does not establish sustained speed or a writing preference. The earlier recommendation code had no IQ4 branch. New benchmark runs use the revised interactive sampling settings and seed 391.
