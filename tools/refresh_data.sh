#!/bin/sh
# GitHub mode, run on the box (Indian IP): no CDSCO host answers GitHub's runners (2026-12-11). Run it from its own clone
# (~/work/cdsco-fetch): it pulls, commits and pushes. Weekly from cron:
#   17 3 * * 1 flock -n /tmp/cdsco-refresh.lock $HOME/work/cdsco-fetch/tools/refresh_data.sh >> $HOME/cdsco-files/refresh.log 2>&1
# Reads what is due into data/ (new and recent months and years, sites, device lists, document lists), fetches the files of
# new documents, then pushes. The files and the whole device rows (with phone numbers) go to the bucket too.
# A 403 or 429 from the site writes $FILES/STOP and later runs do nothing until a person checks the site and removes it.
set -e
CODE=$(cd "$(dirname "$0")/.." && pwd)
FILES=$HOME/cdsco-files
PY=${PYTHON:-$HOME/.venvs/cdsco/bin/python}
[ -e "$FILES/STOP" ] && { echo "$(date -u +%FT%TZ) stopped: $(cat "$FILES/STOP")"; exit 0; }
echo "$(date -u +%FT%TZ) refresh"
mkdir -p "$FILES/devices-raw"
git -C "$CODE" pull -q --rebase
RAW_DIR="$FILES/devices-raw" "$PY" "$CODE/crawl.py" --github "$CODE/data" 2> "$FILES/refresh.err" \
    || echo "a list failed: its old file stays"
tail -1 "$FILES/refresh.err"
if grep -q "'http_40[3]'\|'http_429'" "$FILES/refresh.err"; then
    echo "the site answered 403 or 429 on $(date -u +%F): see refresh.err" > "$FILES/STOP"
fi
git -C "$CODE" add data
git -C "$CODE" diff --cached --quiet || git -C "$CODE" commit -qm "data: records of $(date -u +%F) (box)"
for i in 1 2 3 4 5; do
    git -C "$CODE" pull -q --rebase && git -C "$CODE" push -q && break
    sleep $((i * 10))
done
if [ ! -e "$FILES/STOP" ]; then                     # files of new documents, to the releases (it pushes by itself)
    out=$(cd "$CODE" && "$PY" tools/fetch_files.py 2>&1) || true
    echo "$out" | tail -2
    if echo "$out" | grep -q "^stop: HTTP"; then echo "$out" | grep "^stop: HTTP" > "$FILES/STOP"; fi
fi
mybucket sync "$FILES" cdsco > /dev/null                 # the files, device answers and logs (bucket rule)
