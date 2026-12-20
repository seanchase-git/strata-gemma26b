# Decisions

## Direction agreed 2026-12-19
Local text chat on a 16 GB M1 Pro. Prefer Bartowski Q8, allow Google's QAT Q4_0 explicitly. Target 65,536 tokens and 8–12 generated tokens/s. Reuse PolyStrata's Metal engine, local API and bundled browser client.

## Standing choices
One model at a time. Preserve routing, keep FP16 KV and reject overlong input. No system tuning or paid services. Sean decides changes to model quality or hosting.
Compare constrained and resident generation and repeat measurements on target hardware.

## Log
- 2026-12-19 — Keep the pinned third-party checkout and build under .runtime and store weights and expert profiles under Application Support.
- 2026-12-19 — Q8 remains the default with an explicit QAT launcher. The Mac running the benchmark supplies the recommendation. Leave the user's existing inference services untouched.
- 2026-12-19 — The bundled PolyStrata page was a monitor. Retain it at /monitor and serve a small local text client at the root. Match the fiction test and interactive sampler at temperature 0.9, top-p 0.95 and top-k 64.
- 2026-12-19 — Preserve Gemma's empty thinking markers in replayed assistant history. Keep a live prefix plus disk snapshots for longer chats, separated by model and context. Limit completed snapshots to 4 GiB across both.
- 2026-12-19 — Keep FP16 KV. Add a tiled Metal path for 512-wide global prompt attention after profiling the scalar fallback. Test against a CPU reference. Limit the prefill workspace on larger hosts to the 16 GiB default.
- 2026-12-19 — Disable speculative expert reads on Q8. Leave joined reads as a benchmark option because fewer calls did not reliably translate to more tokens per second.
- 2026-12-19 — Keep Q8 and 65,536 tokens on the M1 Pro. A 32K ceiling did not improve the measured fiction runs. Use the matching external Q8_0 assistant with native window 2 for Q8 and the distinct QAT assistant with window 4 for QAT. Use target sampling and exact token comparison, no lookup. Keep the undrafted profile available with `--baseline`. The assistant files are optional and independently hash-checked.
- 2026-12-19 — Make instructions editable per conversation. A local UTF-8 default seeds new browser chats. Admit only matching default system prompts to persistent shared-prefix capture. Keep shared prefixes separate from full conversation snapshots. Use a checkout-local Safari preference to keep the same browser history on this laptop.
- 2026-12-19 — Edit the latest turn in place only after a successful replacement. Fork an earlier edit under a fresh conversation ID so the original continuation and snapshots stay available. Confirm message deletion, keep unrelated later turns, and invalidate snapshots covering deleted messages.
- 2026-12-19 — Keep Q8 as the daily target. Match the previous llama.cpp launcher’s explicit writing parameters in the browser and benchmark, including temperature 1.0, min-p 0.05 and repetition penalty 1.05. Keep top-k 64, top-p 0.95 and thinking off. Preserve FP16 KV, 64K capacity and Q8 window 2. Leave the earlier blind test reproducible. IQ4_XS is available for manual comparison with its own tokenizer, profile and snapshots.
