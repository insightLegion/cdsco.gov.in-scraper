"""The cdsco `crawl` task: drug alerts and approved manufacturing sites of CDSCO (https://cdscoonline.gov.in/CDSCO).

Queue items (family.py):
  {"kind": "nsq" | "spurious", "month": "YYYY-MM"}   one GET of the viewer's JSON list for that month; one record per sample
  {"kind": "sites"}                                   every page of the approved manufacturing sites list; one record per row
  {"kind": "docs", "section": "Notifications/Alerts"} one cdsco.gov.in section page; one record per listed document
An item stores its records only when the whole list loaded (the count the site gives = the rows read).

  python crawl.py                          pool task: the hub gives the items
  python crawl.py --local [KEY ...]        no hub: records to stdout. KEY: nsq:2026-10, spurious:2026-09, sites
  python crawl.py --github OUT [KEY ...]   no hub: records to OUT/<kind>/<month>.jsonl, OUT/manufacturing-sites.jsonl and
                                           OUT/documents/<section with -- for />.jsonl. Without KEY: months with no file
                                           yet, the last REREAD months, the sites list and every document section.
"""
import base64
import hashlib
import html
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import requests
from scrape_hub_client import HubClient, LocalHub, timed_get

import family

SITE = os.environ.get("SITE", family.SITE)
PROJECT = os.environ.get("SCRAPE_POOL_PROJECT", f"{family.FAMILY}-drug-alerts")
DEADLINE = time.time() + float(os.environ.get("SCRAPE_MAX_HOURS", "1")) * 3600 - 120
UA = "s1d-labs scraper (https://github.com/s1d-labs)"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
LISTS = {"nsq": "filteredNsqDrugTable", "spurious": "filteredSpuriousDrugTable"}
SITES_PAGE = "/app_srv/cdsco/global/jsp/Approved_Manuf_Site.jsp"
SITE_COLUMNS = ["sr_no", "licence_no", "premise_name", "loan_premise_name", "premise_address", "site_type", "form_no",
                "issue_date", "expiry_date"]
STOP_AFTER = 3          # items that fail one after the other: the site refuses us; stop for a person to check (lab rule)


def decode(body):
    """The site says ISO-8859-1 and mostly sends that ('®' = 0xAE); take UTF-8 when the bytes are UTF-8."""
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        return body.decode("cp1252", errors="replace")


def iso_month(v):
    """'Mar-2026' -> '2026-03'; None for anything else."""
    m = re.fullmatch(r"\s*([A-Za-z]{3})[A-Za-z]*[-. /]+(\d{4})\s*", v or "")
    return f"{m[2]}-{MONTHS.index(m[1].title()) + 1:02d}" if m and m[1].title() in MONTHS else None


def iso_date(v):
    """'04-Sep-2018' -> '2018-09-04'; None for anything else."""
    m = re.fullmatch(r"\s*(\d{1,2})-([A-Za-z]{3})-(\d{4})\s*", v or "")
    return f"{m[3]}-{MONTHS.index(m[2].title()) + 1:02d}-{int(m[1]):02d}" if m and m[2].title() in MONTHS else None


def ids(prefix, rows):
    """Record ids from the row content (the lists have no id of their own); the second copy of the same row gets '-2'."""
    seen, out = {}, []
    for r in rows:
        h = hashlib.sha1(json.dumps(r, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
        seen[h] = seen.get(h, 0) + 1
        out.append(f"{prefix}-{h}" + (f"-{seen[h]}" if seen[h] > 1 else ""))
    return out


def maker_name(maker):
    """The firm's name in 'Manufactured By': the text before the first comma, cut after a company word when the address
    follows with no comma ('Aster Medinces Pvt. Ltd. Plot No. E4'). Shortcut: a name match is an indicator only (lab rule 7)."""
    name = " ".join(re.sub(r"^M/s\.?\s*", "", maker.split(",")[0], flags=re.I).split())
    m = re.match(r"(.*?\b(?:Ltd|Limited|LLP|Inc)\b\.?)\s+(?![(&]|and\b)", name, re.I)
    return (m[1] if m else name) or None


def parse_alerts(text, kind, month):
    """[(record id, record)] of one month of an alert list. Every field the site gives (without its 'str_'/'dt_' prefix),
    plus: kind, month, mfg_month, expiry_month, manufacturer_name (the text before the first comma) and manufacturer_pin.
    ValueError when the answer is not the whole list."""
    d = json.loads(text)
    rows = d.get("aaData")
    if not isinstance(rows, list) or d.get("iTotalRecords") != len(rows):
        raise ValueError(f"{len(rows or [])} rows, the site says {d.get('iTotalRecords')}")
    out = []
    for rid, row in zip(ids(f"{kind}-{month}", rows), rows):
        rec = {re.sub(r"^(str|dt)_", "", k): v.strip() if isinstance(v, str) else v for k, v in row.items()}
        maker = rec.get("manufactured_by") or ""
        pins = re.findall(r"(?<!\d)(\d{3} ?\d{3})(?!\d)", maker)            # "Roorkee- 247667", "Puducherry 605 014"
        rec.update(kind=kind, month=month, mfg_month=iso_month(rec.get("manufacturing_date")),
                   expiry_month=iso_month(rec.get("expiry_date")),
                   manufacturer_name=maker_name(maker),
                   manufacturer_pin=pins[-1].replace(" ", "") if pins else None)
        out.append((rid, rec))
    return out


def parse_sites(page):
    """(rows, total, pages) of one page of the approved manufacturing sites list. Its rows and cells are not closed."""
    rows = []
    for tr in re.split(r"<tr\b", page)[1:]:
        cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
                 for c in re.findall(r"<td\b[^>]*>(.*?)(?=<td\b|</td|</tr|</table|$)", tr, re.S)]
        if len(cells) >= len(SITE_COLUMNS) and cells[0].isdigit():
            rows.append(dict(zip(SITE_COLUMNS, cells)))
    num = lambda name: int(m[1]) if (m := re.search(rf'value="(\d+)"\s+name="{name}"', page)) else None
    return rows, num("num_total_records"), num("num_pages")


DOC_SITE = "https://cdsco.gov.in"
DOC_LINK = re.compile(r"download_file\w*\.jsp\?num_id=([A-Za-z0-9+/=%]+)")


def snake(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "col"


def iso_any(v):
    """'2025-Aug-28' or '2026-12-04 00:00:00.0' -> ISO date; None for anything else."""
    m = re.match(r"\s*(\d{4})-([A-Za-z]{3}|\d{2})-(\d{2})", v or "")
    if not m:
        return None
    mon = m[2] if m[2].isdigit() else (f"{MONTHS.index(m[2].title()) + 1:02d}" if m[2].title() in MONTHS else None)
    return f"{m[1]}-{mon}-{m[3]}" if mon else None


def size_kb(v):
    """'1842 KB', '4796kb', '1.92 MB' -> KB as a number; None for anything else."""
    m = re.search(r"([\d.]+)\s*([KkMm])[Bb]", v or "")
    return round(float(m[1]) * (1024 if m[2] in "Mm" else 1), 1) if m else None


def parse_docs(page, section):
    """[(record id, record)] of the document tables of one cdsco.gov.in section page. Each table has its own header row
    (S.no, Title, Release Date, Download Pdf, Pdf Size; or WC Number, Company Name, Products, ...). Every column is kept,
    named from its header; added: section, num_id (the site's document id), url, release (ISO date), size_kb."""
    out = []
    for table in re.findall(r"<table\b.*?</table>", page, re.S | re.I):
        name = re.search(r'<table\b[^>]*summary="([^"]+)"', table, re.I)
        head = [snake(" ".join(html.unescape(re.sub(r"<[^>]+>", " ", h)).split()))
                for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S | re.I)]
        for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S | re.I):
            link = DOC_LINK.search(tr)
            if not link:
                continue
            cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
                     for c in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S | re.I)]
            if len(head) == len(cells):
                rec = {k: v for k, v in zip(head, cells) if k not in ("s_no", "download_pdf") and v}
            else:                                   # the header does not fit the rows (Notifications/documents): read by look
                rest = [c for c in cells[1:] if c and size_kb(c) is None and iso_any(c) is None]
                rec = {"title": rest[0]} if rest else {}
                rec.update({"release_date": c for c in cells if iso_any(c)} | {"pdf_size": c for c in cells if size_kb(c)})
            if name:
                rec["table"] = html.unescape(name[1])
            num = base64.b64decode(requests.utils.unquote(link[1]) + "==").decode("ascii", "replace")
            date = next((v for k, v in rec.items() if "date" in k), None)
            size = next((v for k, v in rec.items() if "size" in k), None)
            rec.update(kind="doc", section=section, num_id=num, release=iso_any(date), size_kb=size_kb(size),
                       url=f"{DOC_SITE}/opencms/opencms/system/modules/CDSCO.WEB/elements/{link[0]}")
            out.append((f"doc-{num}", rec))
    return out


def site_record(row):
    """A row of the sites list without its running number, plus ISO dates, state and district (the two address parts
    before 'India')."""
    rec = {k: v for k, v in row.items() if k != "sr_no"}
    parts = [p.strip() for p in rec["premise_address"].split(",")]
    i = max((n for n, p in enumerate(parts) if p.lower() == "india"), default=None)
    rec.update(kind="site", issue=iso_date(rec["issue_date"]), expiry=iso_date(rec["expiry_date"]),
               state=parts[i - 1] if i and i >= 1 else None, district=parts[i - 2] if i and i >= 2 else None)
    return rec


def get(hub, s, url, params):
    """The body as text, or None when the site did not answer 200. Waits delay_ms (2 s at least) after each call."""
    r = timed_get(hub, s, url, params=params, timeout=90)
    time.sleep(max(2.0, hub.settings.get("delay_ms", 0) / 1000))
    return decode(r.content) if r is not None and r.status_code == 200 else None


def read_item(hub, s, p):
    """[(record id, record)] of one queue item, or None when a page did not load or the list is not whole."""
    if p["kind"] == "docs":
        page = get(hub, s, f"{DOC_SITE}/opencms/opencms/en/{p['section']}/", {})
        return None if page is None else parse_docs(page, p["section"])
    if p["kind"] == "sites":
        url = SITE + SITES_PAGE
        page = get(hub, s, url, {"srch_pattrn": "", "page_no": 1})
        if page is None:
            return None
        rows, total, pages = parse_sites(page)
        for n in range(2, (pages or 1) + 1):
            page = get(hub, s, url, {"srch_pattrn": "", "page_no": n})
            if page is None:
                return None
            rows += parse_sites(page)[0]
        if not rows or len(rows) != total:                  # the list changed while we read it, or a page was cut
            return None
        recs = [site_record(r) for r in rows]
        return list(zip(ids("site", recs), recs))
    y, m = p["month"].split("-")
    params = {"month": f"{MONTHS[int(m) - 1]}-{y}", "source": "All", "tab": p["kind"]}
    url = f"{SITE}/{LISTS[p['kind']]}"
    text = get(hub, s, url, params)
    if text is None:
        return None
    try:
        out = parse_alerts(text, p["kind"], p["month"])
    except ValueError:                                      # also an HTML error page in place of JSON
        return None
    src = requests.Request("GET", url, params=params).prepare().url
    for _, rec in out:
        rec["source_url"] = src
    return out


def run(hub):
    """Claim items, store their records, until the queue is empty or the time is up. 0, or 1 when the site kept failing."""
    s = requests.Session()
    s.headers["User-Agent"] = UA
    fails = 0
    try:
        while time.time() < DEADLINE:
            if hub.settings.get("paused"):
                time.sleep(30)                              # the hub holds us (site down, or the family owner paused it)
                continue
            items = hub.claim(1, steal=True, retry_failed=True)
            if not items:
                break
            key, p = items[0]["key"], items[0]["payload"]
            recs = read_item(hub, s, p)
            if recs is None:
                hub.complete([key], "failed", error="the list did not load whole")
                fails += 1
                if fails >= STOP_AFTER:
                    hub.close("failed", f"{fails} items failed one after the other: stop for a person to check the site")
                    return 1
                time.sleep(30)
                continue
            fails = 0
            for rid, rec in recs:
                hub.record(rid, rec)
            hub.complete([key], "done", fetched=len(recs))
        hub.close()
        return 0
    except BaseException as e:
        hub.close("failed", f"{type(e).__name__}: {e}"[:200])
        raise


def items(keys):
    return [{"key": k, "payload": family.payload(k)} for k in keys]


def path_of(out, key):
    p = family.payload(key)
    if p["kind"] == "docs":
        return out / "documents" / f"{p['section'].replace('/', '--')}.jsonl"
    return out / "manufacturing-sites.jsonl" if p["kind"] == "sites" else out / p["kind"] / f"{p['month']}.jsonl"


def todo(out):
    """Alert months with no file yet, the last REREAD months of each list, and the sites list; newest month first."""
    return [k for k in family.alert_keys() if family.recent(k) or not path_of(out, k).exists()] + ["sites"] + family.doc_keys()


def github(out, keys):
    """Run the task on these keys without the hub. Each item that loaded whole replaces its file (sorted by id, one JSON
    line per record; an empty file = a month with no alerts). Exit code 1 when an item failed."""
    out = Path(out)
    keys = keys or todo(out)
    with tempfile.TemporaryFile("w+", encoding="utf-8") as tmp:
        hub = LocalHub(PROJECT, delay_ms=2000, items=items(keys), out=tmp)
        try:
            code = run(hub)
        finally:                                            # keep what was read, also when the time ran out
            tmp.seek(0)
            by_file = {}
            for line in tmp:
                r = json.loads(line)
                d = r["data"]
                k = {"site": "sites", "doc": f"docs:{d.get('section')}"}.get(d["kind"]) or f"{d['kind']}:{d['month']}"
                by_file.setdefault(path_of(out, k), []).append({"id": r["record_id"], **r["data"]})
            for k in hub.done:
                f = path_of(out, k)
                f.parent.mkdir(parents=True, exist_ok=True)
                rows = sorted(by_file.get(f, []), key=lambda r: r["id"])
                f.with_suffix(".tmp").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows),
                                                 encoding="utf-8")
                f.with_suffix(".tmp").replace(f)            # a cut run leaves no half file
            print(f"items done {len(hub.done)}, failed {len(hub.failed)}; records {hub.records}; counters {hub.counts}",
                  file=sys.stderr)
    return 1 if code or hub.failed else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--github"]:
        sys.exit(github(sys.argv[2], sys.argv[3:]))
    elif sys.argv[1:2] == ["--local"]:
        sys.exit(run(LocalHub(PROJECT, delay_ms=2000, items=items(sys.argv[2:] or family.alert_keys()[:1]))))
    else:
        sys.exit(run(HubClient(PROJECT, job_index=int(os.environ.get("SCRAPE_JOB_INDEX", "0")),
                               total_jobs=int(os.environ.get("SCRAPE_TOTAL_JOBS", "1")))))
