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
