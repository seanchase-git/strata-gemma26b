# Strata Gemma 26B

Local, text-only Gemma 4 26B A4B chat for Apple Silicon. The launcher builds a pinned Metal engine, keeps frequently routed experts in unified memory and reads missing experts from the GGUF on disk. One local server serves the chat page and a compatible chat-completions endpoint. No Docker, account in the chat app, or background service.

![The light chat page with conversation history and the 64K context indicator](docs/chat.png)

## First run

Use an Apple Silicon Mac with at least 16 GB of memory, macOS 15 or newer and Apple's Command Line Tools. If needed run `xcode-select --install` and complete the installer. Use a GitHub account with access to this private repo. Allow about **55 GB free** for both models, build files and cache, plus room for macOS. Quit other local inference engines before testing on 16 GB.

```sh
git clone https://github.com/seanchase-git/strata-gemma26b.git
cd strata-gemma26b
./Setup.command
./Benchmark.command --quick
./Gemma.command
```

Setup fetches 26.86 GB of [Bartowski Q8_0](https://huggingface.co/bartowski/google_gemma-4-26B-A4B-it-GGUF) and 14.44 GB of [Google QAT Q4_0](https://huggingface.co/google/gemma-4-26B-A4B-it-qat-q4_0-gguf). It checks SHA-256, reuses matching LM Studio files when present and resumes interrupted model downloads on rerun. For one model use `./Setup.command --model q8` or `./Setup.command --model qat`. The latter selects QAT as the default. Run setup again after pulling changes. The generated checkout under `.runtime/poly` is disposable and rebuilt by setup.

## Daily use

* Double-click **Gemma.command** in Finder. Leave Terminal open. Chat opens at [127.0.0.1:8765](http://127.0.0.1:8765/). Enter sends and Shift+Enter adds a line. Copy, retry or stop an answer in the page.
* **Stop.command** releases the engine and memory. Closing a browser tab leaves it running. Stop before starting **QAT.command** or benchmarking. Switching preserves saved text in the same browser. Return to Q8 with `./Gemma.command --model q8`.
* 65,536 tokens include the reply and chat markers. Long first reads can take minutes. For more headroom try `./Gemma.command --context 32768` or `16384`. The launcher rejects overlong prompts and never silently switches models. If memory protection stops a run, close other large apps and retry with a shorter context.
* To keep an existing client, use the OpenAI-compatible base `http://127.0.0.1:8765/v1`, model `gemma-4-26b-a4b-q8` or `gemma-4-26b-a4b-qat`, and `--no-browser`. No API key is configured. Send the same complete history on each turn. The integrated browser client manages disk snapshots. The upstream monitor is at [/monitor](http://127.0.0.1:8765/monitor).

## What the cache remembers

The live engine reuses a matching token prefix including prior replies. The chat footer shows the number reused. Editing early text or changing a system prompt can invalidate everything that follows. The exact prefix matters even for invisible Gemma control tokens.

For saved browser chats the page checkpoints after a completed turn at 1,024 tokens, then roughly every 4,096 additional tokens. A later request after switching chats or reloading restores a matching checkpoint, then reads the remainder. Q8, QAT and each context size have separate snapshots. A missing snapshot falls back to the browser transcript. Use one tab and the same browser profile to avoid competing history updates.

Chat text stays in browser local storage, which has a quota and can be cleared. Copy important work elsewhere. Snapshots contain sensitive model state and token IDs. They are ordinary local files. Completed snapshots share a 4 GiB limit, newest first, with extra temporary space during writes. Deleting a conversation in the page removes its saved snapshots across models. Clearing browser storage alone leaves snapshots on disk. Stop Gemma before manually clearing the snapshots folder. Do not expose the unauthenticated server to a network.

Models, expert profiles, engine logs, snapshots and measurements live under `~/Library/Application Support/StrataGemma26B/`. Treat local logs as private. Runtime files and server logs stay in `.runtime/`. The launcher never changes macOS memory settings.

## How to decide on this Mac

**Benchmark.command** tests about 2K, 8K, 32K and 65K with a writing request and cached follow-up for each installed model. The quick version uses one short input. Results are written after each request in `benchmark-*.json`. A stopped run stays marked incomplete. The benchmark records prompt speed, time to first text, decode speed, cache reuse, sampled process footprint, system swap change, and read counters. Logical uncached requests can differ from process disk reads. The Metal budget covers part of the process. A protected stop or a big jump in swap is a reason to use a smaller configuration.

Aim for at least 8 generated tokens/s with reliable recall and prefix reuse. The recommendation is advisory. A speed comparison cannot judge prose. See [the hardware checks](docs/measurements.md) and [the blind writing comparison](docs/writing.md). Performance on a 16 GB M1 Pro needs an on-device run.

## Development

[PolyStrata](https://github.com/simplexai-labs/PolyStrata/tree/5a39517351373ec01d7db772089bea0608e41509) supplies the engine and server under [MIT](POLYSTRATA-LICENSE). The pinned models and hashes are in `models.py`. The patch adds Metal attention for 512-wide global heads, Q8 demand reads, optional joined reads (`--join`), counters, restricted slot filenames and chat routing. The launcher uses FP16 KV and disables expert skipping and drafting. The guard reserves wired memory headroom, watches sustained swap growth and stops only its own processes. No weights are committed.

```sh
python3 -m unittest discover -s tests
node --check web/gemma.js
xcrun clang++ -O3 -std=c++17 -fobjc-arc -framework Metal -framework Foundation tests/attention.mm -o .runtime/attention-test
.runtime/attention-test .runtime/poly/engine/metal/src/poly/flash_mma.metal
PYTHONPATH=. .runtime/venv/bin/python tests/cache_smoke.py q8
.runtime/venv/bin/python writing.py
```

The last two tests start real local engines and require setup. The final command creates a fresh shuffled reading packet and answer key in Application Support. It can take a while on a laptop.
