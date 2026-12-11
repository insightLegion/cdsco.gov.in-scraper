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
# NSQ 2019-01 to 2026-06 is in ws_trideep.medproc.cdsco_nsq (MedCheck data set, CC0). Its counts equal the site's up to
# 2026-03 (checked 2026-12-11: 2020-01, 2023-01, 2025-01, 2026-01, 2026-03); from 2026-04 the site has changed (2026-06: 193
# on the site, 159 in MedCheck), so we read from 2026-04. Set "2019-01" to read every month from the source.
FIRST = {"nsq": "2026-04", "spurious": "2025-06"}           # spurious: the site's first month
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


def payload(key):
    """'nsq:2026-10' -> {'kind': 'nsq', 'month': '2026-10'}; 'sites' -> {'kind': 'sites'}. A week suffix is ignored."""
    kind, _, month = key.split("@")[0].partition(":")
    return {"kind": kind, "month": month} if month else {"kind": kind}


def recent(key):
    kind, _, month = key.partition(":")
    return month in months(FIRST[kind])[-REREAD:]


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

# a small JSON call of the same viewer: ["2019","2020",...]
PROBES = [{"name": f"{FAMILY}:cdscoonline.gov.in", "url": f"{SITE}/reportingYears?tab=nsq", "expect": "2019"}]
