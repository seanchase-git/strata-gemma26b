"""On-device two-process cache test. Run with PYTHONPATH=. .runtime/venv/bin/python tests/cache_smoke.py q8"""
import json
import os
import sys
import uuid
from urllib.error import HTTPError
from urllib.request import Request

import benchmark
import gemma
from cache_policy import maintain


def slot(name, action):
    req = Request(gemma.URL + "/slots/0?action=" + action,
                  json.dumps({"filename": name}).encode(),
                  {"Content-Type": "application/json", "Origin": gemma.URL})
    try:
        with gemma.HTTP.open(req, timeout=120) as response:
            return json.load(response)
    except HTTPError as exc:
        raise RuntimeError(exc.read()[:500]) from exc


def run(key):
    name = "chat-" + uuid.uuid4().hex + ".bin"
    folder = gemma.DATA / "snapshots" / key / "65536"
    chat = [dict(role="user", content=benchmark.passage(1536))]
    with gemma.ownership():
        try:
            with gemma.server(key, 65536) as (proc, log):
                answer, first = benchmark.sample(proc, log, chat, 64)
                print(slot(name, "save"))
                chat.extend([dict(role="assistant", content=answer),
                             dict(role="user", content="Reply with just the secret word from the beginning.")])
                live, second = benchmark.sample(proc, log, chat, 16)
            with gemma.server(key, 65536) as (proc, log):
                print(slot(name, "restore"))
                restored, third = benchmark.sample(proc, log, chat, 16)
                print(slot(name, "delete"))
                assert not (folder / name).exists()
                try:
                    benchmark.request([dict(role="user", content=benchmark.passage(67000))], 32)
                except HTTPError as e:
                    assert e.code in (400, 413, 422), e.code
                    print("Overlong request rejected", e.code)
                else:
                    raise AssertionError("Overlong request accepted")
            assert first["recall"] and second["recall"] and third["recall"]
            assert live == restored
            assert min(second["cached"], third["cached"]) >= first["prompt"] + first["output"] - 2
        finally:
            maintain(folder, name, delete=True)


if __name__ == "__main__":
    os.umask(0o077)
    run(sys.argv[1])
