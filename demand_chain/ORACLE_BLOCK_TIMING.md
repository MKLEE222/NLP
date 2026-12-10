# Oracle timing for eight-byte ICML replay

A uses the existing byte eager kernel. B uses the planned loop with an empty
plan. C uses the same loop with an already supplied plan. By design all three
force the same whole-piece cache on. Development-frequency sorting keeps
1,024 entries. The held-out trace supplies only location and entry index;
the stored eight IDs and exit matcher state are strictly development data,
checked for equality against each held-out hit. All three produce fresh
owned full IDs and compare them to independent full tokenization.

RESULT fields are vocabulary, file count, C wins vs A, hits, opportunities,
all raw miss bytes, A-C mean us/document, (A-C)/all opportunities ns,
B-A mean us/document, B-C mean us/document, ratio of summed medians A/C.
FIT reports entries, offline seconds including trace load and plan selection,
and binary dictionary payload bytes. Each plan entry is three machine words
in the executable. Source matching, table load, plan materialization and
reference checks are outside timed requests. Request regex, dictionary
lookup, cache, plan traversal, state restoration and full IDs are inside.
This is an offline opportunity measurement, not an online match benchmark.
