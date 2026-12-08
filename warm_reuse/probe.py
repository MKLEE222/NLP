"""Paired ordinary BPE warm repair diagnostic, not a production tokenizer."""
import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
import gzip
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path
import random
from statistics import median
from time import perf_counter_ns

import regex
import tiktoken


@dataclass(frozen=True)
class Edit:
    key: int
    before: str
    after: str
    # (new byte start, new byte end, old byte start), from all sequential patches.
    spans: tuple
    patches: int
    islands: int


def edit(key, before, patches):
    # Newly inserted text stays marked new even if edited again in this txn.
    parts = [(before, 0)] if before else []
    for pos, count, ins in patches:
        left, right, at = [], [], 0
        for text, old in parts:
            k = min(len(text), max(0, pos - at))
            m = min(len(text), max(0, pos + count - at))
            if k:
                left.append((text[:k], old))
            if m < len(text):
                right.append((text[m:], None if old is None else old + m))
            at += len(text)
        assert 0 <= pos <= pos + count <= at
        parts = left + ([(ins, None)] if ins else []) + right

    spans, at = [], 0
    for text, old in parts:
        width = len(text.encode())
        if old is not None:
            src = len(before[:old].encode())
            if spans and spans[-1][1] == at and spans[-1][2] + at - spans[-1][0] == src:
                spans[-1] = (spans[-1][0], at + width, spans[-1][2])
            else:
                spans.append((at, at + width, src))
        at += width
    n, o, islands = 0, 0, 0
    for u, v, a in spans:
        islands += n != u or o != a
        n, o = v, a + v - u
    islands += n != at or o != len(before.encode())
    return Edit(key, before, ''.join(t for t, _ in parts), tuple(spans), len(patches), islands)


def pieces(pat, text):
    out, end = [], 0
    for match in pat.finditer(text):
        assert match.start() == end
        end = match.end()
        out.append(match.group().encode())
    assert end == len(text)
    return out


@dataclass
class Index:
    ids: list
    offsets: list
    piece_token: list
    piece_byte: list


class Probe:
    def __init__(self, vocab):
        self.enc = tiktoken.get_encoding(vocab)
        self.pat = regex.compile(self.enc._pat_str)
        self.raw = self.enc._core_bpe.encode_single_piece
        self.width = {t: len(bs) for bs, t in self.enc._mergeable_ranks.items()}

    def index(self, groups, lengths):
        ids = [t for g in groups for t in g]
        return Index(ids, list(accumulate((self.width[t] for t in ids), initial=0)),
                     list(accumulate(map(len, groups), initial=0)),
                     list(accumulate(lengths, initial=0)))

    def reference(self, text):
        chunks = pieces(self.pat, text)
        out = self.index([self.raw(x) for x in chunks], list(map(len, chunks)))
        assert out.ids == self.enc.encode_ordinary(text), "regex differs from ordinary encoder"
        return out

    def reuse_piece(self, a, b, old, spans, starts):
        q = bisect_right(starts, a) - 1
        if q >= 0:
            l, r, s = spans[q]
            if b <= r:
                low = s + a - l
                j = bisect_left(old.piece_byte, low)
                if j+1 < len(old.piece_byte) and old.piece_byte[j] == low and old.piece_byte[j+1] == low+b-a:
                    return old.ids[old.piece_token[j]:old.piece_token[j+1]]
        return None

    def candidates(self, a, b, old, spans, starts):
        # Unchanged canonical subsequences, within both an old and a new piece.
        q = max(0, bisect_right(starts, a) - 1)
        while q < len(spans) and spans[q][0] < b:
            l, r, s = spans[q]
            u, v = max(a, l), min(b, r)
            if u < v:
                d = s - l
                i = bisect_left(old.offsets, u + d)
                j = bisect_right(old.offsets, v + d) - 1
                if i < j:
                    owner = bisect_right(old.piece_token, i)
                    while i < j:
                        k = min(j, old.piece_token[owner])
                        yield old.offsets[i] - d, old.offsets[k] - d, old.ids[i:k]
                        i, owner = k, owner + 1
            q += 1

    def oracle(self, previous, target, spans):
        starts = [a for a, _, _ in spans]
        answer = {}
        for j, (a,b) in enumerate(zip(target.piece_byte, target.piece_byte[1:])):
            if self.reuse_piece(a, b, previous, spans, starts) is not None:
                continue
            good = []
            for u, _, ids in self.candidates(a, b, previous, spans, starts):
                for tok in ids:
                    v = u + self.width[tok]
                    i = bisect_left(target.offsets, u)
                    if (i < len(target.ids) and target.offsets[i] == u
                            and target.ids[i] == tok and target.offsets[i+1] == v):
                        if good and good[-1][1] == u:
                            good[-1][1] = v
                            good[-1][2].append(tok)
                        else:
                            good.append([u, v, [tok]])
                    u = v
            answer[j] = good
        return answer

    def request(self, doc, old, oracle=None, reads=None):
        start = perf_counter_ns()
        chunks = pieces(self.pat, doc.after)
        split_done = perf_counter_ns()
        starts = [a for a, _, _ in doc.spans]
        groups, lengths, a = [], [], 0
        for j, chunk in enumerate(chunks):
            b = a + len(chunk)
            out = self.reuse_piece(a, b, old, doc.spans, starts)
            if out is None:
                known = oracle[j] if oracle is not None else self.candidates(a, b, old, doc.spans, starts)
                out = self.dirty(chunk, a, known, oracle is not None, reads)
            groups.append(out)
            lengths.append(b-a)
            a = b
        repair_done = perf_counter_ns()
        out = self.index(groups, lengths)
        index_done = perf_counter_ns()
        returned = out.ids.copy()
        end = perf_counter_ns()
        return out, returned, (end-start, split_done-start, repair_done-split_done,
                                 index_done-repair_done, end-index_done)

    def dirty(self, data, a, known, certified, reads):
        b = a + len(data)
        chain, pos = [], a

        def encode(u, v):
            if reads is not None:
                reads.append((u, v))
            return self.raw(data[u-a:v-a])

        def join(left, right, left_end):
            # Published two-sided expansion, matching the same fixed byte edges.
            i, j = len(left)-1, 0
            u, v = left_end-self.width[left[i]], left_end+self.width[right[j]]
            while True:
                result = encode(u, v)
                grow_l = i > 0 and result[0] != left[i]
                grow_r = j+1 < len(right) and result[-1] != right[j]
                if not (grow_l or grow_r):
                    left[i:] = result
                    left.extend(right[j+1:])
                    return
                if grow_l:
                    i -= 1
                    u -= self.width[left[i]]
                if grow_r:
                    j += 1
                    v += self.width[right[j]]

        def append(ids, at):
            if certified or not chain:
                chain.extend(ids)
            else:
                join(chain, ids, at)

        for u, v, ids in known:
            if u > pos:
                append(encode(pos, u), pos)
            append(ids, u)
            pos = v
        if pos < b:
            append(encode(pos, b), pos)
        return chain


def merged(intervals):
    result = []
    for a,b in sorted(intervals):
        if result and a <= result[-1][1]:
            result[-1] = (result[-1][0], max(b, result[-1][1]))
        else:
            result.append((a,b))
    return result


def reuse_overlap(reads, known):
    a = merged(reads)
    b = merged((u,v) for groups in known.values() for u,v,_ in groups)
    i = j = total = 0
    while i < len(a) and j < len(b):
        u,v = a[i]
        s,t = b[j]
        total += max(0, min(v,t)-max(u,s))
        i += v <= t
        j += t <= v
    return total


def sessions(path, window, multi):
    trace = json.loads(gzip.decompress(path.read_bytes()))
    txns = [txn["patches"] for txn in trace["txns"]]
    starts = [len(txns)*p//4 for p in (1,2,3)]
    windows = [[] for _ in starts]
    focus = {i:k for k,w in enumerate(starts) for i in range(w,w+window)}
    selected = [i for i,e in enumerate(txns) if len(e)>1 and i not in focus]
    extra = set(random.Random(1208).sample(selected, min(len(selected), max(32,multi*8)))) if multi else set()
    extras = []
    old = trace['startContent']
    for i,patches in enumerate(txns):
        case = edit(i, old, patches) if i in focus or i in extra else None
        new = old
        for p,n,x in patches:
            new = new[:p]+x+new[p+n:]
        if case is not None:
            assert case.after == new
            if i in focus:
                windows[focus[i]].append(case)
            elif case.islands > 1:
                extras.append(case)
        old = new
    assert old == trace['endContent']
    return [('natural',w) for w in windows if w]+[('multi-enriched',[x]) for x in extras[:multi]]


def checked(probe, case, old, reference, known, collect):
    result, ids, ts = probe.request(case, old, known, collect)
    assert result == reference and ids == reference.ids and ids is not result.ids, case.key
    return result, ts


def regressions(p):
    rng = random.Random(853)
    cases = [("a猫x", [(2,0,"亚洲AV")]), ("a猫亚洲AVx", [(2,5,"")]),
             ("", [(0,0,"🦀")]), ("é🦀 A", [(0,4,"")]),
             ("a dog and a cat", [(2,3,"fox"), (12,3,"tiger")]),
             ("abcdef", [(2,0,"ABC"), (3,1,"é")])]
    letters = "abc A09😀猫é_\n "
    for _ in range(160):
        original = ''.join(rng.choices(letters, k=rng.randrange(1,75)))
        text, ops = original, []
        for _ in range(rng.randrange(1,5)):
            i = rng.randrange(len(text)+1)
            n = rng.randrange(min(len(text)-i,10)+1)
            s = ''.join(rng.choices(letters,k=rng.randrange(10)))
            ops.append((i,n,s))
            text = text[:i]+s+text[i+n:]
        cases.append((original,ops))
    if p.enc.name == "o200k_base":
        s = "a猫亚洲AVx"
        assert p.enc.encode_ordinary(s) != p.enc.encode_ordinary(s[:2])+p.enc.encode_ordinary(s[2:])
        assert edit(0,*cases[0]).after == s
    for text,ops in cases:
        d = edit(0,text,ops)
        old,new = p.reference(text),p.reference(d.after)
        for h in (None,p.oracle(old,new,d.spans)):
            checked(p,d,old,new,h,None)
    return len(cases)


def bench(p, ss, rounds):
    rows = []
    for cohort,cases in ss:
        init = p.reference(cases[0].before)
        items,old = [],init
        for case in cases:
            ref = p.reference(case.after)
            known = p.oracle(old,ref,case.spans)
            baser,orar = [],[]
            checked(p,case,old,ref,None,baser)
            checked(p,case,old,ref,known,orar)
            assert reuse_overlap(orar,known) == 0
            rows.append(dict(cohort=cohort,key=case.key,patches=case.patches,islands=case.islands,
                             new_bytes=ref.offsets[-1],full_ids=len(ref.ids),
                             baseline_raw_bytes=sum(b-a for a,b in baser),oracle_raw_bytes=sum(b-a for a,b in orar),
                             baseline_raw_calls=len(baser),oracle_raw_calls=len(orar),
                             certified_unique_bytes_touched=reuse_overlap(baser,known),
                             baseline_ns=[],oracle_ns=[]))
            items.append((case,ref,known,rows[-1]))
            old = ref
        for iteration in range(rounds):
            old_states = [init,init]
            for case,ref,known,row in items:
                for arm in ([0,1] if iteration%2==0 else [1,0]):
                    old_states[arm],ts = checked(p,case,old_states[arm],ref,
                                                None if arm==0 else known,None)
                    row[('oracle_ns' if arm else 'baseline_ns')].append(ts)
    return rows


def summarize(rows):
    fields = ('baseline_raw_bytes','oracle_raw_bytes','baseline_raw_calls','oracle_raw_calls',
              'certified_unique_bytes_touched')
    result = {k:sum(x[k] for x in rows) for k in fields}
    result.update(n=len(rows),any_unique_saved=sum(x[fields[-1]]>0 for x in rows),
                  ids_checked=sum(x['full_ids'] for x in rows))
    for arm in ('baseline','oracle'):
        t = sorted(median(v[0] for v in r[arm+'_ns']) for r in rows)
        result[arm+'_p50_us'] = median(t)/1000
        result[arm+'_p95_us'] = t[(95*len(t)-1)//100]/1000
        result[arm+'_stage_p50_us'] = [median(median(v[i] for v in r[arm+'_ns']) for r in rows)/1000
                                      for i in range(1,5)]
    result['paired_delta_p50_us'] = median(median((a[0]-b[0]) for a,b in zip(r['baseline_ns'],r['oracle_ns']))
                                           for r in rows)/1000
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('traces',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--window',type=int,default=12)
    ap.add_argument('--multi',type=int,default=8)
    ap.add_argument('--rounds',type=int,default=4)
    ap.add_argument('--only')
    args = ap.parse_args()
    assert args.window > 0 and args.multi >= 0 and args.rounds >= 2
    all_rows,hashes,tests = [],{},{}
    probes = [Probe(name) for name in ('cl100k_base','o200k_base')]
    for p in probes:
        tests[p.enc.name] = regressions(p)
    for path in sorted(args.traces.glob('*.json.gz')):
        if args.only and args.only not in path.name:
            continue
        hashes[path.name] = sha256(path.read_bytes()).hexdigest()
        ss = sessions(path,args.window,args.multi)
        for p in probes:
            rows = bench(p,ss,args.rounds)
            for row in rows:
                row.update(trace=path.name,vocab=p.enc.name)
            all_rows.extend(rows)
            print(path.name,p.enc.name,json.dumps(summarize(rows)),flush=True)
    assert all_rows
    cells = defaultdict(list)
    for row in all_rows:
        cells[row['cohort'],row['vocab']].append(row)
    packet = dict(versions=dict(tiktoken=tiktoken.__version__,regex=regex.__version__),
                  config=dict(window=args.window,multi=args.multi,rounds=args.rounds),
                  input_sha256=hashes,regressions=tests,
                  summary={'+'.join(k):summarize(v) for k,v in cells.items()},rows=all_rows)
    args.out.write_text(json.dumps(packet)+'\n')


if __name__ == '__main__':
    main()
