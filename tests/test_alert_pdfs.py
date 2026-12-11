"""alert_pdfs.py on texts cut from real monthly drug alert lists (tests/fixtures/alert-pdf-<year>-<num_id>.txt)."""
from pathlib import Path

import alert_pdfs as A

FIXTURES = Path(__file__).parent / "fixtures"


def rows(name):
    return A.parse_alert_text((FIXTURES / name).read_text(encoding="utf-8"))


def test_is_monthly_list():
    for title in ["Drugs Alert for the month of February 2013", "Drug Alert list for month of March 2023",
                  "NOT OF STANDARD QUALITY ALERT FOR THE MONTH OF July-2017", "Revise list drug alert November-2024",
                  "List of Drugs Medical Devices Vaccine and Cosmetics declared as Spurious for the Month of September 2024"]:
        assert A.is_monthly_list(title), title
    for title in ["Medical Device Alert dated 08 May 2023", "Medical Devices alert for Ventilator of Philips August 2021",
                  'IN-VITRO DIAGNOSTIC ALERT FOR PRODUCT " BBL(TM) MGIT(TM) Mycobacteria Growth Indicator Tube',
                  "NOC update list of Medical Devices 2013"]:
        assert not A.is_monthly_list(title), title


def test_list_month():
    assert A.list_month("Drugs Alert for the month of February 2013", "2013-03-06") == "2013-02"
    assert A.list_month("NOT OF STANDARD QUALITY ALERT FOR THE MONTH OF SEP-2018.", "2018-10-11") == "2018-09"
    assert A.list_month("Drug Alert for the Month of May â 2022 Revised", "2023-12-20") == "2022-05"
    assert A.list_month("Drug Alert for the Month of Revised Dec 2023", "2024-02-21") == "2023-12"
    assert A.list_month("June Revised Drugs Alert List 2023", "2023-08-22") == "2023-06"
    assert A.list_month("Drug Alert for the month of December", "2014-01-20") == "2013-12"   # no year: the last December
    assert A.list_month("Drug Alert list", "2014-01-20") == "2013-12"                        # no month: the month before


def test_2013_combined_cell_with_labels():
    # "Batch No – T- 964 / D/Mfg. – 03/12 / D/Exp. – 02/14 / Mfd. By- M/S ..." in one cell; row 6 runs over a page break
    rs = rows("alert-pdf-2013-2246.txt")
    assert [r["serial"] for r in rs] == list(range(1, 11))
    assert A.check(rs) == {"rows": 10, "complete": True, "missing": [], "repeats": []}
    r = rs[0]
    assert r["product_name"] == "Ethambutol Tablets IP 200 mg"
    assert (r["batch_no"], r["manufacturing_date"], r["expiry_date"]) == ("T- 964", "03/12", "02/14")
    assert r["manufactured_by"] == "M/S Jackson Laboratories Pvt. Ltd., Amritsar"
    assert r["nsq_result"] == "Does not conform with respect to the test for assay"
    assert r["reported_by"] == "CDSCO, West Zone | CDTL, Mumbai"
    assert r["raw"].startswith("1. | Ethambutol Tablets IP 200 mg | Batch No – T- 964 D/Mfg. – 03/12")
    r = rs[5]
    assert (r["product_name"], r["batch_no"], r["expiry_date"]) == ("Colsun Tablets", "ST 12279", "June,2014")
    assert r["manufactured_by"] == "M/S Sun Life Sciences, 130, Kurdi, Jabrere Road, Mangalore, Roorkee, Dist. Haridwar (UK)"
    assert r["reported_by"] == "Drugs Control Department, Assam | RDTL Guwahati"
    assert [r["batch_no"] for r in rs[6:]] == ["TGL - 10532", "NR4-180", "RD- 243", "AL- 1062"]


def test_2014_rows_centred_on_their_serial_number():
    rs = rows("alert-pdf-2014-2257.txt")
    assert A.check(rs)["complete"] and len(rs) == 5
    r = rs[0]
    assert r["product_name"] == "Levori (Levocetirizine Tablets IP)"
    assert (r["batch_no"], r["manufacturing_date"], r["expiry_date"]) == ("RT-4001", "02/2012", "01/2015")
    assert r["manufactured_by"].startswith("M/s. Rallis Heathcare Pvt. Ltd., Village, Behrampur")
    assert r["reported_by"] == "CDSCO, West Zone, Mumbai Central, Mumbai | CDTL, Mumbai"
    assert rs[1]["product_name"] == "Ranitidine Hydrochloride Tablets I.P.150mg (CELOCTM150)"
    assert [r["batch_no"] for r in rs] == ["RT-4001", "MST-13355", "AX 095", "AX 102", "AX098"]
    r = rs[3]                                           # runs over a page break
    assert (r["manufacturing_date"], r["expiry_date"]) == ("Aug,2013", "Jul, 2015")
    assert r["manufactured_by"] == "M/s Hecatomb Laboratories Pvt. Ltd., Bagharbari, Panjabari, Guwahati-781037, Assam."
    assert r["nsq_result"] == "Misbranded Report No. 08423/2013-14 Dated 02-01-2014"


def test_2018_vaccine_list_with_section():
    rs = rows("alert-pdf-2018-11884.txt")
    assert [(r["serial"], r["section"]) for r in rs] == [(1, "Central Laboratories"), (2, "Central Laboratories")]
    r = rs[0]
    assert r["product_name"] == "Poliomyelitis Vaccine live oral I.P. Divalent (Bivalent/bOPV)"
    assert (r["batch_no"], r["manufacturing_date"], r["expiry_date"]) == ("B100318", "Mar'18", "Feb'20")
    assert r["manufactured_by"] == "M/s Bio med., C-96, Bulandshar Road, Industrial Area, Ghaziabad-201009, U.P- 201009"
    assert r["nsq_result"] == "Identity: Type 2 serotype of Polio virus detected"
    assert r["reported_by"] == "Central Drugs Laboratory, Kasauli"


def test_2024_separate_columns_and_page_without_header():
    # header "S.No Name of Drugs/medical device/cosmetics Batch No." (one space apart); rows 8-9 on a page with no header
    rs = rows("alert-pdf-2024-11115.txt")
    assert [r["serial"] for r in rs] == list(range(1, 10))
    assert [r["batch_no"] for r in rs] == ["OC-22566", "V23146", "CF-B1", "SL-23-02", "GB-23-03", "SP-29", "FRO-1005",
                                           "7704", "7709"]
    r = rs[1]
    assert r["product_name"] == "Bupivacaine HCl in Dextrose Injection USP (5 mg+80 mg/ml)"
    assert (r["manufacturing_date"], r["expiry_date"]) == ("06/2023", "05/2025")
    assert r["manufactured_by"] == "Vital Healthcare Pvt. Ltd., Plot No. H10 and H10/1, MIDC Satpur, Nashik."
    assert r["nsq_result"] == "Description & Particulate Matter"
    assert r["reported_by"] == "CDSCO, West Zone | Central Drugs Laboratory, Kolkata"
    r = rs[7]
    assert r["product_name"] == "Ambroxol Hydrochloride Guaiphenesin, Terbutaline Sulphate & Menthol (Viriz -AT)"
    assert (r["manufacturing_date"], r["expiry_date"]) == ("12/2023", "11/2025")
    assert r["manufactured_by"] == "Bidhan Pharmaceuticals, Vill. Khalore, P.O. Bagnan, Dist. Howrah 711303"
    assert r["nsq_result"] == "Assay of Menthol"


def test_rows_without_a_header_keep_raw_text_only():
    rs = A.parse_alert_text("1.   Paracetamol Tablets   PCM-1   Assay\n2.   Ibuprofen Tablets     IB-2    Dissolution\n")
    assert [(r["serial"], r["raw"]) for r in rs] == [(1, "1. | Paracetamol Tablets | PCM-1 | Assay"),
                                                    (2, "2. | Ibuprofen Tablets | IB-2 | Dissolution")]
    assert all(r[f] is None for r in rs for f in ["product_name", "batch_no", "manufactured_by", "nsq_result"])


def test_serial_numbers_and_check():
    # "50)" ends a wrapped name ("(Snedic-" / "50)"), it does not start row 50
    assert A._chain([(0, 37), (3, 50), (5, 38), (9, 39)]) == [(0, 37), (5, 38), (9, 39)]
    rs = [{"serial": n, "section": s} for s, n in [("A", 1), ("A", 2), ("A", 4), ("B", 1), ("B", 1)]]
    assert A.check(rs) == {"rows": 5, "complete": False, "missing": [3], "repeats": [1]}
    assert A.check([])["complete"] is False
