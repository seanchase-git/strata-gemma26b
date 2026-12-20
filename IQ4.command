#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ ! -x .runtime/venv/bin/python ]]; then
    echo "Double-click Setup.command first."
    exit 1
fi
exec .runtime/venv/bin/python -u gemma.py chat --model iq4 "$@"
