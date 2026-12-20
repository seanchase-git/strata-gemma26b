"""Exact-prefix rendering and bounded, disposable local Gemma state."""
from pathlib import Path
import re

SNAPSHOT = re.compile(r"chat-[0-9a-f]{32}\.bin")
LIMIT = 4 * 2**30


def cache_template(text):
    # A decoded answer starts after an empty thinking channel. The stock
    # template omits it from history, invalidating the cached answer's prefix.
    anchor = "{%- if thinking_text and thinking_gate -%}"
    if text.count(anchor) != 1:
        raise ValueError("Unexpected Gemma chat template. Refusing to alter it.")
    insertion = r"""{%- if role == 'model' and not enable_thinking and not thinking_text
        and not message.get('tool_calls') and not continue_same_model_turn -%}
        {{- '<|channel>thought\n<channel|>' -}}
    {%- endif -%}
    """
    if insertion + anchor in text:
        return text
    return text.replace(anchor, insertion + anchor)


def snapshots(root):
    for path in root.glob("*/*/chat-*.bin"):
        if (SNAPSHOT.fullmatch(path.name) and path.parent.name in {"16384", "32768", "65536"}
                and path.parent.parent.name in {"q8", "qat", "iq4"}
                and not any(p.is_symlink() for p in (path, path.parent, path.parent.parent))
                and path.is_file()):
            yield path


def maintain(folder, name, delete=False, limit=LIMIT):
    if not isinstance(name, str) or not SNAPSHOT.fullmatch(name):
        raise ValueError("Invalid snapshot name")
    files = list(snapshots(Path(folder).parent.parent))
    if delete:
        for path in files:
            if path.name == name:
                path.unlink(missing_ok=True)
        return
    total = 0
    for path in sorted(files, key=lambda p: p.stat().st_mtime_ns, reverse=True):
        size = path.stat().st_size
        if total + size > limit:
            path.unlink(missing_ok=True)
        else:
            total += size
