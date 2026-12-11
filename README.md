# cdsco

Scraper family for the Central Drugs Standard Control Organisation (CDSCO), catalogue id F19. It collects these public
records:

- the monthly drug alerts: "Not of Standard Quality" (NSQ) and spurious drug samples, one record per sample (2019 on
  from JSON, 2013 to 2018 from the tables of the monthly PDF lists);
- the approved drug manufacturing sites that firms added on SUGAM, one record per licence row;
- the drug approvals of drugs@CDSCO, one record per approved drug of an application, and the list "Approved Drugs by
  CDSCO" (new drugs from the 1970s on);
- the brand names that drug manufacturers gave under rule 84AB of the Drugs Rules, with their manufacturing licence
  numbers;
- the medical device licences (manufacture and import, devices and in-vitro diagnostics), one record per device or model;
- the document lists of 45 pages of cdsco.gov.in (alerts, approvals, notices, rules), the files of these documents, and
  their text.

The sources are three CDSCO hosts: `cdscoonline.gov.in` (SUGAM), `cdscomdonline.gov.in` (medical devices) and
`cdsco.gov.in`. Details of the pages, calls, gates and terms: [docs/SOURCE.md](docs/SOURCE.md).

The family is not on scrape.s1d.me yet. Until it is, the records go to [data/](data/) in this repo ("GitHub mode" below).

## Already in the lab

Checked on 2026-12-11.

| Where | What | Count |
|---|---|---|
| scrape-hub `projects` (493 projects) | a project with `cdsco` in its name or target | 0 |
| scrape-hub `projects` | a project for medical device licences or drug approvals | 0 |
| `s1d-labs` repos (53) | code that names `cdsco` (GitHub code search) | 0 |
| `ws_trideep.medproc.cdsco_nsq` | NSQ and spurious alerts 2019-01 to 2026-06, from the MedCheck data set (CC0) | 6,155 |
| `ws_trideep.medproc.nsq_firm_awards` | NSQ makers that won medical corporation awards (name match, 2026-11-14) | 322 |
| the 12 `ws_*` databases | other tables named like cdsco, nsq, spurious, device, approval, licence, sugam | 0 |

The MedCheck copy and the site, month by month (2019-01 to 2026-06, 90 months):

- 77 months have the same count.
- 8 months differ only by rows that the site gives two times (MedCheck keeps one copy).
- 5 months have other changes on the site: 2020-04, 2025-04, 2026-04 (120 on the site, 121 in MedCheck), 2026-05 (162 and
  155) and 2026-06 (193 and 159). States report late.

So the family reads NSQ again from 2019-01: the site is the current source, and the MedCheck copy is a snapshot.

## Records in data/

Counts from the files on 2026-12-11.

| Folder or file | What | Records |
|---|---|---|
| `nsq/<YYYY-MM>.jsonl` | NSQ samples, 2019-01 to 2026-12 (96 months, 2 empty) | 7,279 |
| `nsq-pdf/<YYYY-MM>.jsonl` | NSQ samples of the monthly PDF lists, 2013-02 to 2018-12 (70 months) | 1,674 |
| `spurious/<YYYY-MM>.jsonl` | spurious samples, 2025-06 to 2026-12 | 50 |
| `manufacturing-sites.jsonl` | approved manufacturing sites | 911 |
| `approvals/<YYYY>.jsonl` | drug approvals, 2018 to 2026 | 5,302 |
| `approved-drugs.jsonl` | Approved Drugs by CDSCO (dates from 1961) | 9,013 |
| `brand-names.jsonl` | brand names of manufacturers (rule 84AB): firm, licence number, generic name, brand | 110,608 |
| `devices/md-manufacture/<YYYY>.jsonl` | medical device manufacturing licences | 84,583 |
| `devices/md-import/<YYYY>.jsonl` | medical device import licences | 26,465 |
| `devices/ivd-manufacture/<YYYY>.jsonl` | in-vitro diagnostic manufacturing licences | 30,080 |
| `devices/ivd-import/<YYYY>.jsonl` | in-vitro diagnostic import licences | 46,340 |
| `documents/<section>.jsonl` | document lists of 45 pages (6,807 documents; some are on 2 pages) | 7,495 |
| `files.jsonl` | the files of the documents (on GitHub Releases) | in progress |
| `text/<release>/<num_id>.txt.gz` | the text of each file | in progress |

## Projects and tasks

One task, `crawl` (`crawl.py`), serves six projects (`family.py`). All use the hub's Indian proxies (`proxy="IN"`).

| Project | Host | Queue item | Records |
|---|---|---|---|
| `cdsco-drug-alerts` | cdscoonline.gov.in | one month of one list: `nsq:2026-10`, `spurious:2026-09` | one per sample (`alert`) |
| `cdsco-manufacturing-sites` | cdscoonline.gov.in | the whole list, 10 pages: `sites` | one per row (`licence`) |
| `cdsco-drug-approvals` | cdscoonline.gov.in | one year: `approvals:2026`; the whole list: `approved-drugs` | one per row (`approval`) |
| `cdsco-brand-names` | cdscoonline.gov.in | the whole list, one call: `brands` | one per row (`brand`) |
| `cdsco-device-licences` | cdscomdonline.gov.in | one list: `devices:md-manufacture` | one per row (`device`) |
| `cdsco-documents` | cdsco.gov.in | one page: `docs:Notifications/Alerts` | one per document (`document`) |

- An item stores records only when the list loads whole. For the JSON lists the row count must equal the count that the
  site gives.
- The ISO week is in the key of the items that change: the last 3 months of each alert list, the last 2 approval years,
  the sites list, the approved drugs, the brand names, the device lists and the document lists (`nsq:2026-10@2026-W50`). The weekly `setup` workflow (Monday)
  thus queues them again. Older months and years keep one key and are read once.
- Speed: `max_workers` 2 for the alerts, 1 for the other projects; `threads` 1, `delay_ms` 2000 (lab rule 4). The task
  waits 2 s or more after each call.
- After 3 items fail one after the other, the task stops and closes its run as failed, for a person to check the site.
- The pool task reads the document lists only. The files and their text come from the GitHub mode (below).

## Record fields

Record ids come from the row content, because the lists have no ids of their own: `nsq-2026-10-<12 hex>`,
`spurious-2025-08-<12 hex>`, `site-<12 hex>`, `appr-2025-<12 hex>`, `newdrug-<12 hex>`, `brand-<12 hex>`,
`dev-md-import-<12 hex>`. A second copy of the same
row gets `-2`. A row that the site changes gets a new id. Documents use the site's own id: `doc-<num_id>`.

Alerts (`kind` `nsq` or `spurious`):

- every field of the site, without its `str_` or `dt_` prefix: `product_name` (spurious: `product_name_from_dtl`),
  `brand_name`, `batch_no`, `manufacturing_date`, `expiry_date`, `manufactured_by`, `nsq_result`, `reporting_source`,
  `reported_by_lab_or_state`, `reporting_month_year`; spurious also `nsq_remarks`, `firm_reply`,
  `spurious_manufactured_by`, `spurious_manufacturer_name`;
- added: `month` (`YYYY-MM`), `mfg_month`, `expiry_month` (`YYYY-MM`, or null), `manufacturer_name` (the firm's name read
  from `manufactured_by`), `manufacturer_pin` (the last 6-digit PIN code in it), `source_url`.

Manufacturing sites (`kind` `site`):

- `licence_no`, `premise_name`, `loan_premise_name` (`-` = none), `premise_address`, `site_type`, `form_no`,
  `issue_date`, `expiry_date`, as the site gives them;
- added: `issue`, `expiry` (`YYYY-MM-DD`), `state`, `district` (the two address parts before `India`).

Drug approvals (`kind` `approval`):

- every field of the site, without its `str_`, `dt_` or `num_` prefix: `form_id`, `division_id`, `purpose`,
  `man_unit_name` (the applicant), `address`, `drug_name`, `pct_name`, `composition`, `manuf_addr` (the manufacturing
  sites, with `<br>` between them), `dosage`, `indication`, `applied_for` (Bulk Drug, Finished Formulation),
  `closure_dt`, `closure_date`;
- added: `year` (the year of the call), `approved` (`YYYY-MM-DD` of `closure_date`).

Approved drugs (`kind` `approved_drug`):

- `drug_name`, `composition`, `indication`, `closure_dt` (the date as the site gives it, in 9 forms), `man_unit_name`;
- added: `approved` (ISO date, month or year of `closure_dt`; null for 3 rows).

Brand names (`kind` `brand`): `firm_name`, `license_number` (the State manufacturing licence), `generic_name`,
`brand_name`, as the site gives them. Some `firm_name` values are addresses.

NSQ rows from the PDF lists (`kind` `nsq_pdf`, `alert_pdfs.py`):

- `product_name`, `batch_no`, `manufacturing_date`, `expiry_date`, `manufactured_by`, `nsq_result`, `reported_by`: the
  table cells, as the list gives them (only spaces made single); a field that the parser cannot read with confidence is
  null;
- `raw` (the whole row, cells joined with ` | `), `serial` and `section` (as in the list), `num_id`, `list_title`,
  `month` (the month that the list is for), `ocr`, `list_complete` (the serial numbers of the list are 1 to N);
- ids: `nsqpdf-<num_id>-<place in the list>`.

Device licences (`kind` `device`):

- every field of the site, without its `str_` prefix and without `rownum`: `licencetype`, `address` (the licence holder:
  name, address), `premises_add` (import lists: the legal and actual manufacturing sites abroad), `licence_no` (licence
  number and issue date in one text), `devicename`, `classname` (Class A to D), `intended_use`, `brandname`, `modelname`,
  `instname` (`CLA - CDSCO`, or `SLA - <state>`: the authority), `formno`, `formid`, `permissionid`;
- added: `list`, `holder` (the first line of `address`), `licence` (the number), `issued` (`YYYY-MM-DD`).

Documents (`kind` `doc`):

- the columns of the page's table, in snake case (`title`, `release_date`, and others such as `wc_number`, `products`);
- added: `section`, `table` (the table's heading), `num_id`, `release` (`YYYY-MM-DD`), `size_kb`, `url`.

Files (`data/files.jsonl`, one line per document file): `num_id`, `tag` (the GitHub release), `asset`, `ext`, `bytes`,
`sha256`, `file_url` (the address on cdsco.gov.in), `last_modified`, `fetched`; or `error`.

Text (`data/text/<tag>/<num_id>.txt.gz`): the text of the file. The `.json` file next to it gives `pages`, `chars`, `ocr`
and `engine` (`pdftotext` or `tesseract`).

### Contact details

The repo is public, so the GitHub mode removes contact details from the address fields (lab rule 3). E-mail addresses
become `[email]`. A number after a phone label ("Contact Number", "Telephone No.", "FAX", "Tel", "Phone"), and a number of
10 digits or more in 3 groups or less, become `[phone]`. Plot and survey numbers stay. The hub records and the bucket copy
(`from-box/cdsco/devices-raw/`) keep the whole rows.

## Run the check

```
python3 -m venv ~/.venvs/cdsco && ~/.venvs/cdsco/bin/pip install -r requirements.txt pytest \
  "scrape-hub-client @ git+https://github.com/s1d-labs/runner@sdk-stable#subdirectory=sdk"
source ~/.venvs/cdsco/bin/activate
python -m pytest tests -q                                      # parsers, on saved answers in tests/fixtures
scrape-check --items 4                                         # 4 alert months against a local stand-in hub
scrape-check --items 1 --project cdsco-manufacturing-sites     # the sites list
scrape-check --items 10 --project cdsco-drug-approvals         # 9 years of approvals, and the approved drugs
scrape-check --items 1 --project cdsco-brand-names             # the brand names (one call, 18.6 MB)
scrape-check --items 1 --project cdsco-device-licences         # the biggest device list (113 MB)
scrape-check --items 2 --project cdsco-documents               # 2 document pages
python crawl.py --local nsq:2026-10                            # one item, records to stdout
```

The CDSCO hosts answer the box directly (Indian IP), so `myproxy` is not necessary there. The `check` workflow runs the
tests on every push. It runs `scrape-check --items 4` only when the site answers the GitHub runner. On 2026-12-11 no CDSCO
host answered GitHub's runners (timeouts), so the end-to-end check runs on the box. Results on 2026-12-11: OK for all six
projects, with the same record ids on the rerun.

## GitHub mode (until the family is on scrape.s1d.me)

```
python crawl.py --github data [KEY ...]
```

- Without KEY it reads the alert months and approval years that have no file or are recent, the sites list, the approved
  drugs, the brand names, the 4 device lists and the 45 document lists.
- A list that loaded whole replaces its file: one record per line, `{"id": ..., ...}`, sorted by id. An empty file is a
  month with no rows. The git history keeps the old versions.
- The device lists have one file per year of issue, so that each file stays under GitHub's 50 MB warning (the biggest is
  34 MB).
- With `RAW_DIR` set, it also keeps each device answer whole (gzip) in that folder, for the bucket.

`tools/fetch_files.py` fetches the file of each listed document that is not in `data/files.jsonl` yet. It puts the files on
GitHub Releases of this repo (`files-00`, `files-01`, ...: one release per 1,000 document ids), adds their lines to
`data/files.jsonl` and pushes. It skips the staff pages (`FILES_SKIP` in `family.py`), waits 2 s after each call and stops
on a 403 or 429. The first run (2026-12-11) has 6,531 documents to fetch: 902 were done after 77 minutes.

Each push of `data/files.jsonl` starts the `text` workflow on GitHub Actions. It reads the new files in 4 shards with
`pdftotext`. A PDF with less than 200 characters a page is a scan: `tesseract` (English, 300 dpi) reads it. The workflow
commits the text to `data/text/`.

`tools/refresh_data.sh` does the weekly work on the box: the GitHub mode, then the files of new documents, then the bucket
copy of the device answers. Run it from its own clone (`~/work/cdsco-fetch`), because it pulls, commits and pushes. After a
403 or 429 it writes `~/cdsco-files/STOP`, and later runs do nothing until a person checks the site and removes the file.
To run it each Monday, add this line with `crontab -e`:

```
17 3 * * 1 git -C $HOME/work/cdsco-fetch pull -q --rebase && flock -n /tmp/cdsco-refresh.lock sh $HOME/work/cdsco-fetch/tools/refresh_data.sh >> $HOME/cdsco-files/refresh.log 2>&1
```

`tools/match_suppliers.py` reads `data/` and a CSV export of `ws_trideep.medproc.medcorp_bids`. It gives one row per firm
name of the CDSCO lists: NSQ alerts (also the PDF rows of 2013 to 2018), site licences, device licences, drug approvals, brand licence numbers, and awards
(`Accepted-AOC`) of the medical corporations. It matches on the name only, so each row is an indicator (lab rule 7), not
a link. Its output stays out of this public repo. On 2026-12-11: 9,515 firm names, 1,148 of them with the name of an award
winner.

## Decisions

1. **The records are in this public repo.** CDSCO's lists are public records, and Sarthak gave permission (2026-12-11).
   `data/README.md` asks users to cite CDSCO.
2. **No contact details in the public copy** (lab rule 3, see "Contact details"). The bucket keeps the whole device rows.
3. **JSON calls first.** The NSQ viewer, the approvals lists, the brand names and the device lists give JSON. PDF tables
   are parsed only where no JSON exists: the NSQ lists before 2019. The parser reads the columns from the text positions
   (`pdftotext -layout`). Its check on the lists of 2019-01 to 2025-06, which also have JSON: 97.9% of the PDF batch numbers
   (3,959 of 4,045 rows) are in the JSON of the same month.
4. **NSQ from 2019-01, from the source.** The MedCheck copy is a snapshot, and the site changes past months ("Already in
   the lab").
5. **Read again what changes.** The last 3 months of each alert list and the last 2 approval years, each week. States
   report late, and the site changes past months.
6. **Ids from the row content** where the list has no ids. The content hash is the same on each run (scrape-check: same ids
   on the rerun). Documents keep the site's `num_id`.
7. **One call per item where the site allows it.** One device list is one call (23 to 113 MB, 3 to 10 s). One approval year
   is one call. The brand names (18.6 MB) and the approved drugs (3.5 MB) are one call each. The sites list is one item of 10 pages, so the total check finds a list that changed during the read.
8. **Device files split by year of issue.** A whole list in one file is up to 128 MB, and GitHub refuses files over
   100 MB.
9. **Files on GitHub Releases, not in git.** The first 253 files are 109 MB. Releases keep them out of the
   git history. Each line of `data/files.jsonl` has the file's SHA-256.
10. **Text on GitHub Actions** (lab decision 2026-11-11: OCR and PDF work run on the runners). The box only fetches.
11. **`proxy="IN"` in the pool.** No CDSCO host answers GitHub's runners. The hub's Indian proxies and the box get answers.
12. **Keep every row as the site gives it**, also the copies and the test rows of the portal. Names and addresses are of
    firms (organisations).
13. **The setup workflow runs only in `s1d-labs`.** The hub trusts only `s1d-labs/<family>`. In this repo the job is
    skipped.

## Not done

- The family is not on scrape.s1d.me. A hub owner must add it (Runners, Families), and the code must go to
  `s1d-labs/cdsco`. No pilot on the hub was possible. The box runs of 2026-12-11 are the pilot (counts above).
- The weekly refresh is not scheduled yet. Add the cron line above.
- The first file fetch is in progress (902 of 6,531 documents after 77 minutes). The text follows on GitHub Actions.
- The PDF parser does not read every layout. Known gaps: lists in which serial numbers share lines (2024-04: 36 of 55
  rows), one OCR scan (2021-06: no rows), the revised list of April 2018 (no rows), and some 2014 rows with mixed columns
  (`raw` keeps the whole row). 2013 to 2018: 70 of 71 months (the Alerts page has no list for 2013-10), 1,674 rows; 79 of
  80 lists (with revised and spurious lists) have serial numbers 1 to N.
- The lists of notified bodies (19) and medical device testing laboratories (117) of cdscomdonline.gov.in are not
  collected. Their calls are POST with a CSRF token from the page.
- The full manufacturing licence registers are with the State Licensing Authorities. This family has the 911 rows that
  firms added on SUGAM, and the 1,764 licence numbers of the brand names list. ONDLS (statedrugs.gov.in) has no public list of them: only a one-licence lookup with a
  captcha and an OTP (docs/SOURCE.md).
- `manufacturer_name` (alerts) and `holder` (devices) are read from free text. Some names keep a part of the address.
- `match_suppliers.py` is a name match. Before a report, check each firm on GSTIN, CIN or the licence number.
