# Records (GitHub mode)

Records of the `cdsco` scraper, read from the public pages of the Central Drugs Standard Control Organisation (CDSCO):
cdscoonline.gov.in and cdsco.gov.in. Cite CDSCO as the source.

- `nsq/<YYYY-MM>.jsonl`: "Not of Standard Quality" drug samples of one reporting month (2019-01 on). An empty file is a
  month with no rows on the site (yet).
- `spurious/<YYYY-MM>.jsonl`: spurious drug samples of one reporting month (2025-06 on).
- `manufacturing-sites.jsonl`: the approved manufacturing sites (licences) that firms added on SUGAM.

One record per line, `{"id": ..., "kind": ..., ...}`, sorted by id. The fields are in the README of the repo ("Records").
A run replaces the file of each list that it read whole; the git history keeps the old versions. The ids are the record ids
that the family gives the hub.
