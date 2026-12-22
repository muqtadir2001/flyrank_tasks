# Public release checklist

- [x] Paper avoids client names, client URLs, and private search queries.
- [x] Benchmark CSV removes raw page URLs and run identifiers.
- [x] Domain groups are pseudonymized while preserving grouped validation.
- [x] Populated local SQLite database is excluded; schema remains in source control.
- [x] Rule-based and hybrid metrics with target overlap are excluded from claims.
- [x] Paper distinguishes extractability proxy prediction from observed AI citation likelihood.
- [ ] Confirm the canonical GitHub repository URL and add it to the paper.
- [ ] Enable GitHub Pages: Settings → Pages → Source: GitHub Actions.
- [ ] Push to `main`, wait for deployment, and verify the public paper.
- [ ] Replace `PENDING_DEPLOYMENT` in `submission/paper_url.txt` with the exact deployed URL (one line only).
- [ ] Re-run the public-release scan on the final pushed repository.
