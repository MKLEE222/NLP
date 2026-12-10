# Cross-document reuse of native BPE blocks

This screen uses the original native ICML recurrence and confirms full IDs
against ordinary tiktoken. For each raw miss it records disjoint aligned
4, 8 and 16 byte blocks separately. A receipt records bytes, entry AC state,
distance from BOS capped at 256, all distinct block-external predecessor
locations and exact IDs actually read, and the resolved internal IDs.
Train on the frozen router development documents and test on the disjoint
FLORES and WTQ panels. Output reports byte matches, exact execution interface
matches and coverage with only 1,024 training entries ranked by frequency.
Software output cache on and off are reported separately. Bypassed pieces
do not contribute rows.

This is a conservative trace signature and its lookup is offline. It is
stronger than a range-based predicate and can miss valid reuse. It does
not measure the cost of matching a block, checking conditions, copying
live-out states, emissions or whole-request timing. Equality of the
recorded payload is verified on every signature collision. Coverage is
among sampled aligned blocks, excluding short/remainder bytes.
