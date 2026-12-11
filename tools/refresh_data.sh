#!/bin/sh
# GitHub mode, run on the box (Indian IP): no CDSCO host answers GitHub's runners (2026-12-11).
# Reads what is due (new months, the last 3 months, the sites list) into data/ of this repo, then commits and pushes data/.
set -e
CODE=$(cd "$(dirname "$0")/.." && pwd)
git -C "$CODE" pull -q --ff-only
"${PYTHON:-$HOME/.venvs/cdsco/bin/python}" "$CODE/crawl.py" --github "$CODE/data" || echo "a list failed: its old file stays"
git -C "$CODE" add data
git -C "$CODE" diff --cached --quiet || git -C "$CODE" commit -qm "data: records of $(date -u +%F) (box)"
git -C "$CODE" push -q
