"""Parsing tests on saved answers of cdscoonline.gov.in (cut to a few rows): fast, no network."""
import json
from pathlib import Path

import pytest

import crawl
import family

F = Path(__file__).parent / "fixtures"


def alerts(name, kind, month):
    return crawl.parse_alerts(crawl.decode((F / name).read_bytes()), kind, month)


def test_nsq_month_keeps_every_field_and_reads_dates():
    rows = alerts("nsq-2026-10.json", "nsq", "2026-10")
    assert len(rows) == 3 and len({r for r, _ in rows}) == 3
    rid, a = rows[0]
    assert rid.startswith("nsq-2026-10-")
    assert a["product_name"] == "Azithromycin& Lactic Acid BacillusTablets" and a["batch_no"] == "OT-252343"
    assert a["reported_by_lab_or_state"] == "CDL, Kolkata" and a["reporting_month_year"] == "OCT-2026"
    assert (a["mfg_month"], a["expiry_month"]) == ("2026-03", "2028-02")
    assert a["manufacturer_name"] == "Orchid Bio-Tech Ltd." and a["manufacturer_pin"] == "247667"
    assert rows[1][1]["manufacturer_pin"] == "248011"                     # "Dehradun - 248 011"
    assert rows[2][1]["brand_name"] == "BESTOZYME® Syrup"                 # the site sends ISO-8859-1


def test_ids_are_stable_and_copies_get_a_number():
    first = [r for r, _ in alerts("nsq-2026-10.json", "nsq", "2026-10")]
    assert first == [r for r, _ in alerts("nsq-2026-10.json", "nsq", "2026-10")]
    assert crawl.ids("x", [{"a": 1}, {"a": 1}])[1].endswith("-2")


def test_spurious_month_has_its_own_fields():
    rows = alerts("spurious-2025-08.json", "spurious", "2025-08")
    assert len(rows) == 3
    a = rows[0][1]
    assert a["product_name_from_dtl"] == "Diazepam Injection I.P.ml" and a["spurious_manufacturer_name"] == "Under Investigation"
    assert a["kind"] == "spurious" and a["mfg_month"] == "2024-03"


def test_a_cut_list_is_refused():
    try:
        crawl.parse_alerts('{"iTotalRecords": 5, "aaData": []}', "nsq", "2026-10")
    except ValueError:
        return
    raise AssertionError("a list with fewer rows than the site's count must not be stored")


def test_sites_page_rows_count_and_pages():
    rows, total, pages = crawl.parse_sites(crawl.decode((F / "sites-page-10.html").read_bytes()))
    assert (len(rows), total, pages) == (11, 911, 10)
    s = crawl.site_record(rows[0])
    assert s["licence_no"] == "18134298" and s["premise_name"] == "Solara Active Pharma Sciences Limited"
    assert (s["form_no"], s["site_type"], s["issue"], s["expiry"]) == ("Form 25", "Own", "2018-09-04", "2023-09-03")
    assert (s["state"], s["district"]) == ("Puducherry", "Pondicherry") and "sr_no" not in s
    assert crawl.site_record(rows[1])["loan_premise_name"].startswith("Dr. Reddys Laboratories Limited")


def test_page_after_the_last_has_no_rows():
    rows, total, _ = crawl.parse_sites(crawl.decode((F / "sites-page-11.html").read_bytes()))
    assert rows == [] and total == 911


def test_dates():
    assert crawl.iso_month("Mar-2026") == "2026-03" and crawl.iso_month("NA") is None and crawl.iso_month(None) is None
    assert crawl.iso_date("04-Sep-2018") == "2018-09-04" and crawl.iso_date("-") is None


def test_keys_and_payloads():
    assert family.payload("nsq:2026-10@2026-W50") == {"kind": "nsq", "month": "2026-10"}
    assert family.payload("sites") == {"kind": "sites"}
    keys = family.alert_keys()
    assert keys[0].startswith("nsq:") and "spurious:2025-06" in keys and "nsq:2019-01" in keys
    items = family.PROJECTS[0]["items"]
    assert len({i["key"] for i in items}) == len(items)
    assert sum("@" in i["key"] for i in items) == 2 * family.REREAD


def test_maker_name():
    assert crawl.maker_name("Aster Medinces Pvt. Ltd. Plot No. E4(Part) Industrial Area, Udaipur") == "Aster Medinces Pvt. Ltd."
    assert crawl.maker_name("M/s. Sun Pharma Laboratories Limited Unit II, Sikkim") == "Sun Pharma Laboratories Limited"
    assert crawl.maker_name("JPEE Drugs ,Plot No-53, Sector 6-A, SIDCUL, Haridwar") == "JPEE Drugs"
    assert crawl.maker_name("") is None


def docs(name):
    return crawl.parse_docs((F / name).read_text(encoding="utf-8"), "S")


def test_document_tables():
    a = docs("docs-alerts.html")
    assert [r for r, _ in a] == ["doc-14686", "doc-13487"]                     # the site's own num_id (base64 in the link)
    assert a[0][1]["release"] == "2026-09-18" and a[0][1]["size_kb"] == 337.0 and a[0][1]["title"].startswith("LIST OF")
    wc = docs("docs-wc.html")[0][1]
    assert wc["wc_number"] == "WC-0358" and wc["products"] == "Ranolazine IH and 7 items" and wc["release"] == "2026-12-04"
    assert wc["size_kb"] == 1966.1                                              # 1.92 MB
    d = docs("docs-documents.html")                                             # its second header does not fit the rows
    assert [r["title"] for _, r in d[2:]] == ["Typhoid and Paratyphoid A Conjugate Vaccine (Bivalent).", "Zenagamtide"]
    assert d[0][1]["table"] == "Minutes of Meeting SLC(LT)" and d[2][1]["size_kb"] == 382.0


def test_device_list():
    recs = crawl.parse_devices((F / "devices-md-import.json").read_text(encoding="utf-8"), "md-import")
    rid, r = recs[0]
    assert rid.startswith("dev-md-import-") and "rownum" not in r and "str_licence_no" not in r
    assert r["licence"] == "IMP/MD/2018/000001" and r["issued"] == "2018-03-16" and r["holder"] == "Chitrarath"
    assert r["kind"] == "device" and r["list"] == "md-import" and r["formno"] == 12
    assert recs[3][0] == recs[1][0] + "-2"                                      # a row that the site repeats whole
    assert crawl.parse_devices('{"aaData": [{"str_licence_no": "Licence No: 776-B(H)\\nIssed On: 28-MAR-2017"}]}',
                               "x")[0][1]["licence"] == "776-B(H)"              # the site's spelling in the manufacture lists
    with pytest.raises(ValueError):
        crawl.parse_devices('{"aaData": []}', "md-import")


def test_scrub_contacts():
    r = crawl.scrub(dict(crawl.parse_devices((F / "devices-md-import.json").read_text(encoding="utf-8"), "md-import")[0][1]))
    assert "example.com" not in r["address"] + r["premises_add"] and "41234567" not in r["address"]
    assert "Pincode: 110044 email: [email] Contact Number: [phone]" in r["address"]
    assert "Telephone No.: [phone] FAX: [phone] E-Mail : [email]" in r["premises_add"]
    assert "3900 North Commerce Drive Atlanta GA 30344" in r["premises_add"]                # zip codes and numbers stay
    s = crawl.scrub({"premise_address": "WALUJ,Chhatrapati Sambhajinagar,Maharashtra,India,02406658201,0240668208"})
    assert s["premise_address"] == "WALUJ,Chhatrapati Sambhajinagar,Maharashtra,India,[phone],[phone]"
    assert crawl.scrub({"address": "India 201305, Tel. No. 9711008401/Sterilization Site- Plot No. 341/2/3"})["address"] \
        == "India 201305, Tel. No. [phone]/Sterilization Site- Plot No. 341/2/3"
    assert crawl.scrub({"manufactured_by": "Lifevision Healthcare, Plot No. 138-139-140-141-142, Baddi 174103."}) \
        == {"manufactured_by": "Lifevision Healthcare, Plot No. 138-139-140-141-142, Baddi 174103."}   # a plot range
    assert crawl.scrub({"premises_add": "China Telephone No.: 86 512 62956666 FAX: 0049-61225890, 0049-61225891\\rX"}) \
        == {"premises_add": "China Telephone No.: [phone] FAX: [phone]\\rX"}
    assert crawl.scrub({"premises_add": "Wervicq Sud, France, Phone number +33 (0)3 20144120, Country"})["premises_add"] \
        == "Wervicq Sud, France, Phone number [phone], Country"


def test_approvals():
    recs = crawl.parse_approvals((F / "approvals-2025.json").read_text(encoding="utf-8"), "2025")
    rid, r = recs[0]
    assert rid.startswith("appr-2025-") and len(recs) == 3
    assert r["form_id"] == 43372 and r["man_unit_name"] == "Ajanta Pharma Limited" and r["applied_for"]
    assert r["kind"] == "approval" and r["year"] == "2025" and r["approved"] == r["closure_date"][:10]
    assert "<br>" in recs[2][1]["manuf_addr"]                                   # several sites, as the site gives them
    with pytest.raises(ValueError):
        crawl.parse_approvals('{"iTotalRecords": 5, "aaData": []}', "2025")
    assert family.payload("approvals:2026@2026-W50") == {"kind": "approvals", "year": "2026"}
    assert family.recent("approvals:2026") and not family.recent("approvals:2018") and family.approval_keys()[-1] == "approvals:2018"


def test_jsonl_lines():
    line = crawl.jsonl({"b": "a b c\x85d", "a": "®"})
    assert line.count("\n") == 1 and len(line.splitlines()) == 1 and line.startswith('{"a": "®"')
    assert json.loads(line) == {"b": "a b c\x85d", "a": "®"}


def test_approved_drugs_and_brands():
    a = crawl.parse_approved_drugs((F / "approved-drugs.json").read_text(encoding="utf-8"))
    assert [r["approved"] for _, r in a] == ["2020-06-04", "2011-06-09", "1994-12-07", "1977-06", "1978"]
    assert a[0][0].startswith("newdrug-") and a[0][1]["kind"] == "approved_drug" and "drug_name" in a[0][1]
    assert crawl.iso_loose("23 September 1999") == "1999-09-23" and crawl.iso_loose("10.03,10") is None
    assert crawl.iso_loose("05.06.98") == "1998-06-05" and crawl.iso_loose("31-12-2001 to 01-01-2002") == "2001-12-31"
    b = crawl.parse_brands((F / "brands.json").read_text(encoding="utf-8"))
    assert len(b) == 3 and b[0][1] == {"firm_name": "Adman Formulation Pvt. Ltd.", "license_number": "25/2/2001", "kind": "brand",
                                       "generic_name": b[0][1]["generic_name"], "brand_name": "Temper-DS Suspension"}
    assert family.payload("brands@2026-W50") == {"kind": "brands"} and crawl.path_of(Path("d"), "brands") == Path("d/brand-names.jsonl")
