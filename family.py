"""What this family scrapes: the drug alerts and the approved manufacturing sites of the Central Drugs Standard Control
Organisation (CDSCO), from the public pages of cdscoonline.gov.in.

FAMILY must equal the repo name (s1d-labs/<FAMILY>) and the family on scrape.s1d.me/runners.
- cdsco-drug-alerts: one queue item = one month of one alert list: "nsq" (Not of Standard Quality) or "spurious". The lists
  are the JSON calls of the public viewer that cdsco.gov.in/opencms/opencms/en/Notifications/nsq-drugs/ shows.
- cdsco-manufacturing-sites: one queue item = the whole list of approved manufacturing sites (licences), 100 rows a page.
The last REREAD months and the site list get the ISO week in their key ("nsq:2026-10@2026-W50"), so each weekly setup run
queues them again: states report late for past months, and the site list grows. Older months keep one key.
"""
import json
from datetime import date
from pathlib import Path

FAMILY = json.loads((Path(__file__).parent / "scrape.json").read_text())["family"]
SITE = "https://cdscoonline.gov.in/CDSCO"
# Every month from the source (trideep, 2026-12-11: "add the data"). The MedCheck copy in ws_trideep.medproc.cdsco_nsq has
# the same counts up to 2026-03 but not after (2026-06: 193 rows on the site, 159 in the copy).
FIRST = {"nsq": "2019-01", "spurious": "2025-06"}           # the site's first months
REREAD = 3

_today = date.today()
WEEK = "{}-W{:02d}".format(*_today.isocalendar()[:2])


def months(first):
    """'YYYY-MM' from `first` to this month, oldest first."""
    y, m = map(int, first.split("-"))
    out = []
    while (y, m) <= (_today.year, _today.month):
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def alert_keys():
    """Queue keys of the alert lists without the week, newest month first: 'nsq:2026-10', 'spurious:2026-09', ..."""
    return [f"{kind}:{m}" for kind, first in FIRST.items() for m in reversed(months(first))]


# cdsco.gov.in section pages with document tables (path after /opencms/opencms/en/), in the order their files are fetched:
# alerts, export certificates (WC), approvals, devices, then notices and rules. Pages that repeat another page are left out.
DOC_SECTIONS = [
    "Notifications/Alerts", "Latest-Alerts", "International-cell1", "Drugs/New-Drugs", "Drugs/FDC",
    "Drugs/Subsequent-New-Drugs", "biologicals", "biologicals/Vaccines", "biologicals/Blood-Products", "biologicals/rDNA",
    "biologicals/Anti-Sera", "Departments/Headquarters/imports", "Cosmetics/cosmetics", "Central-Licences-Approving-Authority",
    "Medical-Device-Diagnostics/Medical-Device-Diagnostics", "Medical-Device-Diagnostics/InVitro-Diagnostics",
    "Clinical-Trial/Global-Clinical-Trial", "Clinical-Trial/Ethics-Committee", "bioequi_bioavail", "BloodCentre",
    "Notifications/documents", "Notifications/Public-Notices", "Latest-Public-Notices", "Notifications/Circulars",
    "Latest-Circulars", "Notifications/Gazette-Notifications", "Notifications/Adverse-Drug-Reaction-related-Notifications",
    "Notifications/Archive", "Notifications/page", "Notifications/Prescribing-Information", "Post-Marketing-DSM", "PvPI",
    "Aayush", "Acts-and-rules/Guidance-documents", "Acts-and-rules/New-Drugs", "Acts-and-rules/Drugs-Rules",
    "Acts-and-rules/Medical-Devices-Rules", "Acts-and-rules/Cosmetics-Rules", "Acts-and-rules/Drugs-and-Cosmetics-Act",
    # staff and office pages: their lists are kept, their files are not fetched (FILES_SKIP)
    "About-us/Seniority-List", "Notifications/Vacancy", "Training-cell", "Achievements", "PRO", "Legal-cell",
]
FILES_SKIP = {"About-us/Seniority-List", "Notifications/Vacancy", "Training-cell", "Achievements", "PRO", "Legal-cell"}


# The "approved devices" lists of the medical device portal (cdscomdonline.gov.in/NewMedDev/ListOfApprovedDevices): the
# licences that the central (CLA) and state (SLA) authorities issued under the Medical Devices Rules 2017, one row per device
# or model. Name -> (selectFormType, categval) of the JSON call. Rows on 2026-12-11: 84,583 / 26,465 / 30,080 / 46,340.
DEVICE_LISTS = {"md-manufacture": (2, 1), "md-import": (1, 1), "ivd-manufacture": (2, 2), "ivd-import": (1, 2)}
MD_SITE = "https://cdscomdonline.gov.in/NewMedDev"


def device_keys():
    return [f"devices:{n}" for n in DEVICE_LISTS]


def doc_keys():
    return [f"docs:{s}" for s in DOC_SECTIONS]


def payload(key):
    """'nsq:2026-10' -> {'kind': 'nsq', 'month': '2026-10'}; 'sites' -> {'kind': 'sites'};
    'docs:Notifications/Alerts' -> {'kind': 'docs', 'section': 'Notifications/Alerts'}. A week suffix is ignored."""
    kind, _, rest = key.split("@")[0].partition(":")
    if kind == "docs":
        return {"kind": kind, "section": rest}
    if kind == "devices":
        return {"kind": kind, "list": rest}
    if kind == "approvals":
        return {"kind": kind, "year": rest}
    return {"kind": kind, "month": rest} if rest else {"kind": kind}


def recent(key):
    kind, _, rest = key.partition(":")
    if kind == "approvals":
        return int(rest) >= _today.year - 1                 # this year and the last one change
    return rest in months(FIRST[kind])[-REREAD:]


# drugs@CDSCO (cdscoonline.gov.in/CDSCO/cdscoDrugs): approvals of drugs (bulk drugs and formulations) on SUGAM, one JSON call
# per year of closure, first year 2018 (15 rows); 2025: 615 rows, 2026: 741 rows on 2026-12-11.
FIRST_APPROVALS = 2018


def approval_keys():
    return [f"approvals:{y}" for y in range(_today.year, FIRST_APPROVALS - 1, -1)]


PROJECTS = [
    {
        "name": f"{FAMILY}-drug-alerts",
        "title": "CDSCO drug alerts: Not of Standard Quality (NSQ) and spurious drug samples, one record per sample",
        "task": "crawl",
        "target": "cdscoonline.gov.in",
        "env": {"SITE": SITE},
        "probe": f"{FAMILY}:cdscoonline.gov.in",
        "proxy": "IN",                 # GitHub runners time out on this host (2026-12-11); the box and the hub proxies get 200
        "unit_label": "month", "record_label": "alert",
        "max_workers": 2, "threads": 1, "delay_ms": 2000,          # lab rule 4 for a new project
        "items": [{"key": f"{k}@{WEEK}" if recent(k) else k, "payload": payload(k)} for k in alert_keys()],
    },
    {
        "name": f"{FAMILY}-manufacturing-sites",
        "title": "CDSCO approved drug manufacturing sites: licence number, form, premises, issue and expiry dates",
        "task": "crawl",
        "target": "cdscoonline.gov.in",
        "env": {"SITE": SITE},
        "probe": f"{FAMILY}:cdscoonline.gov.in",
        "proxy": "IN",                 # GitHub runners time out on this host (2026-12-11); the box and the hub proxies get 200
        "unit_label": "list", "record_label": "licence",
        "max_workers": 1, "threads": 1, "delay_ms": 2000,
        "items": [{"key": f"sites@{WEEK}", "payload": {"kind": "sites", "expected": 911}}],   # 911 rows on 2026-12-11
    },
]

PROJECTS.append({
    "name": f"{FAMILY}-drug-approvals",
    "title": "CDSCO drug approvals (drugs@CDSCO, SUGAM): applicant, drug, composition, manufacturing sites, date",
    "task": "crawl",
    "target": "cdscoonline.gov.in",
    "env": {"SITE": SITE},
    "probe": f"{FAMILY}:cdscoonline.gov.in",
    "proxy": "IN",
    "unit_label": "year", "record_label": "approval",
    "max_workers": 1, "threads": 1, "delay_ms": 2000,
    "items": [{"key": f"{k}@{WEEK}" if recent(k) else k, "payload": payload(k)} for k in approval_keys()]
             + [{"key": f"approved-drugs@{WEEK}", "payload": {"kind": "approved-drugs", "expected": 9013}}],
})

PROJECTS.append({
    "name": f"{FAMILY}-brand-names",
    "title": "CDSCO brand names of drug manufacturers (rule 84AB): firm, manufacturing licence number, generic name, brand",
    "task": "crawl",
    "target": "cdscoonline.gov.in",
    "env": {"SITE": SITE},
    "probe": f"{FAMILY}:cdscoonline.gov.in",
    "proxy": "IN",
    "unit_label": "list", "record_label": "brand",
    "max_workers": 1, "threads": 1, "delay_ms": 2000,
    "items": [{"key": f"brands@{WEEK}", "payload": {"kind": "brands", "expected": 110608}}],     # one call, 18.6 MB
})

PROJECTS.append({
    "name": f"{FAMILY}-device-licences",
    "title": "CDSCO medical device licences (manufacture and import, devices and IVD): licence holder, licence number, "
             "issue date, authority, device, class, model",
    "task": "crawl",
    "target": "cdscomdonline.gov.in",
    "env": {"SITE": MD_SITE},
    "probe": f"{FAMILY}:cdscomdonline.gov.in",
    "proxy": "IN",                     # same network as the other CDSCO hosts: India only
    "unit_label": "list", "record_label": "device",
    "max_workers": 1, "threads": 1, "delay_ms": 2000,              # 4 big answers (23 to 113 MB): one at a time
    "items": [{"key": f"{k}@{WEEK}", "payload": payload(k)} for k in device_keys()],
})

PROJECTS.append({
    "name": f"{FAMILY}-documents",
    "title": "CDSCO documents: alerts, export certificates (WC), approvals, notices and rules listed on cdsco.gov.in",
    "task": "crawl",
    "target": "cdsco.gov.in",
    "env": {"SITE": SITE},
    "probe": f"{FAMILY}:cdsco.gov.in",
    "proxy": "IN",
    "unit_label": "section", "record_label": "document",
    "max_workers": 1, "threads": 1, "delay_ms": 2000,
    # shortcut: the pool task lists the documents only; their files are fetched by tools/fetch_files.py (GitHub mode).
    # Move the download and the text into the task (hub.upload_many) when the family is on the hub.
    "items": [{"key": f"{k}@{WEEK}", "payload": payload(k)} for k in doc_keys()],
})

# a small JSON call of the same viewer: ["2019","2020",...]
PROBES = [{"name": f"{FAMILY}:cdscoonline.gov.in", "url": f"{SITE}/reportingYears?tab=nsq", "expect": "2019"},
          {"name": f"{FAMILY}:cdscomdonline.gov.in", "url": f"{MD_SITE}/ListOfApprovedDevices", "expect": "Approved"},
          {"name": f"{FAMILY}:cdsco.gov.in", "url": "https://cdsco.gov.in/opencms/opencms/en/Latest-Alerts/", "expect": "Alert"}]
