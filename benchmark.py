"""End-to-end local measurements. Save numbers only, never chat content."""
import ctypes
import json
import platform
import re
import subprocess
import threading
import time
from urllib.request import Request


from models import DATA, MODELS, REV, RUN, save

MIB = 1 << 20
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


def request(messages, count):
    from gemma import HTTP, URL
    body = dict(messages=messages, temperature=0, max_tokens=count, stream=True,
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
                    first = first or time.monotonic()
                    text += piece
    if not (done and text and timings and usage):
        raise RuntimeError("Incomplete answer or missing measurements.")
    return text, dict(prompt=usage["prompt_tokens"], cached=timings["cache_n"],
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
    (text, stats), peak, baseline = guarded(proc, lambda: request(messages, count))
    footprint, reads = memory(proc)
    with log.open("rb") as f:
        f.seek(pos)
        stats.update(parse_io(f.read().decode(errors="replace")))
    stats.update(metal_budget_mib=proc.guard.cap, peak_mib=round(max(peak, footprint)/MIB), disk_read_mib=round((reads-baseline)/MIB),
                 swap_delta_mib=round((psutil.swap_memory().used-old)/MIB), recall="marigold" in text.lower()[:100])
    print(json.dumps(stats), flush=True)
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
    if usable.get("qat", 0) >= 8:
        return "Try QAT.command for speed. Q8 remains selectable."
    return "No tested profile cleared every writing target. Check the measurements before choosing."


def measure(args, server):
    import psutil
    keys = [args.model] if args.model else [k for k in MODELS if (RUN/k/"verified.json").exists()]
    sizes = [256] if args.quick else sorted({2048, 8192, min(32768, args.context), args.context})
    path = DATA / ("benchmark-" + time.strftime("%Y%m%d-%H%M%S") + ".json")
    report = dict(chip=subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
                  ram_gib=psutil.virtual_memory().total/2**30, macOS=platform.mac_ver()[0], revision=REV,
                  context=args.context, quick=args.quick, joined=args.join, rows=[], complete=False)
    print(f"Results saved as each request finishes in {path}")
    save(path, report)
    for key in keys:
        with server(key, args.context, bench=True, join=args.join) as (proc, log):
            for target in sizes:
                size = min(target, args.context-512)
                print(f"{key.upper()} · about {size:,} input tokens")
                messages = [{"role": "user", "content": passage(size)}]
                for kind, count in [("writing", 64 if args.quick else 128), ("follow-up", 32)]:
                    answer, stats = sample(proc, log, messages, count)
                    report["rows"].append(dict(model=key, target=target, type=kind, **stats))
                    save(path, report)
                    messages.extend([dict(role="assistant", content=answer),
                                     dict(role="user", content="Reply with just the secret word from the beginning.")])
    report["complete"] = True
    report["result"] = recommendation(report["rows"], len(sizes))
    save(path, report)
    print(report["result"])
    if args.quick:
        print("Short smoke test only. Run without --quick to measure longer contexts.")
