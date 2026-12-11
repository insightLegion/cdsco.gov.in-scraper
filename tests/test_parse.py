"""Parsing tests on saved answers of cdscoonline.gov.in (cut to a few rows): fast, no network."""
from pathlib import Path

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
