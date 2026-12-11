# Source notes: CDSCO (catalogue F19)

Checked on 2026-12-11 from dev-vps-3 (Mumbai, Indian IP). Numbers are from the site on that day.

## Hosts

- `cdsco.gov.in`: the main site (OpenCms). Notices, circulars, alerts as PDFs.
- `cdscoonline.gov.in/CDSCO`: the SUGAM portal (Java). Public lists and their JSON calls.
- Both hosts answer HTTP 200 from the box (Indian IP) and through the hub's Indian proxies (`myproxy`).
- `cdscoonline.gov.in` does not answer GitHub's runners: each call timed out after 90 s in the `check` workflow
  (2026-12-11). So the pool projects use `proxy="IN"`, and the GitHub mode runs on the box.
- `robots.txt`: HTTP 404 on both hosts.

## Drug alerts: NSQ and spurious drugs (collected)

- Page: https://cdsco.gov.in/opencms/opencms/en/Notifications/nsq-drugs/. It shows an iframe of
  https://cdscoonline.gov.in/CDSCO/viewPublicNSQDrug, with two tabs: "NSQ Drugs" and "Spurious Drugs".
- A notice of 2025-08-28 on the Alerts page says that the NSQ alerts moved to this "new link". The viewer has every month
  from 2019-01, so the old monthly PDFs are not necessary.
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

## Other parts of the site (not collected)

- Alerts page https://cdsco.gov.in/opencms/opencms/en/Alerts/: 300 rows (title, release date, PDF, size) from 2010 to
  2026: drug alerts, theft alerts, circulars. The PDFs open with
  `/opencms/opencms/system/modules/CDSCO.WEB/elements/download_file_division.jsp?num_id=<base64 id>`.
- New drug approvals ("drugs@CDSCO"): https://cdscoonline.gov.in/CDSCO/cdscoDrugs with the calls `getApprovalYears`,
  `getApprovalMonths`, `loadDrugApprovals`, `loadRecentApprovals`; and `/CDSCO/cdscoAppDrugs` with `cdscoAppDrugsList`.
- Banned drugs (`/opencms/opencms/en/BannedDrugs`), the list of LVP manufacturers (Central Licences Approving Authority
  page, 2018), and the Online System for Medical Devices (cdscomdonline.gov.in).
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
- Result: the records stay in a private repo (`insightLegion/cdsco-data`) until the family is on scrape.s1d.me. The code
  repo is public and holds only small test fixtures (lab practice).

## Load on the site

- Alerts: 1 call a month. The weekly run reads about 10 calls (3 months of each list, and the new months).
- Sites: 10 calls.
- 2 s or more between calls, one worker per list. The site answered each call in 0.2 to 0.4 s.
