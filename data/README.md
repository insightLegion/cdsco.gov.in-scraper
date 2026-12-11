# Records (GitHub mode)

Records of the `cdsco` scraper, read from the public pages of the Central Drugs Standard Control Organisation (CDSCO):
cdscoonline.gov.in, cdscomdonline.gov.in and cdsco.gov.in. Cite CDSCO as the source.

- `nsq/<YYYY-MM>.jsonl`: "Not of Standard Quality" drug samples of one reporting month (2019-01 on). An empty file is a
  month with no rows on the site (yet).
- `nsq-pdf/<YYYY-MM>.jsonl`: the NSQ samples of the monthly PDF lists before 2019 (2013-02 to 2018-12), read from the
  table text of each list. Check a field against `raw` (the whole row) before you use it.
- `spurious/<YYYY-MM>.jsonl`: spurious drug samples of one reporting month (2025-06 on).
- `manufacturing-sites.jsonl`: the approved manufacturing sites (licences) that firms added on SUGAM.
- `approvals/<YYYY>.jsonl`: the drug approvals of drugs@CDSCO, by year of approval (2018 on).
- `approved-drugs.jsonl`: the list "Approved Drugs by CDSCO" (new drugs, dates from 1961).
- `brand-names.jsonl`: the brand names that drug manufacturers gave under rule 84AB of the Drugs Rules, with the firm and
  its manufacturing licence number.
- `devices/<list>/<YYYY>.jsonl`: the medical device licences, by year of issue. Lists: `md-manufacture`, `md-import`,
  `ivd-manufacture`, `ivd-import`.
- `documents/<section>.jsonl`: the documents that a page of cdsco.gov.in lists (`/` in the page path is `--`).
- `files.jsonl`: the file of each document, on the GitHub Releases of this repo (`tag`, `asset`), with its SHA-256.
- `text/<tag>/<num_id>.txt.gz`: the text of each file (pdftotext, or tesseract OCR for scans), and a `.json` file with
  its pages, characters and engine.

One record per line, `{"id": ..., "kind": ..., ...}`, sorted by id. The fields are in the README of the repo ("Record
fields"). A run replaces the file of each list that it read whole; the git history keeps the old versions. The ids are the
record ids that the family gives the hub.

Phone numbers and e-mail addresses in the address fields are replaced with `[phone]` and `[email]`.
