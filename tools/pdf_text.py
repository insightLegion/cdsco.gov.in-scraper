"""PDF text and OCR of the fetched documents. It runs on a GitHub runner (text.yml), not on a box (decision 2026-11-11).

For each PDF of data/files.jsonl in this shard (int(num_id) % SHARDS == SHARD) with no data/text/<tag>/<num_id>.json yet:
download it from the GitHub Release <tag> of this repo, check its sha256, read its text with `pdftotext -layout`; when the
text has fewer than 200 characters a page (a scan), read each page again with tesseract (300 dpi grey image, English, one
page per CPU). Writes data/text/<tag>/<num_id>.txt.gz (pages separated by form feeds) and data/text/<tag>/<num_id>.json
({num_id, pages, chars, ocr, engine, sha256} or {num_id, error}).

Needs `apt install poppler-utils tesseract-ocr`.
  python tools/pdf_text.py [--shard I --shards N] [--max-minutes M]    starts no new file after M minutes (default 300)
"""
import argparse
import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPO = os.environ.get("GITHUB_REPOSITORY", "insightLegion/cdsco.gov.in-scraper")
MIN_CHARS = 200          # a text page holds ~2,000 characters; less than this a page = a scan


def run(*cmd, **kw):
    return subprocess.run(cmd, capture_output=True, check=True, **kw)


def pages_of(pdf):
    out = run("pdfinfo", str(pdf), text=True).stdout
    return int(next(x.split()[-1] for x in out.splitlines() if x.startswith("Pages:")))


def ocr(pdf, pages):
    """Text of a scan, page by page: each worker makes one page image and reads it (little disk for a big scan)."""
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}           # one page per CPU, not 4 threads per page

    def page(i):
        with tempfile.TemporaryDirectory() as d:
            run("pdftoppm", "-r", "300", "-gray", "-png", "-singlefile", "-f", str(i), "-l", str(i), str(pdf), f"{d}/p")
            return subprocess.run(["tesseract", f"{d}/p.png", "-", "-l", "eng"], capture_output=True, text=True, env=env).stdout

    with ThreadPoolExecutor(os.cpu_count() or 2) as ex:
        return "\f".join(ex.map(page, range(1, pages + 1)))


def text_of(pdf):
    """(text, meta) of one PDF."""
    pages = pages_of(pdf)
    text = run("pdftotext", "-layout", str(pdf), "-", text=True, errors="replace").stdout
    meta = {"pages": pages, "ocr": False, "engine": "pdftotext"}
    if pages and len(text.strip()) < MIN_CHARS * pages:
        text = ocr(pdf, pages)
        meta.update(ocr=True, engine="tesseract " + run("tesseract", "--version", text=True).stdout.split()[1])
    return text, {**meta, "chars": len(text.strip())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--max-minutes", type=float, default=300)
    a = ap.parse_args()
    stop = time.time() + a.max_minutes * 60
    files = [json.loads(x) for x in (DATA / "files.jsonl").read_text().splitlines()]
    todo = [f for f in files if f.get("ext") == "pdf" and int(f["num_id"]) % a.shards == a.shard
            and not (DATA / "text" / f["tag"] / f"{f['num_id']}.json").exists()]
    print(f"shard {a.shard}/{a.shards}: {len(todo)} PDFs without text", flush=True)
    done = 0
    for f in todo:
        if time.time() > stop:
            print("time limit: the next run goes on", flush=True)
            break
        out = DATA / "text" / f["tag"]
        out.mkdir(parents=True, exist_ok=True)
        url = f"https://github.com/{REPO}/releases/download/{f['tag']}/{f['asset']}"
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d) / f["asset"]
            r = requests.get(url, timeout=600)
            if r.status_code != 200 or hashlib.sha256(r.content).hexdigest() != f["sha256"]:
                print(f"{f['num_id']}: asset not ready (HTTP {r.status_code})", flush=True)   # the next run tries again
                continue
            pdf.write_bytes(r.content)
            try:
                text, meta = text_of(pdf)
            except (subprocess.CalledProcessError, StopIteration, ValueError) as e:            # a broken PDF stays broken
                meta, text = {"error": f"{type(e).__name__}: {e}"[:200]}, None
        if text is not None:
            (out / f"{f['num_id']}.txt.gz").write_bytes(gzip.compress(text.encode("utf-8"), mtime=0))
        (out / f"{f['num_id']}.json").write_text(json.dumps({"num_id": f["num_id"], "sha256": f["sha256"], **meta},
                                                            sort_keys=True) + "\n")
        done += 1
        print(f"{f['num_id']}: {meta}", flush=True)
    print(f"shard {a.shard}: {done} files read", flush=True)


if __name__ == "__main__":
    sys.exit(main())
