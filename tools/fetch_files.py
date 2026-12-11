"""Box step of GitHub mode: fetch the files of the listed documents and hand them to GitHub Actions.

No CDSCO host answers GitHub's runners (2026-12-11), so the box (Indian IP) fetches. PDF text and OCR run on GitHub Actions
(.github/workflows/text.yml), which reads the files from the GitHub Releases of this repo (decision 2026-11-11: PDF work runs
on runners, not on the box).

For each document of data/documents/*.jsonl (sections in family.DOC_SECTIONS order, FILES_SKIP left out) with no line in
data/files.jsonl yet:
  1. GET its download link: the answer is an <iframe> with the file's path on the site;
  2. GET the file, 2 s after each request; keep it as CACHE/<tag>/<num_id>.<ext> (tag = files-NN, NN = num_id // 1000);
  3. every BATCH files: upload them to the GitHub Release <tag>, then add a line per file to data/files.jsonl
     ({num_id, tag, asset, ext, bytes, sha256, file_url, last_modified, fetched} or {num_id, error}), commit and push it.
Stops on a 403 or 429 (lab rule: a person checks the site). Run it in its own clone of the repo (it commits and pushes).
Afterwards: mybucket sync CACHE cdsco/files (the lab keeps the files in the bucket).

  python tools/fetch_files.py [--cache DIR] [--max N] [--batch N]
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import family  # noqa: E402

SITE = "https://cdsco.gov.in"
REPO = os.environ.get("GH_REPO", "insightLegion/cdsco.gov.in-scraper")
UA = "s1d-labs scraper (https://github.com/s1d-labs)"
FILES = ROOT / "data" / "files.jsonl"
IFRAME = re.compile(r"""<iframe[^>]*\bsrc=['"]([^'"]+)['"]""", re.I)


def tag_of(num_id):
    return f"files-{int(num_id) // 1000:02d}"


def todo():
    """Documents to fetch, in section order, each num_id once."""
    done = {json.loads(line)["num_id"] for line in FILES.read_text().splitlines()} if FILES.exists() else set()
    out, seen = [], set(done)
    for s in family.DOC_SECTIONS:
        if s in family.FILES_SKIP:
            continue
        f = ROOT / "data" / "documents" / f"{s.replace('/', '--')}.jsonl"
        for d in map(json.loads, f.read_text().splitlines()) if f.exists() else []:
            if d["num_id"] not in seen:
                seen.add(d["num_id"])
                out.append(d)
    return out


def get(s, url, **kw):
    r = s.get(url, timeout=kw.pop("timeout", 120), **kw)
    time.sleep(2)
    if r.status_code in (403, 429):
        sys.exit(f"stop: HTTP {r.status_code} on {url} (lab rule: a person checks the site first)")
    return r


def fetch(s, doc, cache):
    """The line for data/files.jsonl, and the cached file (None when the site has no file)."""
    r = get(s, doc["url"])
    m = IFRAME.search(r.text) if r.status_code == 200 else None
    if not m:
        return {"num_id": doc["num_id"], "error": f"no file path (HTTP {r.status_code})"}, None
    src = m[1].strip()
    url = src if src.startswith("http") else SITE + quote(src if src.startswith("/") else "/" + src, safe="/()&,+=~-_.%")
    ext = (Path(src).suffix.lower().lstrip(".") or "bin")[:5]
    path = cache / tag_of(doc["num_id"]) / f"{doc['num_id']}.{ext}"
    path.parent.mkdir(parents=True, exist_ok=True)
    h, n = hashlib.sha256(), 0
    with s.get(url, timeout=600, stream=True) as f:
        if f.status_code in (403, 429):
            sys.exit(f"stop: HTTP {f.status_code} on {url}")
        if f.status_code != 200:
            time.sleep(2)
            return {"num_id": doc["num_id"], "file_url": url, "error": f"HTTP {f.status_code}"}, None
        with open(path, "wb") as out:
            for chunk in f.iter_content(1 << 16):
                out.write(chunk)
                h.update(chunk)
                n += len(chunk)
        last = f.headers.get("Last-Modified")
    time.sleep(2)
    line = {"num_id": doc["num_id"], "tag": tag_of(doc["num_id"]), "asset": path.name, "ext": ext, "bytes": n,
            "sha256": h.hexdigest(), "file_url": url, "last_modified": last,
            "fetched": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    return line, path


def publish(lines, paths):
    """Upload the files to their releases (made when missing), then add the lines to data/files.jsonl and push it."""
    for tag in sorted({p.parent.name for p in paths}):
        if subprocess.run(["gh", "release", "view", tag, "-R", REPO], capture_output=True).returncode:
            subprocess.run(["gh", "release", "create", tag, "-R", REPO, "--title", tag, "--notes",
                            f"Files of CDSCO documents with num_id {int(tag[6:]) * 1000} to {int(tag[6:]) * 1000 + 999}, as "
                            "cdsco.gov.in serves them. The list is data/files.jsonl; the text is in data/text/."], check=True)
        mine = [str(p) for p in paths if p.parent.name == tag]
        subprocess.run(["gh", "release", "upload", tag, "-R", REPO, "--clobber", *mine], check=True)
    with open(FILES, "a", encoding="utf-8") as f:
        f.writelines(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in lines)
    git = ["git", "-C", str(ROOT)]
    subprocess.run([*git, "add", str(FILES)], check=True)
    subprocess.run([*git, "commit", "-q", "-m", f"data: files of {len(lines)} documents (box)"], check=True)
    for _ in range(5):
        if subprocess.run([*git, "pull", "-q", "--rebase"]).returncode == 0 and subprocess.run([*git, "push", "-q"]).returncode == 0:
            return
        time.sleep(20)
    sys.exit("push failed 5 times")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=str(Path.home() / "cdsco-files"))
    ap.add_argument("--max", type=int, default=0, help="stop after N documents (0 = all)")
    ap.add_argument("--batch", type=int, default=50)
    a = ap.parse_args()
    cache, docs = Path(a.cache), todo()
    docs = docs[:a.max] if a.max else docs
    print(f"{len(docs)} documents to fetch", flush=True)
    s = requests.Session()
    s.headers["User-Agent"] = UA
    lines, paths = [], []
    for i, d in enumerate(docs, 1):
        try:
            line, path = fetch(s, d, cache)
        except requests.RequestException as e:          # the next run tries it again: no line is written
            print(f"{d['num_id']}: {type(e).__name__}", flush=True)
            time.sleep(30)
            continue
        lines.append(line)
        paths += [path] if path else []
        if len(lines) >= a.batch or i == len(docs):
            publish(lines, paths)
            print(f"{i}/{len(docs)} done; last {d['num_id']} {d.get('section')}", flush=True)
            lines, paths = [], []
    if lines:
        publish(lines, paths)


if __name__ == "__main__":
    main()
