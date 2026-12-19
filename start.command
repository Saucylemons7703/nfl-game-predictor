#!/bin/bash
# Double-click this file on your Mac to start the app and open your browser.
set -e
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi

# Install only on the first run or after requirements.txt changes.
if [ ! -f .venv/installed-requirements.txt ] || ! cmp -s requirements.txt .venv/installed-requirements.txt; then
    .venv/bin/python -m pip install -r requirements.txt
    cp requirements.txt .venv/installed-requirements.txt
fi

exec .venv/bin/python -m streamlit run app.py --server.headless false
