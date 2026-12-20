"""On-device check with isolated chat files and two engine starts."""
import json
import os
from pathlib import Path
import tempfile
import time
import uuid
from unittest.mock import patch
from urllib.request import Request

from cache_smoke import slot
import benchmark
import gemma
from writing import PROMPTS


def run():
    system = gemma.SYSTEM.read_text(encoding="utf-8-sig")
    assert system.strip()
    checkpoint = "chat-" + uuid.uuid4().hex + ".bin"
    with gemma.ownership(), tempfile.TemporaryDirectory(dir=gemma.RUN) as folder:
        root = Path(folder)
        with patch.object(gemma, "DATA", root):
            for i in range(2):
                with gemma.server("q8", 65536, window=2, prefix_dir=root/"prefix") as (proc, log):
                    req = Request(gemma.URL+"/gemma/system", b"{}", {"Content-Type":"application/json", "Origin":gemma.URL})
                    with gemma.HTTP.open(req, timeout=5) as response:
                        assert json.load(response)["prompt"] == system
                    for name in (["Kitchen", "River"] if i == 0 else ["Orchard"]):
                        messages = [dict(role="system", content=system), dict(role="user", content=PROMPTS[name])]
                        answer, row = benchmark.sample(proc, log, messages, 32)
                        print(name, row, flush=True)
                        if name != "Kitchen":
                            assert row["cached"] >= 3000, "No system prompt reuse"
                        if name == "River":
                            print(slot(checkpoint, "save"))
                            previous = messages + [dict(role="assistant", content=answer),
                                                   dict(role="user", content="Continue.")]
                        if i:
                            messages += [dict(role="assistant", content=answer), dict(role="user", content="Continue.")]
                            _, follow = benchmark.sample(proc, log, messages, 32)
                            print("follow", follow)
                            assert follow["cached"] >= row["prompt"]+row["output"]-8
                    if i:
                        print(slot(checkpoint, "restore"))
                        _, restored = benchmark.sample(proc, log, previous, 32)
                        print("restored", restored)
                        assert restored["cached"] > 3650
                    print("Prefix files", [f.stat().st_size for f in (root/"prefix").glob("*")])
                time.sleep(5)


if __name__ == "__main__":
    os.umask(0o077)
    run()
