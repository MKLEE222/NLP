
"""Report real miss work and same-checkpoint streaming comparisons."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import csv
import sys


def rows(path):
    by_doc=defaultdict(list)
    with path.open() as stream:
        for r in csv.reader(stream):
            if r and r[0]=='BLOCK' and r[3:4]==['1'] and r[6:7]==['8']:
                by_doc[r[2]].append(r)
    return by_doc


def analyze(label, vocab, train, test):
    counts=Counter(r[16] for r in train)
    top={k for k,n in counts.most_common(1024)}
    old_bytes=defaultdict(set)
    for r in train:
        if r[16] in top:
            old_bytes[r[16]].add(r[8])
    n=len(test)
    live=sum(int(r[13]) for r in test)
    output=sum(int(r[14]) for r in test)
    union=sum(int(r[15]) for r in test)
    cross=sum(r[16] in top and r[8] not in old_bytes[r[16]] for r in test)
    bytes_top={k for k,n in Counter(r[8] for r in train).most_common(1024)}
    lexical=sum(r[8] in bytes_top for r in test)
    print('SHAPE',label,vocab,n,
          'history/output/union',live,output,union,
          'cross/lexical',cross,lexical)


def streaming(path):
    counts=defaultdict(list)
    invalid=Counter()
    with path.open() as stream:
        for r in csv.reader(stream):
            if r and r[0]=='STREAM':
                _,_,name,chunk,_,arm,ns=r
                counts[int(chunk),name,int(arm)].append(int(ns))
            elif r and r[0]=='STREAM_INVALID':
                invalid[int(r[3])]+=1
    for chunk in (1,8,32):
        names={n for k,n,_ in counts if k==chunk}
        ratios=[median(counts[chunk,n,0])/median(counts[chunk,n,1]) for n in sorted(names)]
        print('STREAM_RESULT',path.name,chunk,len(names),invalid[chunk],
              round(median(ratios),4) if ratios else 'NA')


root=Path(sys.argv[1])
for vocab in ('cl100k_base','o200k_base'):
    docs=rows(root/f'docs.{vocab}.csv')
    fresh=rows(root/f'fresh.{vocab}.csv')
    tables=rows(root/f'tables.{vocab}.csv')
    flat=lambda data:[r for group in data for r in group]
    for name,data in [('fresh',fresh),('tables',tables)]:
        analyze(name,vocab,flat(docs.values()),flat(data.values()))
        streaming(root/f'stream.{name}.{vocab}.csv')
    keys=sorted(tables)
    analyze('table-heldout',vocab,flat(tables[k] for k in keys[::2]),
            flat(tables[k] for k in keys[1::2]))
