# Research evaluation and public-release notes

- Benchmark snapshot: 55 audited page rows from 10 pseudonymized domain groups.
- The processed export has no crawl-date field; no date window is asserted.
- `high_extractability_tier` is a proxy label formed from four downstream checks; it is not a live AI citation label.
- The model input list contains 16 upstream structural/technical fields.
- Logistic Regression uses fixed C=1.0; imputation and scaling are fit within each training fold.
- Four domain-grouped folds keep all pages from each domain together.
- The rule-based readiness score and rule-plus-RF hybrid are not fair baselines: they consume the composite readiness score, which overlaps components used to define the target. Do not use their scores to support model-comparison claims.
- Public CSV and benchmark JSON remove page URLs and hostnames and use stable pseudonymous group IDs.
- The populated SQLite database is excluded from the public release. The schema is retained and the app can initialize a fresh local database.
- No AI citation observations were present in the supplied database snapshot.
