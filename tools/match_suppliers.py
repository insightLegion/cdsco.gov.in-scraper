"""Indicators: drug makers in the NSQ alerts that also won awards of the medical corporations (medical-procurement family),
and their licences in the manufacturing sites list. A name match is an indicator only (lab rule 7), never a link.

Input: DATA (the records of crawl.py --github) and BIDS, a CSV export of ws_trideep.medproc.medcorp_bids:
  psql -d ws_trideep -c "COPY (SELECT corp, tender_id, bidder, status FROM medproc.medcorp_bids) TO STDOUT CSV HEADER" > bids.csv
Output (stdout): CSV, one row per maker: alerts, months, sites licences, awards (status Accepted-AOC), corporations.

Run: python -I tools/match_suppliers.py DATA bids.csv > nsq-makers-vs-medcorp.csv
"""
import csv
import json
import re
import sys
from pathlib import Path

DROP = r"\b(m/?s|messrs|the|pvt|private|ltd|limited|llp|inc|co|company|corporation|corp)\b\.?"


def key(name):
    """'M/s. Unicure (India) Pvt. Ltd.' -> 'unicureindia'. Only letters and digits stay (a double space hid wins before)."""
    return re.sub(r"[^a-z0-9]", "", re.sub(DROP, " ", (name or "").lower()))


def main(data, bids):
    data = Path(data)
    makers = {}
    for f in sorted(data.glob("nsq/*.jsonl")):
        for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            k = key(r["manufacturer_name"])
            if len(k) >= 6:                                          # "NA", "Under Investigation" stay out
                m = makers.setdefault(k, {"name": r["manufacturer_name"], "alerts": 0, "months": set()})
                m["alerts"] += 1
                m["months"].add(r["month"])
    sites = {}
    for r in map(json.loads, (data / "manufacturing-sites.jsonl").read_text(encoding="utf-8").splitlines()):
        sites.setdefault(key(r["premise_name"]), set()).add(r["licence_no"])
    awards = {}
    for b in csv.DictReader(open(bids, encoding="utf-8")):
        if b["status"] == "Accepted-AOC":
            a = awards.setdefault(key(b["bidder"]), {"n": 0, "corps": set()})
            a["n"] += 1
            a["corps"].add(b["corp"])
    w = csv.writer(sys.stdout)
    w.writerow(["maker", "match_key", "nsq_alerts", "alert_months", "site_licences", "awards_accepted_aoc", "corps"])
    for k, m in sorted(makers.items(), key=lambda kv: -kv[1]["alerts"]):
        a = awards.get(k, {"n": 0, "corps": set()})
        w.writerow([m["name"], k, m["alerts"], " ".join(sorted(m["months"])), " ".join(sorted(sites.get(k, ()))), a["n"],
                    " ".join(sorted(a["corps"]))])


if __name__ == "__main__":
    assert key("M/s. Unicure (India) Pvt.  Ltd.") == key("UNICURE INDIA LIMITED") == "unicureindia"
    main(*sys.argv[1:3])
