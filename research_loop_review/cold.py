"""Known ordinary pretokens, then exact internal BPE cuts; no regex resets."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import heapq
from itertools import accumulate
import json
from pathlib import Path

import regex
import tiktoken


class InternalCuts:
    def __init__(self, name):
        self.enc = tiktoken.get_encoding(name)
        self.words = self.enc._mergeable_ranks
        self.raw = self.enc._core_bpe.encode_single_piece
        self.pat = regex.compile(self.enc._pat_str)
        self.prefix = {w[:i] for w in self.words for i in range(1, len(w))}
        self.width = {t: len(w) for w, t in self.words.items()}
        self.maximum = max(self.width.values())

    def certify(self, data):
        # Mark the interior of every spelling of a non-singleton vocab token
        # in this fixed raw pretoken. Actual merges are a subset of these.
        delta = [0] * (len(data) + 1)
        for a in range(len(data)-1):
            for b in range(a+2, min(a+self.maximum, len(data))+1):
                w = data[a:b]
                if w in self.words:
                    delta[a+1] += 1
                    delta[b] -= 1
                if w not in self.prefix:
                    break
        return [j for j, n in enumerate(accumulate(delta)) if n == 0]

    def check(self, text, threshold=256, target=128):
        ordinary = self.enc.encode_ordinary(text)
        original, strict, hindsight = [], [], []
        split_ids, hindsight_ids = [], []
        certified_internal = oracle_internal = split_pieces = bytes_in_long = 0
        lengths = Counter()
        for m in self.pat.finditer(text):
            s = m[0].encode()
            n = len(s)
            original.append(n)
            lengths[n] += 1
            raw = self.raw(s)
            if n < threshold:
                strict.append(n)
                hindsight.append(n)
                split_ids.extend(raw)
                hindsight_ids.extend(raw)
                continue
            split_pieces += 1
            bytes_in_long += n
            valid = self.certify(s)
            gold = list(accumulate((self.width[x] for x in raw), initial=0))
            assert not (set(valid) - set(gold))
            certified_internal += len(valid)-2
            oracle_internal += len(gold)-2
            for bounds, costs, ids in ((valid, strict, split_ids), (gold, hindsight, hindsight_ids)):
                edges = partition(bounds, target)
                for a,b in zip(edges, edges[1:]):
                    costs.append(b-a)
                    ids.extend(self.raw(s[a:b]))
        assert sum(original) == len(text.encode())  # no dropped characters
        assert strict and sum(strict) == sum(hindsight) == sum(original)
        assert split_ids == hindsight_ids == ordinary
        return dict(bytes=sum(original), ids=len(ordinary), pieces=len(original),
                    lengths=dict(lengths), long_pieces=split_pieces, long_bytes=bytes_in_long,
                    certified_internal=certified_internal, oracle_internal=oracle_internal,
                    maxima=list(map(max,(original,strict,hindsight))),
                    tasks=list(map(len,(original,strict,hindsight))),
                    lpt={str(m):[schedule(x,m) for x in (original,strict,hindsight)] for m in (4,8)},
                    floors={str(m):[max((sum(x)+m-1)//m,max(x)) for x in (original,strict,hindsight)]
                            for m in (4,8)})


def partition(bounds, target):
    """Take last safe cut before target, or first beyond if no such cut."""
    if len(bounds) < 3:
        return bounds
    start, i = 0, 1
    cuts = [bounds[0]]
    while i < len(bounds):
        limit = bounds[start]+target
        if bounds[-1] <= limit:
            break
        j = i
        while j+1 < len(bounds) and bounds[j+1] <= limit:
            j += 1
        cuts.append(bounds[j])
        start, i = j, j+1
    if cuts[-1] != bounds[-1]:
        cuts.append(bounds[-1])
    return cuts


def schedule(chunks, m):
    q = [0]*m
    for n in sorted(chunks, reverse=True):
        heapq.heapreplace(q,q[0]+n)
    return max(q)


def panels(flores, traces):
    docs, hashes = [], {}
    for path in sorted(flores.iterdir()):
        if not path.is_file():
            continue
        blob = path.read_bytes()
        hashes['flores/'+path.name] = sha256(blob).hexdigest()
        lines = blob.decode().splitlines(keepends=True)
        docs.extend(('natural',path.name+'_'+str(i//32),''.join(lines[i:i+32]))
                    for i in range(0,len(lines),32))
        if path.name in ('zho_Hans','jpn_Jpan'):
            # Intentional stress panel, mirroring the filtered CJK shape (not
            # a naturally unbroken passage). Bound the quadratic old raw path.
            run = ''.join(regex.findall(r'[\p{Han}\p{Hiragana}\p{Katakana}]',''.join(lines[:64])))[:1800]
            docs.append(('stress',path.name+'_filtered',run))
    for path in sorted(traces.glob('*.json.gz')):
        blob = path.read_bytes()
        hashes['editing-traces/'+path.name] = sha256(blob).hexdigest()
        end = json.loads(gzip.decompress(blob))['endContent']
        docs.append(('natural',path.name,end))
    docs += [('stress','spaces',' '*4096),('stress','repeat_cjk','校'*1365),
             ('regression','old_rule_b','a猫亚洲AVx')]
    return docs, hashes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('flores',type=Path)
    ap.add_argument('traces',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--threshold', type=int, default=256)
    ap.add_argument('--target', type=int, default=128)
    args = ap.parse_args()
    assert 0 < args.target < args.threshold
    docs, hashes = panels(args.flores,args.traces)
    rows = []
    for vocab in ('cl100k_base','o200k_base'):
        d = InternalCuts(vocab)
        witness = 'a猫亚洲AVx'
        same = d.enc.encode_ordinary(witness) == (
            d.enc.encode_ordinary(witness[:2])+d.enc.encode_ordinary(witness[2:]))
        assert vocab != 'o200k_base' or not same
        for cohort,name,text in docs:
            r = d.check(text, args.threshold, args.target)
            r.update(cohort=cohort,name=name,vocab=vocab)
            rows.append(r)
    args.out.write_text(json.dumps(dict(threshold_bytes=args.threshold,target_bytes=args.target,
                                         input_hashes=hashes,rows=rows))+'\n')


if __name__ == '__main__':
    main()
