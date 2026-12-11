# cdsco

Scraper family for the Central Drugs Standard Control Organisation (CDSCO), catalogue id F19. It collects:

- the monthly drug alerts: "Not of Standard Quality" (NSQ) and spurious drug samples, one record per sample;
- the list of approved drug manufacturing sites, one record per licence row.

The source is the public pages of https://cdscoonline.gov.in/CDSCO, which https://cdsco.gov.in shows. Details of the
pages, calls, gates and terms: [docs/SOURCE.md](docs/SOURCE.md).

The family is not on scrape.s1d.me yet. Until it is, the records go to the private repo `insightLegion/cdsco-data`
("GitHub mode" below).

## Already in the lab

Checked on 2026-12-11.

| Where | What | Count |
|---|---|---|
| scrape-hub `projects` (493 projects) | a project with `cdsco` in its name or target | 0 |
| `s1d-labs` repos (53) | code that names `cdsco` (GitHub code search) | 0 |
| `ws_trideep.medproc.cdsco_nsq` | NSQ and spurious alerts 2019-01 to 2026-06, from the MedCheck data set (CC0), source type `portal_json` (the same calls as this family) | 6,155 (3,079 state lab, 3,029 central lab, 46 spurious, 1 with no section) |
| `ws_trideep.medproc.nsq_firm_awards` | NSQ makers that won medical corporation awards (name match, 2026-11-14) | 322 |
| other `ws_*` databases | tables named like cdsco, nsq, spurious, manuf | 0 |
| manufacturing licences | anywhere in the lab | 0 |

What this means for the family:

- The MedCheck counts equal the site's counts for 2020-01, 2023-01, 2025-01, 2026-01 and 2026-03. The family does not
  read those months again.
- From 2026-04 the site has changed: 2026-04 has 120 rows on the site and 121 in MedCheck, 2026-05 has 162 and 155,
  2026-06 has 193 and 159. States report late. So the family reads NSQ from 2026-04.
- Spurious alerts start in 2025-06 on the site (the site gives the years 2025 and 2026 only). The family reads all of them
  (50 rows), because they are few.

## Projects and tasks

One task, `crawl` (`crawl.py`), serves two projects (`family.py`). Both use the host `cdscoonline.gov.in` through the hub's
Indian proxies (`proxy="IN"`), with a health check on its small `reportingYears` call.

| Project | Queue item | Records |
|---|---|---|
| `cdsco-drug-alerts` | one month of one list: `nsq:2026-10`, `spurious:2026-09` | one per sample (`alert`) |
| `cdsco-manufacturing-sites` | the whole list, 10 pages: `sites` | one per row (`licence`) |

- An item stores records only when the list loads whole: the row count must equal the count that the site gives.
- The last 3 months of each list and the `sites` item have the ISO week in their key (`nsq:2026-10@2026-W50`). The weekly
  `setup` workflow (Monday) thus queues them again. Older months keep one key and are read once.
- Speed: `max_workers` 2 (sites: 1), `threads` 1, `delay_ms` 2000 (lab rule 4). The task waits 2 s or more after each call.
- After 3 items fail one after the other, the task stops and closes its run as failed, for a person to check the site.

## Records

Record ids come from the row content, because the lists have no id of their own: `nsq-2026-10-<12 hex>`,
`spurious-2025-08-<12 hex>`, `site-<12 hex>`. A second copy of the same row gets `-2`. A row that the site changes gets a
new id.

Alert fields (`kind` `nsq` or `spurious`):

- every field of the site, without its `str_` or `dt_` prefix: `product_name` (spurious: `product_name_from_dtl`),
  `brand_name`, `batch_no`, `manufacturing_date`, `expiry_date`, `manufactured_by`, `nsq_result`, `reporting_source`,
  `reported_by_lab_or_state`, `reporting_month_year`; spurious also `nsq_remarks`, `firm_reply`,
  `spurious_manufactured_by`, `spurious_manufacturer_name`;
- added: `kind`, `month` (`YYYY-MM`), `mfg_month`, `expiry_month` (`YYYY-MM`, or null), `manufacturer_name` (the firm's
  name read from `manufactured_by`), `manufacturer_pin` (the last 6-digit PIN code in it), `source_url`.

Site fields (`kind` `site`):

- `licence_no`, `premise_name`, `loan_premise_name` (`-` = none), `premise_address`, `site_type`, `form_no`,
  `issue_date`, `expiry_date`, as the site gives them;
- added: `issue`, `expiry` (`YYYY-MM-DD`), `state`, `district` (the two address parts before `India`).

## Run the check

```
python3 -m venv ~/.venvs/cdsco && ~/.venvs/cdsco/bin/pip install -r requirements.txt pytest \
  "scrape-hub-client @ git+https://github.com/s1d-labs/runner@sdk-stable#subdirectory=sdk"
source ~/.venvs/cdsco/bin/activate
python -m pytest tests -q                                   # parsers, on saved answers in tests/fixtures
scrape-check --items 4                                      # 4 alert months against a local stand-in hub
scrape-check --items 1 --project cdsco-manufacturing-sites  # the sites list
python crawl.py --local nsq:2026-10                         # one item, records to stdout
```

The site answers the box directly (Indian IP), so `myproxy` is not necessary there. The `check` workflow runs the tests on
every push. It runs `scrape-check --items 4` only when the site answers the GitHub runner. On 2026-12-11 the site did not
answer (timeouts), so the end-to-end check runs on the box.

## GitHub mode (until the family is on scrape.s1d.me)

```
python crawl.py --github OUT [KEY ...]
```

- Without KEY it reads the months that have no file in OUT, the last 3 months of each list, and the sites list.
- It writes `OUT/nsq/<YYYY-MM>.jsonl`, `OUT/spurious/<YYYY-MM>.jsonl` and `OUT/manufacturing-sites.jsonl`: one record per
  line, `{"id": ..., ...}`, sorted by id. A list that loaded whole replaces its file. An empty file is a month with no rows.
- GitHub's runners cannot reach the site, so this runs on the box: `tools/refresh_data.sh` reads what is due into the clone
  `~/work/cdsco-data` of the private repo `insightLegion/cdsco-data`, then commits and pushes. Run it about once a week
  (the site adds a month about every month). The git history keeps the old versions of each list.

`tools/match_suppliers.py` reads OUT and a CSV export of `ws_trideep.medproc.medcorp_bids`. It gives one row per NSQ maker:
alerts, months, licences in the sites list, and awards (`Accepted-AOC`) of the medical corporations. It matches on the
name only, so each row is an indicator (lab rule 7), not a link.

## Decisions

1. **JSON calls, not PDFs.** The NSQ viewer gives every month from 2019-01 as JSON. The old monthly PDFs are not necessary,
   so there is no PDF parser and no layout risk.
2. **NSQ from 2026-04.** Older months are in `ws_trideep` and their counts equal the site's (lab rule 1). Set `FIRST["nsq"]`
   in `family.py` to `"2019-01"` to read all months from the source (about 90 calls).
3. **Read the last 3 months again each week.** States report late, and the site changes past months.
4. **Ids from the row content.** The lists have no ids. The content hash is the same on each run (scrape-check: same 654
   and 911 ids on the rerun).
5. **The sites list is one item.** 10 pages take less than 1 minute. One item gives a whole snapshot, and the total check
   finds a list that changed during the read.
6. **Keep every row as the site gives it**, also the copies and the test rows of the portal. Names and addresses are of
   firms (organisations).
7. **Private data repo.** The copyright policy of cdsco.gov.in does not allow reproduction without permission. The code
   repo is public; its fixtures are small cuts of the answers (lab practice).
8. **`proxy="IN"` in the pool.** `cdscoonline.gov.in` times out on GitHub's runners and answers the hub's Indian proxies
   (checked with `myproxy run`: 330 records of 2026-09). The GitHub mode runs on the box for the same reason.
9. **The setup workflow runs only in `s1d-labs`.** The hub trusts only `s1d-labs/<family>`. In this repo the job is skipped.

## Not done

- The family is not on scrape.s1d.me. A hub owner must add it (Runners, Families) and the code must go to `s1d-labs/cdsco`.
- No pilot on the hub: the family is not there. The box runs of 2026-12-11 are the pilot: 29 items, 0 failed, 2,549 records (1,588 NSQ
  from 2026-04 to 2026-10, 50 spurious, 911 sites), in the local clone `~/work/cdsco-data`.
- The Alerts page PDFs (300 notices, 2010 to 2026), the new drug approvals (drugs@CDSCO) and the banned drugs list are not
  collected (docs/SOURCE.md).
- The full manufacturing licence registers are with the State Licensing Authorities. This family has only the 911 rows
  that firms added on SUGAM. ONDLS (statedrugs.gov.in) has no public list of them: only a one-licence lookup with a
  captcha and an OTP (docs/SOURCE.md).
- `manufacturer_name` is read from free text. Some names keep a part of the address.
- `match_suppliers.py` is a name match. Before a report, check each firm on GSTIN, CIN or the licence number.
