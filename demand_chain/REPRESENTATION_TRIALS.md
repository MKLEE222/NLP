
# Three representation trials

Freeze vocabularies, documents, and existing pretokens. The trajectory
audit verifies ordinary full IDs. Its 8-byte report concerns aligned
blocks entering the raw kernel with the exact piece cache forced on.

- Live state: report position counts for references from later byte
  steps, membership in the final token backtrace, and their union. This
  is observed-suffix information. It does not authorize dropping live
  positions in a production decoder.
- Cross-byte structure: rank traces on development data using candidate
  length, top-check/centroid branch, resolved skip, and the ordered
  relative distances of all actual predecessor reads. With the most
  frequent 1,024 structures, count hits whose bytes were absent from the
  same structure during training. Compare to 1,024 byte strings. Report
  existing cross-domain split and a deterministic table-only document
  split. Shape equality does not establish cross-byte token equivalence
  or a cheap decoder. This is an offline indicator.
- Eager streaming: compare original cleanup after each byte with cleanup
  at consumer checkpoints, retaining per-byte frontier maintenance.
  Both use the same checks at consumer chunks 1/8/32 inside real pretokens,
  then flush at each actual piece boundary. Compare all token IDs and
  cumulative emissions at every checkpoint. Report timing only where
  both match, with mismatches counted explicitly as failures of this
  prototype. Full request time includes the shared regex and result Vec,
  excludes vocab init, and does not imply the frontend itself streams.
  No per-checkpoint latency or peak memory claim.
