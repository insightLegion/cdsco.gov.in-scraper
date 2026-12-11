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
import gzip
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


def iso_loose(v):
    """Dates of the approved drugs list: '23-Aug-1999', '07/12/1994', '30.06.05', '1977-June', '1985' -> an ISO date, month
    or year, as precise as the text; None for anything else. Day before month, as in Indian dates."""
    v = (v or "").strip()
    if m := re.match(r"(\d{1,2})[- ]([A-Za-z]{3})[a-z]*[- ](\d{4})", v):
        return f"{m[3]}-{MONTHS.index(m[2].title()) + 1:02d}-{int(m[1]):02d}" if m[2].title() in MONTHS else None
    if m := re.match(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?!\d)", v):
        y = m[3] if len(m[3]) == 4 else ("19" if int(m[3]) > time.gmtime().tm_year % 100 else "20") + m[3]
        return f"{y}-{int(m[2]):02d}-{int(m[1]):02d}" if 1 <= int(m[2]) <= 12 and 1 <= int(m[1]) <= 31 else None
    if m := re.match(r"(\d{4})\s*-?\s*([A-Za-z]{3})", v):
        return f"{m[1]}-{MONTHS.index(m[2].title()) + 1:02d}" if m[2].title() in MONTHS else m[1]
    return v if re.fullmatch(r"\d{4}", v) else None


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


def aa_rows(text):
    """The rows of a DataTables answer ({"iTotalRecords": n, "aaData": [...]}). ValueError when it is not the whole list."""
    d = json.loads(text)
    rows = d.get("aaData")
    if not isinstance(rows, list) or d.get("iTotalRecords") != len(rows):
        raise ValueError(f"{len(rows or [])} rows, the site says {d.get('iTotalRecords')}")
    return rows


def parse_approvals(text, year):
    """[(record id, record)] of one year of the drugs@CDSCO approvals (cdscoonline.gov.in/CDSCO/cdscoDrugs): every field
    without its 'str_'/'dt_'/'num_' prefix, plus kind, year and approved (the ISO date of 'closure_date')."""
    rows = aa_rows(text)
    out = []
    for rid, row in zip(ids(f"appr-{year}", rows), rows):
        rec = {re.sub(r"^(str|dt|num)_", "", k): v.strip() if isinstance(v, str) else v for k, v in row.items()}
        rec.update(kind="approval", year=year, approved=(rec.get("closure_date") or "")[:10] or None)
        out.append((rid, rec))
    return out


def parse_approved_drugs(text):
    """[(record id, record)] of "Approved Drugs by CDSCO" (cdscoonline.gov.in/CDSCO/cdscoAppDrugs, new drugs from the 1970s
    on): every field without its 'str_'/'dt_' prefix, plus kind and approved (ISO date, month or year of 'closure_dt')."""
    rows = aa_rows(text)
    out = []
    for rid, row in zip(ids("newdrug", rows), rows):
        rec = {re.sub(r"^(str|dt)_", "", k): v.strip() if isinstance(v, str) else v for k, v in row.items()}
        rec.update(kind="approved_drug", approved=iso_loose(rec.get("closure_dt")))
        out.append((rid, rec))
    return out


def parse_brands(text):
    """[(record id, record)] of the brand names that manufacturers gave under rule 84AB of the Drugs Rules
    (cdscoonline.gov.in/CDSCO/brandNames): firm_name, license_number, generic_name, brand_name as given, plus kind."""
    rows = aa_rows(text)
    return [(rid, {**{k: v.strip() if isinstance(v, str) else v for k, v in row.items()}, "kind": "brand"})
            for rid, row in zip(ids("brand", rows), rows)]


def parse_alerts(text, kind, month):
    """[(record id, record)] of one month of an alert list. Every field the site gives (without its 'str_'/'dt_' prefix),
    plus: kind, month, mfg_month, expiry_month, manufacturer_name (the text before the first comma) and manufacturer_pin.
    ValueError when the answer is not the whole list."""
    rows = aa_rows(text)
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


def parse_devices(text, name):
    """[(record id, record)] of one "approved devices" list of the medical device portal: one row per device or model of a
    licence application. Every field without its 'str_' prefix and without 'rownum' (the row's place), plus: list, holder
    (the first line of 'address'), licence (the number) and issued (ISO date), read from 'licence_no'."""
    rows = json.loads(text)["aaData"]
    if not rows:
        raise ValueError("no rows")
    raw = [{k: v for k, v in r.items() if k != "rownum"} for r in rows]
    out = []
    for rid, r in zip(ids(f"dev-{name}", raw), raw):
        rec = {re.sub(r"^str_", "", k): v.strip() if isinstance(v, str) else v for k, v in r.items()}
        lic = rec.get("licence_no") or ""
        num = re.search(r"Licen[cs]e\s*No\s*:?\s*(.*?)\s*(?:\n|Iss|$)", lic, re.I)
        day = re.search(r"Iss\w*\s*On\s*:?\s*(\d{1,2}-[A-Za-z]{3}-\d{4})", lic, re.I)
        rec.update(kind="device", list=name, holder=(rec.get("address") or "").split("\n")[0].strip() or None,
                   licence=num[1].strip() if num else None, issued=iso_date(day[1]) if day else None)
        out.append((rid, rec))
    return out


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TEL = re.compile(r"(?i)\b((?:contact number|phone number|telephone|tel|phone|ph|mobile|mob|fax)\b\.?\s*(?:no\b\.?)?\s*[:.-]?\s*)"
                 r"([+(]?\d[\d\s()./,+-]*\d)")
PHONE = re.compile(r"(?<!\w)\+?\d[\d\s()-]{8,}\d(?!\w)")
SCRUB = ("address", "premises_add", "premise_address", "manufactured_by", "manuf_addr")


def _digits(s):
    return sum(c.isdigit() for c in s)


def scrub(rec):
    """For the public repo (lab rule 3: personal data stays out of what we publish): in the address fields, e-mail
    addresses become [email]; a number after a phone label (6 digits or more) and a bare number of 10 digits or more in
    at most 3 groups become [phone]. Plot ranges such as 138-139-140-141-142 stay. The bucket keeps the rows whole."""
    for k in SCRUB:
        if isinstance(rec.get(k), str):
            v = EMAIL.sub("[email]", rec[k])
            v = TEL.sub(lambda m: m[1] + "[phone]" if _digits(m[2]) >= 6 else m[0], v)
            rec[k] = PHONE.sub(lambda m: "[phone]" if _digits(m[0]) >= 10 and len(re.split(r"[\s()-]+", m[0].strip("+()")))
                               <= 3 else m[0], v)
    return rec


def site_record(row):
    """A row of the sites list without its running number, plus ISO dates, state and district (the two address parts
    before 'India')."""
    rec = {k: v for k, v in row.items() if k != "sr_no"}
    parts = [p.strip() for p in rec["premise_address"].split(",")]
    i = max((n for n, p in enumerate(parts) if p.lower() == "india"), default=None)
    rec.update(kind="site", issue=iso_date(rec["issue_date"]), expiry=iso_date(rec["expiry_date"]),
               state=parts[i - 1] if i and i >= 1 else None, district=parts[i - 2] if i and i >= 2 else None)
    return rec


LIST_CALLS = {"approved-drugs": ("cdscoAppDrugsList", {}, parse_approved_drugs),          # 9,013 rows, 3.5 MB (2026-12-11)
              "brands": ("loadRule84abBrandNames", {"searchText": ""}, parse_brands)}   # 110,608 rows, 18.6 MB


def get(hub, s, url, params):
    """The body as text, or None when the site did not answer 200. Waits delay_ms (2 s at least) after each call."""
    r = timed_get(hub, s, url, params=params, timeout=90)
    time.sleep(max(2.0, hub.settings.get("delay_ms", 0) / 1000))
    return decode(r.content) if r is not None and r.status_code == 200 else None


def read_item(hub, s, p):
    """[(record id, record)] of one queue item, or None when a page did not load or the list is not whole."""
    if p["kind"] == "devices":
        form, cat = family.DEVICE_LISTS[p["list"]]
        r = timed_get(hub, s, f"{family.MD_SITE}/viewListOfApprovedDevices", params={"selectFormType": form, "categval": cat},
                      timeout=900)                          # 113 MB for md-manufacture, no gzip
        if os.environ.get("RAW_DIR") and r is not None and r.status_code == 200:   # GitHub mode: the whole rows, for the bucket
            Path(os.environ["RAW_DIR"], f"{p['list']}-{time.strftime('%Y-%m-%d')}.json.gz").write_bytes(gzip.compress(r.content))
        time.sleep(max(2.0, hub.settings.get("delay_ms", 0) / 1000))
        try:
            return parse_devices(decode(r.content), p["list"]) if r is not None and r.status_code == 200 else None
        except ValueError:
            return None
    if p["kind"] in LIST_CALLS:                             # one call gives the whole list
        call, params, parse = LIST_CALLS[p["kind"]]
        text = get(hub, s, f"{SITE}/{call}", params)
        try:
            return None if text is None else parse(text)
        except ValueError:
            return None
    if p["kind"] == "approvals":
        text = get(hub, s, f"{SITE}/loadDrugApprovals", {"searchText": "", "year": p["year"], "month": "", "drugTypeValue": ""})
        try:
            return None if text is None else parse_approvals(text, p["year"])
        except ValueError:
            return None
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


def jsonl(rec):
    """One JSON line, sorted keys. U+2028, U+2029 and U+0085 are escaped: str.splitlines() and old JavaScript break lines
    on them (17 device rows have them)."""
    return (json.dumps(rec, ensure_ascii=False, sort_keys=True).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
            .replace("\x85", "\\u0085") + "\n")


def items(keys):
    return [{"key": k, "payload": family.payload(k)} for k in keys]


def path_of(out, key):
    p = family.payload(key)
    if p["kind"] == "docs":
        return out / "documents" / f"{p['section'].replace('/', '--')}.jsonl"
    if p["kind"] == "approvals":
        return out / "approvals" / f"{p['year']}.jsonl"
    if p["kind"] in LIST_CALLS:
        return out / f"{ {'brands': 'brand-names'}.get(p['kind'], p['kind'])}.jsonl"
    if p["kind"] == "devices":
        return out / "devices" / p["list"]                  # a folder: one file per year of issue (GitHub's 50 MB limit)
    return out / "manufacturing-sites.jsonl" if p["kind"] == "sites" else out / p["kind"] / f"{p['month']}.jsonl"


def todo(out):
    """Alert months and approval years with no file yet or recent (newest first), the sites list, the device lists and the
    document lists."""
    return ([k for k in family.alert_keys() + family.approval_keys() if family.recent(k) or not path_of(out, k).exists()]
            + ["sites", "approved-drugs", "brands"]
            + family.device_keys() + family.doc_keys())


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
                k = {"site": "sites", "doc": f"docs:{d.get('section')}", "device": f"devices:{d.get('list')}",
                     "approval": f"approvals:{d.get('year')}", "approved_drug": "approved-drugs", "brand": "brands"}.get(d["kind"]) \
                    or f"{d['kind']}:{d['month']}"
                f = path_of(out, k)
                if d["kind"] == "device":
                    f = f / f"{(d.get('issued') or '0000')[:4]}.jsonl"
                by_file.setdefault(f, []).append(scrub({"id": r["record_id"], **d}))
            for k in hub.done:
                f = path_of(out, k)
                files = [f]
                if family.payload(k)["kind"] == "devices":  # a year file that the list has no more rows for becomes empty
                    files = set(f.glob("*.jsonl")) | {x for x in by_file if x.parent == f}
                for f in files:
                    f.parent.mkdir(parents=True, exist_ok=True)
                    rows = sorted(by_file.get(f, []), key=lambda r: r["id"])
                    f.with_suffix(".tmp").write_text("".join(map(jsonl, rows)), encoding="utf-8")
                    f.with_suffix(".tmp").replace(f)        # a cut run leaves no half file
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
