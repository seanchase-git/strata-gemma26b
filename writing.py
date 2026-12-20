"""Create a shuffled, paired fiction comparison using the two installed GGUFs."""
import json
import os
import random
import time
from urllib.request import Request

from benchmark import guarded
from gemma import DATA, HTTP, URL, check, ownership, server
from models import save

PROMPTS = {
    "Kitchen": """Write a 180–220 word scene in close third person. At two in the morning, two estranged sisters are dividing their mother's kitchen after the funeral. Both want the dented measuring cup. Nobody may say why. Let their different voices and what they do with their hands carry the history. End with an action that changes how we understand one sister.""",
    "River": """Write 180–220 words of lyrical high fantasy. An old ferryman takes a bride across a river that collects one memory as its fare. He recognizes her halfway across. Give the language a distinctive cadence, make the magic legible through action, and let a choice cost him something specific. Keep us in the boat.""",
    "Orchard": """Continue in this exact narrator's voice for 180–220 words without repeating the opening. Keep it funny and let a real danger develop. The narrator is lying to protect someone. Opening — 'On the third morning the mayor came to have me hanged, I offered him a peach. This was discourteous. He had brought his own.'""",
    "Station": """Write a complete 300–360 word miniature science-fiction story. A station mechanic stranded outside the hull has four minutes of air. Her apprentice is inside. Their radios only let them hear one another for two seconds each minute. Plant a small practical detail early, let a plausible mistake make things worse, then pay off that detail in a surprising but physically coherent ending. Keep both characters active."""
}
SEEDS = (127, 391, 947)
SAMPLING = dict(temperature=0.9, top_p=0.95, top_k=64, reasoning_effort="none")


def collect(out):
    out.mkdir(parents=True, exist_ok=False)
    keymap = {}
    rng = random.SystemRandom()
    for title in PROMPTS:
        for seed in SEEDS:
            keymap[f"{title}-{seed}"] = rng.choice(["q8", "qat"])
    save(out/"answer-key.json", keymap)
    with ownership():
        for key in ("q8", "qat"):
            with server(key, 65536, bench=True) as (proc, log):
                for title, prompt in PROMPTS.items():
                    for seed in SEEDS:
                        check(proc)
                        case = f"{title}-{seed}"
                        side = "A" if keymap[case] == key else "B"
                        print(key, case, flush=True)
                        limit = 832 if title == "Station" else 544
                        body = dict(messages=[dict(role="user", content=prompt+" Return only the fiction. No title.")],
                                    seed=seed, max_tokens=limit, stream=False, **SAMPLING)
                        req = Request(URL + "/v1/chat/completions", json.dumps(body).encode(),
                                      {"Content-Type": "application/json"})
                        def generate():
                            with HTTP.open(req, timeout=1800) as r:
                                return json.load(r)
                        result, _, _ = guarded(proc, generate)
                        choice = result["choices"][0]
                        content = choice["message"]["content"]
                        if not content:
                            raise RuntimeError("Missing story")
                        save(out/f"{case}-{side}.json", dict(text=content, finish=choice["finish_reason"],
                                                            tokens=result["usage"]["completion_tokens"]))
    book = ["# Fiction comparison", "Read both letters before checking answer-key.json. A and B change for each pair."]
    for title, prompt in PROMPTS.items():
        book.extend(["## " + title, prompt])
        for seed in SEEDS:
            for side in "AB":
                sample = json.loads((out/f"{title}-{seed}-{side}.json").read_text())
                book.extend([f"### {title} {seed} · {side}", sample["text"]])
    (out/"stories.md").write_text("\n\n".join(book)+"\n")
    print(out/"stories.md")


if __name__ == "__main__":
    os.umask(0o077)
    collect(DATA / time.strftime("writing-%Y%m%d-%H%M%S"))
