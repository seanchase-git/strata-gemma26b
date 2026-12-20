# Decisions

## Direction agreed 2026-12-19
Local text chat on a 16 GB M1 Pro. Prefer Bartowski Q8, allow Google's QAT Q4_0 explicitly. Target 65,536 tokens and 8–12 generated tokens/s. Reuse PolyStrata's Metal engine, local API and bundled browser client.

## Standing choices
One model at a time. Preserve routing, keep FP16 KV and reject overlong input. No system tuning or paid services. Sean decides changes to model quality or hosting.
Compare constrained and resident generation and repeat measurements on target hardware.

## Log
- 2026-12-19 — Keep the pinned third-party checkout and build under .runtime and store weights and expert profiles under Application Support.
