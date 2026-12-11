"""Indicators: firms of the CDSCO lists (NSQ makers, manufacturing site holders, device licence holders, drug approval
applicants, brand name holders) that also won awards of the medical corporations (medical-procurement family). A name match is an indicator
only (lab rule 7), never a link. The output stays out of public repos (right of reply first).

Input: DATA (the records of crawl.py --github) and BIDS, a CSV export of ws_trideep.medproc.medcorp_bids:
  psql -d ws_trideep -c "COPY (SELECT corp, tender_id, bidder, status FROM medproc.medcorp_bids) TO STDOUT CSV HEADER" > bids.csv
Output (stdout): CSV, one row per firm name key: NSQ alerts and months, site licences, device licences, drug approvals,
brand licence numbers (rule 84AB list), awards (status Accepted-AOC) and corporations.

Run: python -I tools/match_suppliers.py DATA bids.csv > cdsco-firms-vs-medcorp.csv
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
    for f in sorted(data.glob("nsq/*.jsonl")) + sorted(data.glob("nsq-pdf/*.jsonl")):     # the PDF rows: 2013 to 2018
        for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            name = r.get("manufacturer_name") or re.sub(r"^\s*M/?s\.?\s*", "", (r.get("manufactured_by") or "").split(",")[0])
            k = key(name)
            if len(k) >= 6:                                          # "NA", "Under Investigation" stay out
                m = makers.setdefault(k, {"name": name.strip(), "alerts": 0, "months": set()})
                m["alerts"] += 1
                m["months"].add(r["month"])
    sites, devices, approvals, brands = {}, {}, {}, {}
    names = {k: m["name"] for k, m in makers.items()}
    for r in map(json.loads, (data / "manufacturing-sites.jsonl").read_text(encoding="utf-8").splitlines()):
        sites.setdefault(key(r["premise_name"]), set()).add(r["licence_no"])
        names.setdefault(key(r["premise_name"]), r["premise_name"])
    for f in sorted(data.glob("devices/*/*.jsonl")):
        for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            devices.setdefault(key(r["holder"]), set()).add(r["licence"])
            names.setdefault(key(r["holder"]), r["holder"])
    for r in map(json.loads, (data / "brand-names.jsonl").read_text(encoding="utf-8").splitlines()):
        brands.setdefault(key(r["firm_name"]), set()).add(r["license_number"])
        names.setdefault(key(r["firm_name"]), r["firm_name"])
    for f in sorted(data.glob("approvals/*.jsonl")):
        for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            approvals.setdefault(key(r["man_unit_name"]), set()).add(r["form_id"])
            names.setdefault(key(r["man_unit_name"]), r["man_unit_name"])
    awards = {}
    for b in csv.DictReader(open(bids, encoding="utf-8")):
        if b["status"] == "Accepted-AOC":
            a = awards.setdefault(key(b["bidder"]), {"n": 0, "corps": set()})
            a["n"] += 1
            a["corps"].add(b["corp"])
    w = csv.writer(sys.stdout)
    w.writerow(["firm", "match_key", "nsq_alerts", "alert_months", "site_licences", "device_licences", "drug_approvals",
                "brand_licences", "awards_accepted_aoc", "corps"])
    nil = {"alerts": 0, "months": set()}
    for k in sorted((k for k in names if len(k) >= 6), key=lambda k: (-awards.get(k, {"n": 0})["n"], -makers.get(k, nil)["alerts"], k)):
        m, a = makers.get(k, nil), awards.get(k, {"n": 0, "corps": set()})
        w.writerow([names[k], k, m["alerts"], " ".join(sorted(m["months"])), " ".join(sorted(sites.get(k, ()))),
                    len(devices.get(k, ())), len(approvals.get(k, ())), " ".join(sorted(brands.get(k, ()))), a["n"],
                    " ".join(sorted(a["corps"]))])


if __name__ == "__main__":
    assert key("M/s. Unicure (India) Pvt.  Ltd.") == key("UNICURE INDIA LIMITED") == "unicureindia"
    main(*sys.argv[1:3])
