"""One foreground owner for the local chat server or a benchmark."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import fcntl
import json
import os
import signal
import socket
import subprocess as sp
import sys
import time
from urllib.request import build_opener, ProxyHandler
from urllib.error import URLError

from guard import Guard, shutdown
from models import ASSISTANTS, DATA, ENGINE, MODELS, POLY, PORT, RUN, assistant, build_id, installed, save

URL = f"http://127.0.0.1:{PORT}"
HTTP = build_opener(ProxyHandler({}))
STOP = DATA / "stop"
SYSTEM = DATA / "system.txt"
LOCK = DATA / "session.lock"


def config(key, path, context, bench=False, cap=7168, window=1, swaps=None):
    profile = DATA / ("bench" if bench else "chat") / key
    args = ["--model", str(path), "--max-context", str(context),
            "--expert-profile", str(profile / "experts.txt"), "--prompt-batch", "512",
            "--metal-memory", "balanced", "--max-vram-mib", str(cap), "--stage-mib", "128",
            "--ram-experts-mib", "256", "--pool-uncached", "--swap-adaptive",
            "--window", "1", "--no-draft", "--lookup", "0", "--tail-skip", "0",
            "--skip-weight", "0", "--prompt-cache", "2", "--prompt-cache-every", "0", "--kv", "fp16", "--conversation-cache-mib", "0"]
    # Reduce churn on a 16 GiB machine. Q8 in particular pays heavily for
    # speculative pulls from the SSD when the router guesses incorrectly.
    if swaps is not None or key == "q8":
        args += ["--expert-swaps", str(8 if swaps is None else swaps)]
    if window != 1:
        if window not in (2, 3, 4):
            raise ValueError("Invalid MTP window")
        args[args.index("--window")+1] = str(window)
        args.remove("--no-draft")
        args += ["--draft-model", str(assistant(key)), "--mtp-window", str(window)]
    return dict(exe=str(ENGINE), args=args, cwd=str(POLY / "engine"),
                tokenizer=str(RUN / key / "tokenizer"), model_name=f"gemma-4-26b-a4b-{key}",
                log=str(profile / "engine.log"), lib_dirs=[], port=PORT, host="127.0.0.1",
                backend="metal", arch="gemma4", mtp=window > 1, drafting="mtp" if window > 1 else "off", parallel=1, reasoning_effort="none",
                drop_oldest=False, truncate_middle=False, fit_max_tokens=False,
                open_browser=False, lazy_load=False, idle_unload_s=0)


def daily(key, context, baseline):
    if baseline:
        return {}
    options = {}
    if key in ASSISTANTS and (RUN / key / "assistant.gguf").exists():
        options["window"] = 2 if key == "q8" else 4
    if SYSTEM.is_file():
        options["prefix_dir"] = DATA / "prefixes" / key / str(context)
    return options


def stop():
    with LOCK.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            print("Gemma is already stopped.")
            return
        except BlockingIOError:
            if not (DATA / "running").exists():
                raise RuntimeError("Setup is running. No server to stop.")
            STOP.touch()
            for _ in range(180):
                time.sleep(.25)
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    print("Gemma stopped.")
                    return
                except BlockingIOError:
                    pass
            raise RuntimeError("Still stopping. Check the Gemma window.")


@contextmanager
def ownership():
    with LOCK.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError(f"Gemma is busy. Open {URL} or run Stop.command first.") from None
        STOP.unlink(missing_ok=True)
        marker = DATA / "running"
        marker.touch()
        try:
            yield
        finally:
            marker.unlink(missing_ok=True)
            STOP.unlink(missing_ok=True)


def check(proc):
    proc.guard.check()
    if STOP.exists():
        raise KeyboardInterrupt
    if proc.poll() is not None:
        raise RuntimeError(f"Engine stopped. See {RUN / 'server.log'} and the engine log in {DATA}.")


@contextmanager
def server(key, context, bench=False, join=False, window=1, prefetch=None, swaps=None, budget=7168, expert_profile=None, batch=512, prefix_dir=None):
    # Wired allocations can outlive the previous process by a few seconds.
    # Recheck the full guard before the next benchmark. Never raise its cap.
    for attempt in range(11):
        try:
            guard = Guard()
            break
        except RuntimeError:
            if not bench or attempt == 10 or STOP.exists():
                raise
            time.sleep(1)
    guard.cap = min(guard.cap, budget)
    cfg = config(key, installed(key), context, bench, guard.cap, window, swaps)
    if bench:
        args = cfg["args"]
        if expert_profile:
            args[args.index("--expert-profile")+1] = str(expert_profile)
        args[args.index("--prompt-batch")+1] = str(batch)
    if prefix_dir is not None:
        prefix_dir.mkdir(parents=True, exist_ok=True)
        cfg["args"].extend(["--shared-prefix-mib", "384", "--shared-prefix-dir", str(prefix_dir)])
    if not bench:
        snapshots = DATA / "snapshots" / key / str(context)
        snapshots.mkdir(parents=True, exist_ok=True)
        cfg["slot_save_path"] = str(snapshots)
    log = RUN / "server.log"
    engine_log = Path(cfg["log"])
    engine_log.parent.mkdir(exist_ok=True, parents=True)
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", PORT))
        except OSError:
            raise RuntimeError(f"Port {PORT} is busy. The existing service was left alone.") from None
    engine_log.write_text("")
    filename = RUN / "server.json"
    save(filename, cfg)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("STRATA_", "POLYSTRATA_", "GEMMA_", "PYTHONPATH", "PYTHONHOME"))}
    # Match the pinned engine's 16 GiB prefill workspace even on larger test Macs.
    env["STRATA_METAL_MAX_READ_MIB"] = "256"
    if not bench and SYSTEM.is_file():
        env["GEMMA_SYSTEM_FILE"] = str(SYSTEM)
    if prefetch is False or (prefetch is None and key == "q8"):
        env["GEMMA_DEMAND_ONLY"] = "1"
    if join:
        env["GEMMA_JOIN_READS"] = "1"
    cmd = [sys.executable, "-u", "-m", "serve.server", "--engine", "strata",
           "--config", str(filename), "--host", "127.0.0.1", "--port", str(PORT)]
    print(f"Loading Gemma 26B · {key.upper()} · {context:,} tokens · Metal budget {guard.cap} MiB…")
    with log.open("w") as output:
        proc = sp.Popen(cmd, cwd=POLY / "terminal", env=env, stdout=output, stderr=sp.STDOUT,
                        start_new_session=True, stdin=sp.DEVNULL)
        proc.guard = guard
        try:
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline:
                check(proc)
                try:
                    with HTTP.open(URL + "/health", timeout=2) as r:
                        info = json.load(r)
                    if info.get("loaded") and info.get("model") == cfg["model_name"] and info.get("max_context") == context:
                        break
                except (URLError, TimeoutError, ConnectionError):
                    pass
                time.sleep(.4)
            else:
                raise RuntimeError(f"Startup timed out. See {log}.")
            yield proc, engine_log
        finally:
            shutdown(proc)


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["chat", "stop", "bench"])
    p.add_argument("--model", choices=MODELS)
    p.add_argument("--context", choices=[16384, 32768, 65536], type=int, default=65536)
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--baseline", action="store_true", help="chat without drafting or shared prefix cache")
    p.add_argument("--quick", action="store_true", help="short benchmark only")
    p.add_argument("--join", action="store_true", help="test coalesced gate/up reads")
    p.add_argument("--mtp-window", type=int, choices=(1, 2, 3, 4), default=1)
    p.add_argument("--prefetch", action=argparse.BooleanOptionalAction)
    p.add_argument("--swaps", type=int, choices=(0, 4, 8, 16))
    p.add_argument("--budget", type=int, choices=(6144, 6656, 7168), default=7168)
    p.add_argument("--fiction", action="store_true")
    p.add_argument("--long", action="store_true")
    p.add_argument("--mid", action="store_true", help="test about 32K tokens at configured capacity")
    args = p.parse_args()
    if args.baseline and args.action != "chat":
        p.error("--baseline applies to chat")
    if sum((args.quick, args.long, args.mid, args.fiction)) > 1:
        p.error("Choose one benchmark workload")
    if args.action != "bench" and (args.mtp_window != 1 or args.prefetch is not None or args.swaps is not None
                                    or args.budget != 7168 or args.fiction or args.long or args.mid):
        p.error("Experimental options require bench")
    DATA.mkdir(parents=True, exist_ok=True)
    if args.action == "stop":
        return stop()
    if not (RUN / "default.json").exists():
        raise RuntimeError("Run Setup.command first.")
    setup = json.loads((RUN / "default.json").read_text())
    if setup.get("build") != build_id() or not ENGINE.is_file():
        raise RuntimeError("This checkout changed. Run Setup.command to update the local engine.")
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, signal.default_int_handler)
    with ownership():
        if args.action == "bench":
            from benchmark import measure
            return measure(args, server)
        key = args.model or setup["model"]
        with server(key, args.context, join=args.join, **daily(key, args.context, args.baseline)) as (proc, _):
            print(f"Chat is ready at {URL}. Leave this window open. Stop.command releases memory.")
            if not args.no_browser:
                browser = ["-a", "Safari"] if (RUN / "use-safari").exists() else []
                sp.run(["/usr/bin/open", *browser, URL], check=True)
            while True:
                check(proc)
                time.sleep(.3)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
    except (RuntimeError, OSError, ValueError) as exc:
        sys.exit(str(exc))
