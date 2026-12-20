"""Pinned model sources and machine-local storage."""
import hashlib
import json
import os
from pathlib import Path
from dataclasses import dataclass

ROOT = Path(__file__).resolve().parent
RUN = ROOT / ".runtime"
POLY = RUN / "poly"
DATA = Path.home() / "Library/Application Support/StrataGemma26B"
ENGINE = RUN / "metal/strata-poly"
PORT = 8765
REV = "5a39517351373ec01d7db772089bea0608e41509"


@dataclass(frozen=True)
class Model:
    repo: str
    revision: str
    name: str
    size: int
    digest: str

    @property
    def url(self):
        return f"https://huggingface.co/{self.repo}/resolve/{self.revision}/{self.name}?download=true"


MODELS = {
    "q8": Model("bartowski/google_gemma-4-26B-A4B-it-GGUF",
                "10f3b41bcf8d3047f4e136e7197ffc2dd1654c9d",
                "google_gemma-4-26B-A4B-it-Q8_0.gguf", 26859861120,
                "1bb7fdb37fbd542ba972b3eb83ae87752bb9063aff560402e0e2f64235c85226"),
    "iq4": Model("bartowski/google_gemma-4-26B-A4B-it-GGUF",
                 "10f3b41bcf8d3047f4e136e7197ffc2dd1654c9d",
                 "google_gemma-4-26B-A4B-it-IQ4_XS.gguf", 14205004928,
                 "86f0f6ca5f622bca4506f7849eee3459d0cac867b919630132145efd452ee8b9"),
    "qat": Model("google/gemma-4-26B-A4B-it-qat-q4_0-gguf",
                 "d1c082be9cf3c8a514acf63b8761f4b41935842e",
                 "gemma-4-26B_q4_0-it.gguf", 14439363584,
                 "3eca3b8f6d7baf218a7dd6bba5fb59a56ee25fe2d567b6f5f589b4f697eca51d"),
}


def save(path, data):
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(path):
    st = path.stat()
    return dict(path=str(path), size=st.st_size, mtime=st.st_mtime_ns, inode=st.st_ino)


def installed(key):
    receipt = RUN / key / "verified.json"
    if receipt.is_file():
        data = json.loads(receipt.read_text())
        model = Path(data["path"])
        if (model.is_file() and data == dict(identity(model), digest=MODELS[key].digest)
                and data["size"] == MODELS[key].size and (receipt.parent / "tokenizer/chat_template.jinja").is_file()):
            return model
    raise RuntimeError(f"Run Setup.command --model {key} to install or reverify {key.upper()}.")

def build_id():
    """Invalidate stale compiled patches and copied assets after git pull."""
    h = hashlib.sha256(REV.encode())
    for path in [ROOT/"install.py", ROOT/"Setup.command", ROOT/"cache_policy.py",
                 ROOT/"patches/gemma.patch", *sorted((ROOT/"web").glob("gemma.*"))]:
        h.update(path.read_bytes())
    return h.hexdigest()


# Separate releases with identical upstream filenames. Hashes from the pinned
# PolyStrata terminal/setup.py catalog. Keep them outside the target registry.
ASSISTANTS = {
    "q8": Model("unsloth/gemma-4-26B-A4B-it-GGUF", "main",
                "MTP/mtp-gemma-4-26B-A4B-it-Q8_0.gguf", 461766816,
                "6326fb9f5e487aa8dcdd313a091e3c67724cb2a666ec3b7d2895b5b26d93ed1b"),
    "qat": Model("unsloth/gemma-4-26B-A4B-it-qat-GGUF", "main",
                 "MTP/mtp-gemma-4-26B-A4B-it-Q8_0.gguf", 461785600,
                 "75f58e20c32281d1adc086c0569d53f147e8d81a7b8493cf4a73a028415f67af"),
}


def assistant(key):
    if key not in ASSISTANTS:
        raise ValueError(f"No assistant configured for {key.upper()}")
    m = ASSISTANTS[key]
    path = RUN / key / "assistant.gguf"
    if not path.is_file() or path.stat().st_size != m.size or sha(path) != m.digest:
        raise RuntimeError(f"Missing or invalid {key} assistant. Run .runtime/venv/bin/python install.py --assistants")
    return path
