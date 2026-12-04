# Reproducibility archive: BPE mathematical probes

The archived sources and JSON results are historical Python experiments, not proofs or native performance claims. All archived files are checked against local Git blob hashes listed in ARCHIVE_BLOBS.txt. The installed Python standard library is the corpus; archival environment Python 3.13.5, regex 2026.5.9. Counts and timings may vary across environments.

- Structure, fringe, interval geometry, cut projection: trained dictionaries.
- Production geometry: official rank files.
- Priority repair, subtree reuse, sparse frontier: same constructed raw-byte edit panel. Distinguish measured events from end-to-end costs.
- The initial explore.py is retained for historical context.
- Historical JSONs are never overwritten by the runner.

## Reproduce
Install Python 3.13.5 and regex==2026.5.9.
From the repository root run:
```
python math_probes/run_suite.py event_diff
python math_probes/run_suite.py geometry
python math_probes/run_suite.py trained2048
python math_probes/run_suite.py trained8192
```
The driver retrieves public vocabularies, validates SHA256, and writes fresh results in math-output/<suite>. The priority probe has a historical absolute output path; the driver calls its functions directly. No private data, credentials, or input texts should be committed.

To run on GitHub Actions, create or edit math_probes/run-request.txt on bpe-math-repro and commit. This triggers the four jobs. The workflow also declares workflow_dispatch, whose button may require the workflow to exist on the default branch. No modification to main is needed.

Cross-stage viewer code and protocol are inherited from fefa50d0d19dd6212550513ae165695c279d30a8. Its original run is https://github.com/MKLEE222/NLP/actions/runs/47264066320 on bpe-cross-stage-boundaries. Do not conflate these experiments.
