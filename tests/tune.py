"""Controlled SSD/cache probes. Run with PYTHONPATH=. .runtime/venv/bin/python tests/tune.py"""
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

import benchmark
import gemma
from models import DATA, RUN, build_id, save
from writing import PROMPTS


def run():
    if json.loads((RUN/"default.json").read_text())["build"] != build_id():
        raise RuntimeError("Run Setup.command first")
    report = DATA / time.strftime("tune-%Y%m%d-%H%M%S.json")
    rows = []
    for key, variants in [
        ("q8", [{}, {"window": 2},
                {"join": True}, {"swaps": 0}, {"prefetch": True},
                {"budget": 6656}, {"batch": 256}]),
        ("qat", [{}, {"prefetch": False}])
    ]:
        for variant in variants:
            opts = dict(context=65536) | variant
            print(key, opts, flush=True)
            with tempfile.TemporaryDirectory(dir=RUN) as tmp:
                source = DATA / "bench" / key / "experts.txt"
                profile = Path(tmp) / "experts.txt"
                if source.exists():
                    shutil.copyfile(source, profile)
                with gemma.server(key, bench=True, expert_profile=profile, **opts) as (proc, log):
                    messages = [dict(role="user", content=PROMPTS["River"])]
                    _, row = benchmark.sample(proc, log, messages, 80)
                    row.pop("recall")
                    rows.append(dict(model=key, options=opts, **row))
                    print(json.dumps(rows[-1]), flush=True)
                    save(report, dict(complete=False, rows=rows))
                time.sleep(3)
    save(report, dict(complete=True, rows=rows))


if __name__ == "__main__":
    os.umask(0o077)
    with gemma.ownership():
        run()
