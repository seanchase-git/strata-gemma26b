"""End-to-end local measurements. Save numbers only, never chat content."""
import ctypes
import json
import platform
import re
import subprocess
import threading
import time
from urllib.request import Request


from models import ASSISTANTS, DATA, MODELS, REV, RUN, save

MIB = 1 << 20
SAMPLING = dict(temperature=1.0, top_p=0.95, top_k=64, min_p=0.05, repetition_penalty=1.05, seed=391)
IO = re.compile(r"^GEMMA_IO (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$", re.M)
QUESTION = "The keeper's secret word is marigold. Remember it. "
PROMPT = "What is the secret word? Start with it, then write a 300-word scene about a lighthouse in a storm."


def parse_io(log):
    matches = IO.findall(log)
    if not matches:
        raise RuntimeError("Missing native read counters. Run Setup.command again.")
    raw, calls, fallback, gpu, cpu, skipped, deferred = map(int, matches[-1])
    if skipped or deferred:
        raise RuntimeError("Expert routing changed. Discarding this run.")
    return dict(uncached_mib=round(raw/MIB, 1), uncached_calls=calls, fallback_mib=round(fallback/MIB, 1),
                gpu_hit_pct=round(100*gpu/(gpu+cpu), 1) if gpu+cpu else None,
                skipped=skipped, deferred=deferred)


def speculation(log):
    matches = re.findall(r"^GEMMA_SPEC (\d+) (\d+) (\d+) (\d+) (\d+)$", log, re.M)
    if not matches:
        raise RuntimeError("Missing speculation counters")
    offered, accepted, queued, used, swaps = map(int, matches[-1])
    if accepted > offered:
        raise RuntimeError("Invalid draft counters")
    return dict(offered=offered, accepted=accepted, acceptance_pct=round(100*accepted/offered, 1) if offered else None,
                prefetch_queued=queued, prefetch_used=used, expert_swaps=swaps)


def request(messages, count, on_first=None):
    from gemma import HTTP, URL
    body = dict(messages=messages, **SAMPLING, max_tokens=count, stream=True,
                stream_options={"include_usage": True}, reasoning_effort="none")
    req = Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    start = time.monotonic()
    first = None
    text = ""
    usage = timings = None
    done = False
    with HTTP.open(req, timeout=14400) as reply:
        for line in reply:
            if not line.startswith(b"data: "):
                continue
            if line.strip() == b"data: [DONE]":
                done = True
                break
            event = json.loads(line[6:])
            if "error" in event:
                raise RuntimeError(str(event["error"]))
            if event.get("usage"):
                usage = event["usage"]
            if event.get("timings"):
                timings = event["timings"]
            for choice in event.get("choices", []):
                piece = choice.get("delta", {}).get("content")
                if piece:
                    if first is None:
                        first = time.monotonic()
                        if on_first:
                            on_first()
                    text += piece
    if not (done and text and timings and usage):
        raise RuntimeError("Incomplete answer or missing measurements.")
    return text, dict(reuse_pct=round(100*timings["cache_n"]/max(1, usage["prompt_tokens"]), 2),
                      prompt=usage["prompt_tokens"], cached=timings["cache_n"],
                      output=usage["completion_tokens"], ttft_s=round(first-start, 2),
                      prompt_tps=timings["prompt_per_second"], tps=timings["predicted_per_second"])


def memory(process):
    import psutil
    # Apple's rusage_info_v2 from sys/resource.h. Count server and engine once each.
    lib = ctypes.CDLL("/usr/lib/libproc.dylib")
    footprint = reads = 0
    root = psutil.Process(process.pid)
    for p in [root, *root.children(recursive=True)]:
        stats = (ctypes.c_uint64 * 20)()
        if lib.proc_pid_rusage(p.pid, 2, ctypes.byref(stats)) == 0:
            footprint += stats[9]
            reads += stats[18]
    if not footprint:
        raise RuntimeError("Could not measure process memory.")
    return footprint, reads


def guarded(proc, task):
    """Keep memory and cancellation checks live during blocking local HTTP calls."""
    from gemma import check
    check(proc)
    peak, baseline = memory(proc)
    result = []
    errors = []
    def worker():
        try:
            result.append(task())
        except Exception as exc:
            errors.append(exc)
    bg = threading.Thread(target=worker, daemon=True)
    start = time.monotonic()
    update = 15
    bg.start()
    while bg.is_alive():
        check(proc)
        peak = max(peak, memory(proc)[0])
        elapsed = time.monotonic() - start
        if elapsed >= update:
            print(f"  {elapsed:.0f}s elapsed · peak {peak/MIB:.0f} MiB", flush=True)
            update += 15
        bg.join(.25)
    if errors:
        raise errors[0]
    return result[0], peak, baseline


def sample(proc, log, messages, count):
    import psutil
    old = psutil.swap_memory().used
    pos = log.stat().st_size
    at_first = []
    def mark_first():
        at_first.append(memory(proc)[1])
    (text, stats), peak, baseline = guarded(proc, lambda: request(messages, count, mark_first))
    footprint, reads = memory(proc)
    with log.open("rb") as f:
        f.seek(pos)
        native = f.read().decode(errors="replace")
        stats.update(parse_io(native))
        stats.update(speculation(native))
    stats.update(after_first_read_mib=round((reads-at_first[0])/MIB),
                 session_peak_pressure=proc.guard.peak_pressure,
                 session_peak_swap_growth_mib=round(proc.guard.peak_growth/MIB),
                 metal_budget_mib=proc.guard.cap, peak_mib=round(max(peak, footprint)/MIB), disk_read_mib=round((reads-baseline)/MIB),
                 swap_delta_mib=round((psutil.swap_memory().used-old)/MIB), recall="marigold" in text.lower()[:100])
    return text, stats


def passage(size):
    # The pinned Gemma tokenizer encodes each repeated line as 13 tokens.
    line = "On a clear winter night the light moved across the waves.\n"
    return QUESTION + "\n" + line * max(0, (size - 64)//13) + PROMPT


def recommendation(rows, expected):
    usable = {}
    for key in MODELS:
        group = [r for r in rows if r["model"] == key and r["type"] == "writing"]
        replies = {r["target"]: r for r in rows if r["model"] == key and r["type"] == "follow-up"}
        if len(group) != expected or len(replies) != expected:
            continue
        if any(not r["recall"] or r["swap_delta_mib"] > 128 or r["fallback_mib"]
               or r["skipped"] or r["deferred"] for r in [*group, *replies.values()]):
            continue
        if all(r["target"] in replies and r["output"] >= 32 and r["tps"] and r["uncached_calls"]
               and r["prompt"] >= .90*r["target"]
               and replies[r["target"]]["cached"] >= r["prompt"] + r["output"] - 8 for r in group):
            usable[key] = min(r["tps"] for r in group)
    if usable.get("q8", 0) >= 8:
        return "Q8 met the writing speed goal in the measured cases."
    if usable.get("iq4", 0) >= 8:
        return "IQ4 met the writing speed goal in the measured cases."
    if usable.get("qat", 0) >= 8:
        return "Try QAT.command for speed. Q8 remains selectable."
    return "No tested profile cleared every writing target. Check the measurements before choosing."


def measure(args, server):
    import psutil
    keys = [args.model] if args.model else [k for k in MODELS if (RUN/k/"verified.json").exists()]
    if args.mtp_window > 1:
        if args.model and args.model not in ASSISTANTS:
            raise ValueError("No assistant configured for this model")
        keys = [k for k in keys if k in ASSISTANTS]
        if not keys:
            raise ValueError("No installed targets support drafting")
    sizes = [256] if args.quick else sorted({2048, 8192, min(32768, args.context), args.context})
    if args.long:
        sizes = [args.context]
    if args.mid:
        sizes = [min(32768, args.context)]
    if args.fiction:
        from gemma import SYSTEM
        from writing import PROMPTS
        sizes = ["Kitchen", "Orchard"]
        system = SYSTEM.read_text(encoding="utf-8-sig") if SYSTEM.exists() else ""
    path = DATA / ("benchmark-" + time.strftime("%Y%m%d-%H%M%S") + ".json")
    report = dict(chip=subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
                  ram_gib=psutil.virtual_memory().total/2**30, macOS=platform.mac_ver()[0], revision=REV,
                  **SAMPLING, thinking=False,
                  window=args.mtp_window, prefetch=args.prefetch, swaps=args.swaps, fiction=args.fiction,
                  system_chars=len(system) if args.fiction else 0, context=args.context, quick=args.quick, joined=args.join, rows=[], complete=False)
    print(f"Results saved as each request finishes in {path}")
    save(path, report)
    for key in keys:
        with server(key, args.context, bench=True, join=args.join, window=args.mtp_window,
                    prefetch=args.prefetch, swaps=args.swaps, budget=args.budget) as (proc, log):
            for target in sizes:
                if args.fiction:
                    messages = [dict(role="system", content=system)] if system else []
                    messages.append(dict(role="user", content=PROMPTS[target]))
                    follow = "Continue the scene for two more paragraphs. Keep the voice and point of view."
                else:
                    messages = [dict(role="user", content=passage(min(target, args.context-512)))]
                    follow = "Reply with just the secret word from the beginning."
                print(f"{key.upper()} · {target}")
                for kind, count in [("writing", 64 if args.quick else 128), ("follow-up", 64 if args.fiction else 32)]:
                    answer, stats = sample(proc, log, messages, count)
                    if args.fiction:
                        stats.pop("recall")
                    print(json.dumps(stats), flush=True)
                    report["rows"].append(dict(model=key, target=target, type=kind, **stats))
                    save(path, report)
                    messages.extend([dict(role="assistant", content=answer),
                                     dict(role="user", content=follow)])
    report["complete"] = True
    report["result"] = ("Fiction timings only." if args.fiction else recommendation(report["rows"], len(sizes)))
    save(path, report)
    print(report["result"])
    if args.quick:
        print("Short smoke test only. Run without --quick to measure longer contexts.")
