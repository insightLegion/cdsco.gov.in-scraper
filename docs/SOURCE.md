# Source notes: CDSCO (catalogue F19)

Checked on 2026-12-11 from dev-vps-3 (Mumbai, Indian IP). Numbers are from the site on that day.

## Hosts

- `cdsco.gov.in`: the main site (OpenCms). Notices, circulars, alerts and approvals as document tables with files.
- `cdscoonline.gov.in/CDSCO`: the SUGAM portal (Java). Public lists and their JSON calls.
- `cdscomdonline.gov.in/NewMedDev`: the Online System for Medical Devices. Public lists of licences and their JSON calls.
- The three hosts answer HTTP 200 from the box (Indian IP) and through the hub's Indian proxies (`myproxy`).
- No CDSCO host answers GitHub's runners. The `reach` workflow (2026-12-11, a runner with a US address) got no HTTP
  answer: `cdsco.gov.in` after 25 s (the time limit), `cdscoonline.gov.in`, `cdscomdonline.gov.in` and
  `statedrugs.gov.in` after 8 to 10 s. So the pool projects use `proxy="IN"`, and the GitHub mode runs on the box.
- `robots.txt`: HTTP 404 on `cdsco.gov.in` and `cdscoonline.gov.in`.

## Drug alerts: NSQ and spurious drugs (collected)

- Page: https://cdsco.gov.in/opencms/opencms/en/Notifications/nsq-drugs/. It shows an iframe of
  https://cdscoonline.gov.in/CDSCO/viewPublicNSQDrug, with two tabs: "NSQ Drugs" and "Spurious Drugs".
- A notice of 2025-08-28 on the Alerts page says that the NSQ alerts moved to this "new link". The viewer has every month
  from 2019-01. For 2013 to 2018 the monthly PDF lists on the Alerts page are the only source.
- The viewer uses these GET calls. They need no login, cookie or token:

| Call | Gives |
|---|---|
| `reportingYears?tab=nsq` | `["2019", ..., "2026"]` (spurious: `["2025", "2026"]`) |
| `publicReportingMonths?year=2026&tab=nsq` | `["Jan", ..., "Oct"]`: the months with data |
| `filteredNsqDrugTable?month=Oct-2026&source=All&tab=nsq` | `{"iTotalRecords": 324, "aaData": [...]}`: all rows of the month |
| `filteredSpuriousDrugTable?month=Aug-2025&source=All&tab=spurious` | the same for spurious drugs |
| `publicNsqDrugTable`, `statesPendingSubmission` | not used |

- `source` can be `All`, `State` or `CDL`. We use `All`.
- One call gives the whole month (324 rows = 165 KB). There is no paging.
- NSQ fields: `str_product_name`, `str_brand_name`, `str_batch_no`, `dt_manufacturing_date`, `dt_expiry_date`
  (`Mon-YYYY`), `str_manufactured_by` (name and address in one text), `str_nsq_result`, `str_reporting_source`
  (`State Lab`, `State lab`, `CDSCO Labs`), `str_reported_by_lab_or_state`, `dt_reporting_month_year` (`OCT-2026`).
- Spurious fields: as NSQ, plus `product_name_from_dtl` (in place of `str_product_name`), `str_nsq_remarks`,
  `str_firm_reply`, `str_spurious_manufactured_by`, `str_spurious_manufacturer_name`.
- The answer says `Content-Type: text/plain;charset=ISO-8859-1` and it is ISO-8859-1 (`®` is byte 0xAE).
- States report late. The site changes past months: 2026-06 has 193 rows on the site and 159 rows in the MedCheck copy.
- Counts per month on the site: 2020-01: 34, 2023-01: 66, 2025-01: 145, 2026-01: 218, 2026-04: 120, 2026-05: 162,
  2026-06: 193, 2026-07: 239, 2026-08: 220, 2026-09: 330, 2026-10: 324. Spurious: 0 to 10 a month.

## Approved manufacturing sites (collected)

- Page: https://cdscoonline.gov.in/CDSCO/manuf_site. It shows an iframe of
  `/CDSCO/app_srv/cdsco/global/jsp/Approved_Manuf_Site.jsp`.
- One GET per page: `Approved_Manuf_Site.jsp?srch_pattrn=&page_no=N`. 100 rows a page: 911 rows in 10 pages.
- The hidden inputs `num_total_records` and `num_pages` give the totals. A page after the last has no rows.
- Columns: Sr.No, License No, Premise Name, Loan Premises Name, Premise Address, Site Type (Own, Loan), Form No (Form 25,
  28, 25A, 28A, 28D, ...), Issue Date, Expiry Date (`04-Sep-2018`).
- The HTML does not close its rows and cells. The parser reads each `<td>` up to the next tag.
- The address ends with `...,District,State,India,phone,phone`. The phones are the firm's numbers.
- 10 rows are exact copies of other rows. Some rows are test entries of the portal (premise names "Testing123",
  "tester", "dfdsf"). We keep them as the site gives them.
- This is not the full licence register. The home page says "Firms can add their License details issued by State FDA's on
  SUGAM". Only 12 states have rows (Maharashtra 335, Uttarakhand 296, Goa 135, Jammu And Kashmir 48, ...). Most issue
  dates are 2017 to 2019. The State Licensing Authorities issue manufacturing licences; their own registers are other
  sources.

## Drug approvals: drugs@CDSCO (collected)

- Page: https://cdscoonline.gov.in/CDSCO/cdscoDrugs. GET calls, no login, cookie or token:

| Call | Gives |
|---|---|
| `getApprovalYears` | `["2026", ..., "2018"]` |
| `getApprovalMonths?year=2025` | `["Jan", ..., "Dec"]` |
| `loadDrugApprovals?searchText=&year=2025&month=&drugTypeValue=` | `{"iTotalRecords": 615, "aaData": [...]}`: the whole year |
| `loadRecentApprovals` | the latest 127 rows (not used) |

- An empty `month` gives the whole year. An empty `drugTypeValue` gives all types (the same 615 rows as `13`, "All").
- Rows per year: 2018: 15, 2019: 199, 2020: 614, 2021: 940, 2022: 1,023, 2023: 641, 2024: 514, 2025: 615, 2026: 741.
- Fields: `num_form_id`, `num_division_id`, `num_purpose`, `str_man_unit_name` (the applicant), `str_address`,
  `str_drug_name`, `str_pct_name`, `str_composition`, `manuf_addr` (sites, with `<br>` between them), `str_dosage`,
  `str_indication`, `dt_closure_dt`, `dt_closure_date`, `str_applied_for`. One application can have several rows.
- The answer is ISO-8859-1 like the NSQ calls.

## Approved drugs and brand names (collected)

- "Approved Drugs by CDSCO" (https://cdscoonline.gov.in/CDSCO/cdscoAppDrugs): GET `cdscoAppDrugsList` gives the whole
  list, `{"iTotalRecords": 9013, "aaData": [...]}`, 3.5 MB, with no parameters. Fields: `str_drug_name`,
  `str_composition`, `str_indication`, `dt_closure_dt`, `str_man_unit_name`. The dates have 9 forms (`23-Aug-1999`,
  `07/12/1994`, `09.06.11`, `1977-June`, `1978`, ...), from 1961. 1,235 rows have no firm name.
- Brand names (https://cdscoonline.gov.in/CDSCO/brandNames, rule 84AB of the Drugs Rules): GET
  `loadRule84abBrandNames?searchText=` (empty text) gives the whole list, `{"iTotalRecords": 110608, ...}`, 18.6 MB in
  2.3 s. Fields: `firm_name`, `license_number`, `generic_name`, `brand_name`. 1,157 firm names, 1,764 licence numbers.
  Some `firm_name` values are addresses (the firm typed its address there).

## Medical device licences (collected)

- Page: https://cdscomdonline.gov.in/NewMedDev/ListOfApprovedDevices. One GET per list, no login, cookie or token:
  `viewListOfApprovedDevices?selectFormType=S&categval=C`, with `S` 2 = manufacture, 1 = import, and `C` 1 = medical
  devices, 2 = in-vitro diagnostics. The answer is `{"aaData": [...]}`, the whole list, with no paging and no gzip.

| List | `S`, `C` | Rows | Size | Time |
|---|---|---|---|---|
| `md-manufacture` | 2, 1 | 84,583 | 113 MB | 9.0 s |
| `md-import` | 1, 1 | 26,465 | 57 MB | 6.5 s |
| `ivd-manufacture` | 2, 2 | 30,080 | 23 MB | 3.0 s |
| `ivd-import` | 1, 2 | 46,340 | 60 MB | 8.6 s |

- One row per device or model of a licence application. 13,832 licence numbers, 6,765 holder names (first address line).
- `instname` gives the authority: `CLA - CDSCO` (95,363 rows) or `SLA - <state>` (92,105 rows).
- `str_licence_no` holds the number and the date: `Licence No: MFG/MD/2025/000425\nIssed On: 09-SEP-2025` (the
  manufacture lists spell "Issed"). Licence dates go back to 1994; most are from 2018 on.
- The address fields contain the firm's phone numbers and e-mail addresses, and those of the foreign manufacturing sites.
  The public copy leaves them out; the bucket keeps the whole answers (`from-box/cdsco/devices-raw/`).
- Other lists of the portal (not collected): notified bodies (`POST /NewMedDev/viewNotifiedBody`, 19 rows) and testing
  laboratories (`POST /NewMedDev/viewTestingLaboratory`, 117 rows). They need the `X-CSRF-TOKEN` header from the page's
  `_csrf` meta tag and the session cookie. The risk classification lists are reference lists, not licences.

## Documents of cdsco.gov.in (collected)

- 45 pages with document tables (the list is `DOC_SECTIONS` in `family.py`): alerts, export certificates (WC), new drug
  and FDC approvals, biologicals, imports, cosmetics, medical devices, clinical trials, notices, circulars, gazette
  notifications, acts and rules. They list 7,495 documents, 6,807 of them different (some are on two pages).
- Each table has the columns S.No, Title, Release Date, Download Pdf, Size, and some pages have more (WC number, products).
  The parser reads each table with its own header.
- The download link `/opencms/opencms/system/modules/CDSCO.WEB/elements/download_file_division.jsp?num_id=<base64 id>`
  answers with a page that has `<iframe src='/opencms/resources/UploadCDSCOWeb/...pdf'>`. The file has a
  `Last-Modified` header.
- The Alerts page has the monthly drug alert lists from 2013-02, as PDF tables, and single alerts (devices, IVD kits).

## Other parts of the site (not collected)

- Banned drugs: the address `/opencms/opencms/en/BannedDrugs/` answered HTTP 404 on 2026-12-11. The gazette notices of
  banned FDCs are among the collected documents (Gazette Notifications, Drugs/FDC).
- The list of LVP manufacturers (2018) is a document of the Central Licences Approving Authority page (collected).
- ONDLS, the licensing system of the State drug regulators (https://statedrugs.gov.in/SFDA/Homepage, linked from
  cdsco.gov.in). It has no public list of manufacturing licences:
  - "Search Pharmacy" (`getDataFromStateDistrict?stateId=&districtId=`, `getDataFromPincode`) gives retail pharmacies and
    blood centres (name, address and contact), not manufacturers. Out of scope for F19.
  - `getStateWiseLicenceCountForStats` (POST `status`) gives licence counts per state for the page's statistics.
  - "Verify License" (`verifyLicense?licenseNo=`, `productDetailsForLicense?licId=`) looks up one licence by its exact
    ONDLS number. The page has a captcha and an OTP step. It is a lookup, not a list, and the technical staff details
    (`techPersonDtlForThirdPartyLic`) are about private persons (lab rule 3). Not used.

## Gates

- No login, captcha, OTP, token gate or bot check on the pages and calls that we use.
- The SUGAM pages add a header `AJAX_TOKEN` to their AJAX calls. Its value is `null` for a visitor. The calls answer
  without it.
- The SUGAM login (applicants, firms) is not used.

## Terms

- Copyright policy (https://cdsco.gov.in/opencms/opencms//en/Copyright-Policy/): "The contents of this website may not be
  reproduced partially or fully, without due permission from Central Drugs Standard Control Organization, Govt. of India.
  If referred to as a part of another publication, the source must be appropriately acknowledged."
- Terms and conditions: links are allowed. Pages must not load into frames of another site.
- Result: Sarthak gave permission on 2026-12-11 to keep the records in this public repo, as public records. `data/README.md`
  names CDSCO as the source.

## Load on the site

- Alerts: 1 call a month. The weekly run reads about 6 calls (3 months of each list) and the new months.
- Sites: 10 calls. Approvals: 1 call a year, 2 each week. Approved drugs and brand names: 1 call each (22 MB).
  Devices: 4 calls (253 MB in all). Documents: 45 calls.
- Files: 2 calls per document (the download page, then the file).
- 2 s or more between calls, one worker per list. The site answered each JSON call in 0.2 to 0.4 s.
