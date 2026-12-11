#!/bin/sh
# GitHub mode, run on the box: GitHub's runners cannot reach cdscoonline.gov.in (timeouts, 2026-12-11); the box (Mumbai) can.
# Reads what is due (new months, the last 3 months, the sites list) into the clone of insightLegion/cdsco-data, then commits
# and pushes it. Use: tools/refresh_data.sh [DATA]   (DATA: the clone, default ~/work/cdsco-data)
set -e
DATA=${1:-$HOME/work/cdsco-data}
CODE=$(cd "$(dirname "$0")/.." && pwd)
git -C "$DATA" pull -q --ff-only
"${PYTHON:-$HOME/.venvs/cdsco/bin/python}" "$CODE/crawl.py" --github "$DATA" || echo "a list failed: its old file stays"
git -C "$DATA" add -A
git -C "$DATA" diff --cached --quiet || git -C "$DATA" commit -qm "records of $(date -u +%F) (box)"
git -C "$DATA" push -q
