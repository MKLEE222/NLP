# Suffix certificates from boundary merge deadlines

Exploratory G1 analysis only, after synthetic tests. No timed replacement or G3 access. Density-Root3 stays fixed.

## Claim and proof

Within one ordinary byte piece use greedy minimum rank on adjacent concatenations, leftmost ties, unique ranks and byte coverage. Let t be the longest vocabulary suffix of x = pt. Require that greedy encoding of t alone gives [t]. During this isolated run record (y,d) every time its leftmost token y is consumed with deadline d equal to the maximum merge rank since its creation through consumption. For each byte b define

    m(y,b) = min {rank(uy) : u,uy in V and last(u)=b}

with empty minimum infinity. Mark b forbidden for t if any recorded event has m(y,b) <= d. If p is empty or its last byte is unmarked then E(x) = E(p) ++ [t].

Until a first crossing, each side follows its own greedy order by restriction. If the right side is unfinished, its current leftmost token y survives until its next consumption. Let d* be the maximum isolated merge rank from the start of this epoch through that consumption. The code uses d* as deadline (even if a later merge has lower rank). At each step the best available right merge thus has rank at most d*. A crossing would have rank strictly above that maximum, impossible. Once t forms, a crossing would be a longer vocabulary suffix. This proves the factorization including ties. Recurse on p and fall back on just the unresolved prefix. A singleton needs no events.

The certificate removes the need for any forest predecessor to identify this token, given longest-suffix information and one input byte. This is a sufficient condition, not a minimum semantic set. A failed test permits no conclusion. Example with a,b,c and ab ranked before bc on abc shows why longest suffix alone fails.

## Costs and evidence

Build crossing minima by all interior splits, then replay isolated merges and union forbidden bytes. Dense masks cost 32 bytes per token (3,208,192 and 6,399,936 bytes). Interning the 9,241 and 19,103 unique masks plus u16 indices would cost 496,224 and 1,011,292 bytes before alignment and construction, with an extra dependent load. The reference uses Python integers and dictionaries. Its backward scan tries at most L suffixes per output decision with O(L²) byte work per decision for maximum length L, plus greedy fallback and delivery. A native implementation could reuse forward AC longest token matches at a cost of one scan and position storage. No claim of net savings.

Reproduce with Python 3.11, assertions enabled. Extract ranks from native-bundle.tar.gz in artifact 16606687233 and logs from artifact 16606219866 of [G2](https://github.com/MKLEE222/NLP/actions/runs/48950816826). Run from extraction root for each v in cl100k_base and o200k_base.

    python suffix_dev/audit.py ranks/$v 401/transfer.$v.log

Token-pair synthetic probe (seed 123, 50k per vocabulary) excludes whole matches and singleton suffixes. Eligible / actually correct longest / certified correct were 49884 / 48356 / 44652 and 49938 / 48908 / 46307. All vocabulary entries reconstructed individually. Synthetic pieces can be invalid UTF-8 and bypass pretokenization.

Full ordered ID differential against greedy (seed 456, 10k five-token draws per row). No mismatches. Fallback counts pieces with unresolved prefix. Probes include unsuccessful suffix lookups.

|Vocabulary|Pool|Fallback|Remaining bytes / total|Direct tokens|Probes|
|---|---|---:|---:|---:|---:|
|cl100k|all|3511|79647 / 322063|37185|620905|
|cl100k|first 1024|3247|36498 / 133538|37328|274908|
|o200k|all|2579|59808 / 349744|40744|694581|
|o200k|first 1024|2509|25669 / 120229|39796|256427|

Separately, real transfer logs reproduce online outside counts 9117/101058 and 24519/90159. The script's delta deletes all reads at multi-byte selections with at most one read, giving 49600 and 40338 fewer online closure nodes in that hypothetical graph. This is neither a bound nor an estimate for this certificate. Logs lack bytes, so no joining these populations.

Next falsification test before considering a replacement: replay the same development cache misses with bytes and actual longest matches. Check ordered IDs, count certified hops, residual prefix bytes, AC writes, mask loads and actual remaining closure. Reject acceleration claims without matched end-to-end timings including fallback, memory and construction. No candidate promoted.
