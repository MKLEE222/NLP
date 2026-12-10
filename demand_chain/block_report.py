"""Measure held-out coverage of exact recorded interfaces, without timing claims."""
import csv
import sys
from collections import Counter
from pathlib import Path


def blocks(path):
    with path.open() as f:
        for row in csv.reader(f):
            if row and row[0] == 'BLOCK':
                _, _, _, cache, _, _, width, _, raw, ac, bos, outside, payload = row
                yield int(cache), int(width), raw, (raw, ac, bos, outside), payload


root = Path(sys.argv[1])
for vocab in ('cl100k_base','o200k_base'):
    train = {(c,w): Counter() for c in (0,1) for w in (4,8,16)}
    payloads = {}
    for c,w,raw,key,body in blocks(root/f'docs.{vocab}.csv'):
        train[c,w][key] += 1
        assert payloads.setdefault((c,w,key),body) == body
    for pane in ('fresh','tables'):
        counts = {(c,w):Counter() for c,w in train}
        top = {cw: set(k for k,n in freq.most_common(1024)) for cw,freq in train.items()}
        raw_keys = {cw:{k[0] for k in freq} for cw,freq in train.items()}
        for c,w,raw,key,body in blocks(root/f'{pane}.{vocab}.csv'):
            row = counts[c,w]
            row['blocks'] += 1
            row['no_external_reads'] += not key[3]
            row['text_match'] += raw in raw_keys[c,w]
            if (c,w,key) in payloads:
                assert body == payloads[c,w,key]
                row['interface_match'] += 1
                row['top1024'] += key in top[c,w]
        for (c,w),result in counts.items():
            print(vocab,pane,c,w,dict(result))
