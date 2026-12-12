# Sampled run density and exact encoding

Two separate native trials. The routing decision reads four 32-byte windows and counts pairs of 0xE0–0xEF lead bytes three bytes apart. At least 13 of 116 sampled positions selects the existing verified UTF-8 loops. Documents below 128 bytes take the scalar path. Sampling is inside the timed call. The decision affects performance only. All paths emit full IDs and are checked against tiktoken before timing.

- [Discovery on the A123 backend](https://github.com/MKLEE222/NLP/actions/runs/48943136737) used FLORES devtest offsets 96,160,320,384,544,608,768,832. Across its 32 windows, dispatch took 1239.91 / 1518.55 µs (cl / o) against 1316.49 / 1535.62 for the best fixed in-house option per vocabulary. On the older 68 documents it lost to fixed A1 scalar by 2.3% / 3.0%. This motivated the second backend.
- [Second trial](https://github.com/MKLEE222/NLP/actions/runs/48943558098) used offsets 128,192,352,416,576,640,800,864. Eight 32-line windows in each of English, Chinese, Japanese and Arabic. Same source as prior work, new lines relative to the preceding trial and the three existing FLORES panels. No language label is used at runtime. A1 scalar, A1 adaptive and density_a1 use the same fixed cache policy, sentinel kernel and output contract.

## Second trial

Synthetic totals in µs: take each document's median over nine rounds, sum once per document on each runner, then average the two sums. Initialization excluded. Each column is a separate arm. These are reconstructed warm costs, not elapsed times of a concatenated stream. The Actions summary instead reports per-document paired ratios and win counts.

| Panel | vocab | density_a1 | A1 scalar | A1 adaptive | A123 dispatch | A123 adaptive | dense_a_eager | byte_eager |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| New 32 | cl100k | 1010.31 | 1071.97 | 1107.70 | 1037.25 | 1089.83 | 1439.34 | 1802.37 |
| New 32 | o200k | 1192.37 | 1257.28 | 1280.29 | 1233.03 | 1292.34 | 1642.10 | 1995.65 |
| Prior 68 | cl100k | 8257.57 | 8304.01 | 8758.15 | 8549.09 | 8768.19 | 13418.79 | 18784.52 |
| Prior 68 | o200k | 8399.05 | 8441.39 | 8912.40 | 8743.60 | 8922.95 | 13883.50 | 19318.26 |

New 32, runner 401 / 973 respectively in µs. cl100k density 1048.80 / 971.82 vs scalar 1092.52 / 1051.41. o200k density 1231.50 / 1153.25 vs scalar 1273.55 / 1241.01.

### Paired speedups by group

Baseline divided by density_a1, median over matched rounds, then runners, then documents. Parentheses count wins. Last column uses the fastest of six previous candidates per round with hindsight.

|Vocab|Group|N|Adaptive routes|A1 scalar|A1 adaptive|Previous dispatch|Moore|Adaptive|Q123|Best six controls|Hindsight|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|cl100k_base|disjoint_arb_Arab|8|0|0.990 (3/8)|1.260 (8/8)|1.029 (6/8)|1.012 (5/8)|1.180 (8/8)|1.115 (8/8)|1.380 (8/8)|0.958 (1/8)|
|cl100k_base|disjoint_eng_Latn|8|0|1.014 (5/8)|1.165 (8/8)|1.065 (8/8)|1.039 (7/8)|1.111 (8/8)|1.548 (8/8)|2.413 (8/8)|0.971 (2/8)|
|cl100k_base|disjoint_jpn_Jpan|8|8|1.136 (8/8)|1.001 (6/8)|1.011 (7/8)|1.147 (8/8)|1.008 (7/8)|1.211 (8/8)|1.295 (8/8)|0.988 (0/8)|
|cl100k_base|disjoint_zho_Hans|8|8|1.083 (8/8)|0.999 (3/8)|1.048 (8/8)|1.128 (8/8)|1.046 (8/8)|1.151 (8/8)|1.274 (8/8)|0.998 (1/8)|
|o200k_base|disjoint_arb_Arab|8|0|1.006 (5/8)|1.202 (8/8)|1.018 (7/8)|0.994 (2/8)|1.158 (8/8)|1.120 (8/8)|1.384 (8/8)|0.965 (1/8)|
|o200k_base|disjoint_eng_Latn|8|0|1.009 (5/8)|1.100 (8/8)|1.012 (6/8)|1.026 (5/8)|1.055 (7/8)|1.517 (8/8)|2.386 (8/8)|0.957 (2/8)|
|o200k_base|disjoint_jpn_Jpan|8|8|1.113 (8/8)|1.003 (5/8)|1.034 (8/8)|1.144 (8/8)|1.037 (8/8)|1.182 (8/8)|1.242 (8/8)|0.990 (1/8)|
|o200k_base|disjoint_zho_Hans|8|8|1.062 (8/8)|0.995 (3/8)|1.061 (8/8)|1.115 (8/8)|1.055 (8/8)|1.128 (8/8)|1.206 (8/8)|0.993 (0/8)|

The same-source effect comes from retaining the faster fixed path per group. On this panel the decision perfectly separates language groups, so its ability to predict within-language or mixed-document behavior remains open. The larger gaps to byte_eager include other implementation differences. No streaming claim. Both runners measure the same texts.

### Recompute totals

Extract both per-runner artifacts of one trial under LOGS/401 and LOGS/973. Run the following with python3 and LOGS as the first argument.

```python
from collections import defaultdict
from pathlib import Path
from statistics import median
import csv
import sys

times = defaultdict(list)
for log in Path(sys.argv[1]).glob('*/*.log'):
    for row in csv.reader(log.open()):
        if row and row[0] == 'Q_TIME' and row[1] != 'calibration':
            _, suite, vocab, doc, rnd, arm, ns = row
            times[suite, vocab, doc, log.parent.name, arm].append(int(ns))
for new in (True, False):
    for v in ('cl100k_base','o200k_base'):
        by_arm = defaultdict(dict)
        for (suite, vocab, doc, runner, arm), samples in times.items():
            if (suite == 'disjoint') == new and v == vocab:
                assert len(samples) == 9
                by_arm[arm][suite, doc, runner] = median(samples)
        totals = {arm:sum(values.values())/2000 for arm,values in by_arm.items()}
        assert all(len(values) == (64 if new else 136) for values in by_arm.values())
        a = 'density_a1' if 'density_a1' in totals else 'density_dispatch'
        print(new,v,[(k,round(t,2),round(t/totals[a],4)) for k,t in sorted(totals.items(),key=lambda it: it[1])])
        for runner in ('401','973'):
            print(runner, [round(sum(t for key,t in by_arm[arm].items() if key[2]==runner)/1000,2) for arm in (a,'a1_moore_only','a1_utf8_adapt')])
```
