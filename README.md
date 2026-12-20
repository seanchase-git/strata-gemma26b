# Strata Gemma 26B

Local, text-only Gemma 4 26B A4B chat for Apple Silicon. The launcher builds a pinned Metal engine, keeps frequently routed experts in unified memory and reads missing experts from the GGUF on disk. One local server serves the chat page and a compatible chat-completions endpoint. No Docker, account in the chat app, or background service.

![The light chat page with conversation history and the 64K context indicator](docs/chat.png)

## First run

Use an Apple Silicon Mac with at least 16 GB of memory, macOS 15 or newer and Apple's Command Line Tools. If needed run `xcode-select --install` and complete the installer. Allow about **55 GB free** for both models, build files and cache, plus room for macOS. Quit other local inference engines before testing on 16 GB.

```sh
git clone https://github.com/seanchase-git/strata-gemma26b.git
cd strata-gemma26b
./Setup.command
./Benchmark.command --quick
./Gemma.command
```

Setup fetches 26.86 GB of [Bartowski Q8_0](https://huggingface.co/bartowski/google_gemma-4-26B-A4B-it-GGUF) and 14.44 GB of [Google QAT Q4_0](https://huggingface.co/google/gemma-4-26B-A4B-it-qat-q4_0-gguf). It checks SHA-256, reuses matching LM Studio files when present and resumes interrupted model downloads on rerun. For one model use `./Setup.command --model q8` or `./Setup.command --model qat`. The latter selects QAT as the default. Run setup again after pulling changes. The generated checkout under `.runtime/poly` is disposable and rebuilt by setup.

### Optional M1 Pro profile

For this 16 GiB machine we use native target-verified drafting. After setup, run `./Setup.command --assistants` to install only the two optional assistant files (about 924 MB combined). Each goes under its own model directory in `.runtime` and is checked against a distinct SHA-256 from [the pinned catalog](https://github.com/simplexai-labs/PolyStrata/blob/5a39517351373ec01d7db772089bea0608e41509/terminal/setup.py). Both use Q8_0 for proposals. The QAT assistant comes from the separate QAT release. Neither replaces a target. To fetch just one add `--model q8` or `--model qat`.

The chat launcher uses window 2 for Q8 and 4 for QAT when the corresponding assistant is installed. Without that file the original decoding path is used. A corrupt file is rejected. `./Gemma.command --baseline` or `./QAT.command --baseline` bypasses both drafting and the new shared-prefix cache. The original live and conversation caches remain available.

## Optional IQ4_XS

`./Setup.command --model iq4` selects Bartowski IQ4_XS, using the matching file under `~/Models/gemma4-26b` if available. Regular setup still installs Q8 and QAT. IQ4 runs without drafting. To compare installed models, stop the current server and double-click **IQ4.command**, **Q8.command** or **QAT.command**. These launchers make a one-session choice.

## Daily use

The browser sends the former llama.cpp writing settings with temperature 1.0, top-p 0.95, top-k 64, min-p 0.05, repetition penalty 1.05 and thinking off. PolyStrata uses its own sampler and a default 64-token repetition window. Identical settings do not guarantee identical prose. The original blind evaluation and recorded laptop results used temperature 0.9. The historical `writing.py` evaluation retains its original settings.

* Double-click **Gemma.command** in Finder. Leave Terminal open. Chat opens at [127.0.0.1:8765](http://127.0.0.1:8765/). Enter sends and Shift+Enter adds a line. Copy, retry or stop an answer in the page.
* **Stop.command** releases the engine and memory. Closing a browser tab leaves it running. Stop before starting **QAT.command** or benchmarking. Switching preserves saved text in the same browser. Return to Q8 with `./Gemma.command --model q8`. A local `.runtime/use-safari` marker makes the launchers open Safari on this Mac. Browser histories are separate even at the same address.
* 65,536 tokens include the reply and chat markers. Long first reads can take minutes. For more headroom try `./Gemma.command --context 32768` or `16384`. The launcher rejects overlong prompts and never silently switches models. If memory protection stops a run, close other large apps and retry with a shorter context.
* To keep an existing client, use the OpenAI-compatible base `http://127.0.0.1:8765/v1`, model `gemma-4-26b-a4b-q8`, `gemma-4-26b-a4b-qat` or `gemma-4-26b-a4b-iq4`, and `--no-browser`. No API key is configured. Send the same complete history on each turn. The integrated browser client manages disk snapshots. The upstream monitor is at [/monitor](http://127.0.0.1:8765/monitor).

## Correct a message

Wait for the reply to finish or stop it. **Edit & Resend** opens your message for correction. **Resend** (⌘Enter) generates a replacement, leaving any unsent draft in the message box. Cancel closes the editor. If generation fails during an edit, the original exchange stays intact. Editing before a later user turn creates a separate **Revision** in the sidebar and keeps the old conversation.

**Delete** on a user message removes it and its immediate reply after confirmation. On Gemma’s message it removes only that reply. Later messages stay in the chat. The sidebar × deletes the entire conversation. Changes can require rereading the transcript from the first changed token. A saved checkpoint for a deleted exchange is cleared, and the next successful long reply can create a fresh one.

## System prompt

Expand **System prompt** above the message box. Type or paste instructions, copy them with **Copy**, choose **Clear** for no instructions or **Use default** to reset this conversation. The prompt counts toward context and is stored in this browser with the chat after the first answer. Edits to a saved chat apply on its next request. They do not rewrite earlier messages. A changed prefix may require rereading the chat. Existing chats without instructions keep that behavior.

For a default, put UTF-8 text in `~/Library/Application Support/StrataGemma26B/system.txt` and restart the app. New conversations pick it up. This is a local copy, so editing the original source file elsewhere has no effect. The chat page reads the default over loopback. Treat it like your transcripts and avoid secrets. Other local programs can access the server. API clients still supply their own messages.

## What the cache remembers

With a default file, matching system instructions of at least 256 tokens can also be reused across new chats and restarts. The engine keeps a separate shared cache under `prefixes/<model>/<context>` in Application Support, with a 384 MiB memory budget and up to four disk entries per configuration. The default prefix can outlive deletion of an individual chat. Custom prompts are excluded from shared capture. Stop Gemma before clearing any cache files.

The live engine reuses a matching token prefix including prior replies. The chat footer shows the number reused. Editing early text or changing a system prompt can invalidate everything that follows. The exact prefix matters even for invisible Gemma control tokens.

For saved browser chats the page checkpoints after a completed turn at 1,024 tokens, then roughly every 4,096 additional tokens. A later request after switching chats or reloading restores a matching checkpoint, then reads the remainder. Q8, QAT, IQ4 and each context size have separate snapshots. A missing snapshot falls back to the browser transcript. Use one tab and the same browser profile to avoid competing history updates.

Chat text stays in browser local storage, which has a quota and can be cleared. Copy important work elsewhere. Snapshots contain sensitive model state and token IDs. They are ordinary local files. Completed snapshots share a 4 GiB limit, newest first, with extra temporary space during writes. Deleting a conversation in the page removes its saved snapshots across models. Clearing browser storage alone leaves snapshots on disk. Stop Gemma before manually clearing the snapshots folder. Do not expose the unauthenticated server to a network.

Models, expert profiles, engine logs, snapshots and measurements live under `~/Library/Application Support/StrataGemma26B/`. Treat local logs as private. Runtime files and server logs stay in `.runtime/`. The launcher never changes macOS memory settings.

## How to decide on this Mac

**Benchmark.command** tests about 2K, 8K, 32K and 65K with a writing request and cached follow-up for each installed model. The quick version uses one short input. Results are written after each request in `benchmark-*.json`. A stopped run stays marked incomplete. The benchmark records prompt speed, time to first text, decode speed, cache reuse, sampled process footprint, system swap change, and read counters. Logical uncached requests can differ from process disk reads. The Metal budget covers part of the process. A protected stop or a big jump in swap is a reason to use a smaller configuration.

Aim for at least 8 generated tokens/s with reliable recall and prefix reuse. The recommendation is advisory. A speed comparison cannot judge prose. See [the hardware checks](docs/measurements.md) and [the blind writing comparison](docs/writing.md). On the tested M1 Pro, Q8 with window 2 averaged about 6 tok/s on two short scenes with continuations. QAT with window 4 averaged about 10.3. Longer inputs and different prose can change those rates.

Benchmarks default to no drafting for comparison. Use `./Benchmark.command --fiction --model q8 --mtp-window 2` for two writing tasks with the local default and continuations, or `--long` in place of `--fiction` to probe just the context limit with a synthetic recall task. All benchmark workloads now use the creative sampler with seed 391. No private prompt or output goes into the report. New-scene benchmarks omit shared-prefix persistence so prefill timing remains visible. To run controlled expert cache tests use `PYTHONPATH=. .runtime/venv/bin/python tests/tune.py`.

## Development

[PolyStrata](https://github.com/simplexai-labs/PolyStrata/tree/5a39517351373ec01d7db772089bea0608e41509) supplies the engine and server under [MIT](POLYSTRATA-LICENSE). The pinned models and hashes are in `models.py`. The patch adds Metal attention for 512-wide global heads, Q8 demand reads, optional joined reads (`--join`), counters, restricted slot filenames and chat routing. The launcher uses FP16 KV and disables expert skipping and lookup drafting. The guard reserves wired memory headroom, watches sustained swap growth and stops only its own processes. No weights are committed.

```sh
.runtime/venv/bin/python -m unittest discover -s tests
node --check web/gemma.js
node tests/system_prompt.js
xcrun clang++ -O3 -std=c++17 -fobjc-arc -framework Metal -framework Foundation tests/attention.mm -o .runtime/attention-test
.runtime/attention-test .runtime/poly/engine/metal/src/poly/flash_mma.metal
PYTHONPATH=. .runtime/venv/bin/python tests/cache_smoke.py q8
.runtime/venv/bin/python writing.py
```

The last two tests start real local engines and require setup. The final command creates a fresh shuffled reading packet and answer key in Application Support. It can take a while on a laptop.
