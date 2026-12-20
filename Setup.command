#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
if [[ "$(uname -m)" != arm64 || "$(sw_vers -productVersion | cut -d. -f1)" -lt 15 ]]; then
    echo "Use an Apple Silicon Mac running macOS 15 or later, outside Rosetta."
    exit 1
fi
if ! xcode-select -p >/dev/null 2>&1 || ! xcrun --find clang++ >/dev/null 2>&1; then
    echo "Install Apple's Command Line Tools with xcode-select --install, then reopen Setup.command."
    exit 1
fi
mkdir -p .runtime
if [[ ! -x .runtime/uv ]]; then
    curl --fail --location --retry 3 --progress-bar -o .runtime/uv.tar.gz \
      https://github.com/astral-sh/uv/releases/download/0.14.0/uv-aarch64-apple-darwin.tar.gz
    echo '9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1  .runtime/uv.tar.gz' | shasum -a 256 -c -
    tar -xzf .runtime/uv.tar.gz -C .runtime --strip-components 1 uv-aarch64-apple-darwin/uv
fi
if [[ ! -x .runtime/venv/bin/python ]]; then
    .runtime/uv venv --python 3.12 --managed-python .runtime/venv
fi
exec .runtime/venv/bin/python -u install.py "$@"
