"""Build a private, pinned Metal runtime. Only setup needs the network."""
import argparse
import fcntl
from pathlib import Path
import shutil
import subprocess as sp
import sys
import zipfile

from cache_policy import cache_template
from models import ASSISTANTS, DATA, MODELS, POLY, REV, ROOT, RUN, build_id, identity, save, sha


def run(*args, **kwargs):
    sp.run(args, check=True, **kwargs)


def download(path, url, digest, size=None):
    if path.exists():
        if (size is None or path.stat().st_size == size) and sha(path) == digest:
            return
        raise RuntimeError(f"Checksum mismatch. Move {path} aside before retrying.")
    part = path.with_suffix(path.suffix + ".part")
    have = part.stat().st_size if part.exists() else 0
    if size and shutil.disk_usage(path.parent).free < size - have + 4 * 2**30:
        raise RuntimeError(f"Need {(size-have)/1e9:.1f} GB plus 4 GiB free for {path.name}.")
    if not size or have < size:
        run("curl", "--fail", "--location", "--retry", "4", "--progress-bar",
            "--continue-at", "-", "--output", part, url)
    if size and part.stat().st_size < size:
        raise RuntimeError("Partial download saved. Run Setup.command again to resume.")
    if (size and part.stat().st_size != size) or sha(part) != digest:
        bad = part.with_suffix(".invalid")
        part.replace(bad)
        raise RuntimeError(f"Checksum mismatch. Quarantined {bad}. Retry Setup.command.")
    part.replace(path)


def build():
    print("Preparing the pinned PolyStrata engine…")
    git = ["git", "-C", POLY]
    if not (POLY / ".git").exists():
        run("git", "init", "-q", POLY)
    if sp.run([*git, "cat-file", "-e", REV], stderr=sp.DEVNULL).returncode:
        run(*git, "fetch", "--depth=1", "https://github.com/simplexai-labs/PolyStrata.git", REV)
    patch = ROOT / "patches/gemma.patch"
    # Restore only our generated, disposable dependency checkout.
    run(*git, "checkout", "-q", "--force", "--detach", REV)
    run(*git, "apply", "--whitespace=error", patch)
    shutil.copyfile(ROOT / "cache_policy.py", POLY / "terminal/serve/gemma_cache.py")
    for asset in (ROOT / "web").iterdir():
        if asset.suffix in {".html", ".css", ".js", ".svg"}:
            shutil.copyfile(asset, POLY / "terminal/serve/web" / asset.name)
    run(RUN / "uv", "pip", "install", "--python", sys.executable,
        "-r", POLY / "terminal/requirements.txt", "-r", POLY / "terminal/requirements-build.txt")
    download(RUN / "metal.zip", "https://developer.apple.com/metal/cpp/files/metal-cpp_26.zip",
             "4df3c078b9aadcb516212e9cb03004cbc5ce9a3e9c068fa3144d021db585a3a4")
    if not (RUN / "metal-cpp/Metal/Metal.hpp").exists():
        with zipfile.ZipFile(RUN / "metal.zip") as z:
            z.extractall(RUN)
    print("Compiling for this Mac…")
    tools = RUN / "venv/bin"
    run(tools / "cmake", "-G", "Ninja", "-S", POLY / "engine/metal", "-B", RUN / "metal",
        "-DSTRATA_METAL_POLY=ON", "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_MAKE_PROGRAM={tools / 'ninja'}", f"-DMETAL_CPP_DIR={RUN / 'metal-cpp'}")
    run(tools / "ninja", "-C", RUN / "metal", "-j", "4", "strata-poly")


def prepare(key):
    m = MODELS[key]
    path = DATA / "models" / m.name
    local = Path.home() / ".lmstudio/models" / m.repo / m.name
    if key == "iq4" and (Path.home() / "Models/gemma4-26b" / m.name).is_file():
        local = Path.home() / "Models/gemma4-26b" / m.name
    if not path.exists() and local.is_file() and local.stat().st_size == m.size:
        print(f"Checking existing {key.upper()} weights…")
        if sha(local) == m.digest:
            path = local
    if path != local:
        print(f"Installing and verifying {m.name} ({m.size/1e9:.1f} GB)…")
        download(path, m.url, m.digest, m.size)
    pack = RUN / key
    run(sys.executable, POLY / "terminal/tools/strata_tokenizer.py", "--gguf", path, "--out", pack)
    tpl = pack / "tokenizer/chat_template.jinja"
    tpl.write_text(cache_template(tpl.read_text()))
    save(pack / "verified.json", dict(identity(path), digest=m.digest))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=[*MODELS, "both"], default="both")
    parser.add_argument("--assistants", action="store_true", help="only fetch optional MTP weights")
    args = parser.parse_args()
    if args.assistants:
        if args.model != "both" and args.model not in ASSISTANTS:
            parser.error("No assistant configured for this model")
        for key, model in ASSISTANTS.items():
            if args.model in ("both", key):
                (RUN/key).mkdir(exist_ok=True)
                download(RUN/key/"assistant.gguf", model.url, model.digest, model.size)
        return
    chip = sp.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
    ram = int(sp.check_output(["sysctl", "-n", "hw.memsize"]))
    print(f"{chip} · {ram/2**30:g} GiB unified memory")
    if ram < 16 * 2**30:
        raise RuntimeError("This build targets Macs with at least 16 GiB.")
    (DATA / "models").mkdir(parents=True, exist_ok=True)
    with (DATA / "session.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        (RUN / "default.json").unlink(missing_ok=True)
        build()
        for key in ("q8", "qat") if args.model == "both" else [args.model]:
            prepare(key)
        default = "q8" if args.model == "both" else args.model
        save(RUN / "default.json", {"model": default, "build": build_id()})
    print("Ready. Double-click Gemma.command to start.")


if __name__ == "__main__":
    try:
        main()
    except BlockingIOError:
        sys.exit("Close the running Gemma session before setup.")
    except (RuntimeError, OSError, sp.CalledProcessError) as exc:
        sys.exit(f"Setup stopped. {exc}")
