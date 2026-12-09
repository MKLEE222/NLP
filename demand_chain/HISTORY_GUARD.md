# Predecessor range test with known candidate bytes

With a longest candidate of byte length L ending at prefix p, a real
predecessor probe at p-s (0 < s < L < p) has a known suffix ending at byte
L-s of the candidate. Retain up to four bytes of this suffix in the build
step. A predecessor token either ends with all the retained bytes or is
itself a shorter suffix of those bytes. Both cases are unioned over all
non-root forest nodes. This over-approximates possible predecessor values.
When the union is wholly inside or wholly outside the original valid
forest-ID range, a one-byte per-candidate tag replaces the first online
history read. Mixed cases use the original test. The fallback centroid
search is unchanged. A tagged result is also checked against the original
test on every real use in the untimed audit. Full reference IDs are checked
on all timed documents.

Forced cache on and off, shared spelling and regex, same ID output, pinned
CPU, two runner replicas. Compare byte_guard with byte_eager. One tag
lookup replaces the history read, so saved reads do not imply lower
latency. The tag build is shared and outside request timings. These are
steady-state request measurements, not session cost or hardware counters.
