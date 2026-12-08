# Exact BPE bounded router research loop

Push an experiment or a run-request change to **bpe-router-loop**. The
[workflow](../.github/workflows/bpe-router-loop.yml) builds one pinned native
binary, runs two calibration replicas, freezes one policy per vocabulary,
and runs it against the fixed controls in two confirmation replicas.
It publishes receipts and the decision in the Actions job summary. A
negative performance result is a completed experiment, not a CI failure.

## Frozen sweep and controls

All arms use the same ordinary contract: a fresh complete ID vector.
The router never introduces a regex cut. It retains the fast native
pretokenizer, exact whole-piece cache lookup and dictionary shortcuts.

- Budget policies spend at most ceil(bytes/2), bytes, or 2×bytes **candidate
  checks** per uncached piece. Candidate checks count BPE validity
  attempts, not CPU time or matcher transitions. Exhaustion truncates
  only the unfinished piece and calls ICML on that entire piece.
- Two other policies send an uncached piece to ICML if its length is
  at least 12 or 24 bytes and its first eight bytes include non-ASCII.
  These are cheap, fixed features, not language identification.
- Controls include the pinned stock tiktoken, rust-gems and ICML implementations,
  dictionary bypass, fused backtracking and the previous memo variants.
  **icml_flat** uses the same fixed-slot cache as the router, with ICML on
  every remaining miss. This separates routing from memoization.
- Telemetry is collected out of the timed path, and accounts for all
  pieces, reuse, candidate checks, direct sends and budget fallbacks.

Calibration uses byte-pinned FLORES devtest blocks and nbformat/Prism.
Confirmation uses disjoint FLORES dev blocks and Click/Sphinx files.
Existing source files are used without transforming them into artificial
long pieces. The two 24-document manifests are frozen and verified before
timing. The job that selects the candidate reads calibration receipts
only; confirmation does not rerank the five policies.

Selection maximizes the worst cohort median against the fastest tested
control per file. For review eligibility, **each vocabulary and cohort**
must reach a median at least 1.05×, win two-thirds or more of its files,
have per-file paired P95 slowdown at most 1.05×, and improve on both
replicas. This is a project gate rather than a confidence interval.
The fastest-per-file reference is a conservative observed envelope, not
another deployable selector. No benchmark automatically changes source,
opens a PR, writes back to a branch or replaces a production default.

Full-reference ID mismatches, missing cases, wrong rounds, wrong manifests
and incomplete telemetry are validation failures. The regression suite
forces rollback after partial output and includes the old o200k Rule B
witness, mixed Unicode, long repetitive text and empty input. As in the
parent benchmark, vocabulary/model setup is out of timing equally for
every method; proof and verification concern the ordinary contract.

## Read results

Open the Actions run summary and download **research-decision** for the
frozen selection, decision JSON and cohort table. The **calibration-1/2**
and **confirmation-1/2** bundles carry every timed round and native
routing counter, including failed candidates. Each push cancels older
in-progress work on the same branch. There is no recurring schedule.

To repeat by push without changing the tested algorithm, edit
`bpe_router_loop/run-request.txt` on the research branch and push.
The workflow and upstream references are pinned; the trial is bounded
to five candidates, two calibration jobs and two confirmation jobs.
