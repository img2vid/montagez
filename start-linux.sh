#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
. .venv/bin/activate
python -c 'import toml,colorama' >/dev/null 2>&1 || python -m pip install -r requirements.txt
exec python studio.py
