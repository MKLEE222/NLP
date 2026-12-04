"""Measure Algorithm 1 (Berglund & van der Merwe, 2023) on changed regex pieces.

Work counts, not latency. Both old and new partitions are materialized. Their
matching flanks are removed before raw BPE, so regex discovery is out of scope.
"""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

import regex
import tiktoken


def join(enc, left, right, counts):
    if not left or not right:
        return left + right
    i, j = len(left) - 1, 0
    expansions = 0
    while True:
        middle = enc.decode_bytes(left[i:] + right[:j + 1])
        out = enc._core_bpe.encode_single_piece(middle)
        grow_left = i > 0 and out[0] != left[i]
        grow_right = j + 1 < len(right) and out[-1] != right[j]
        if not (grow_left or grow_right):
            counts[expansions] += 1
            return left[:i] + out + right[j + 1:]
        i -= int(grow_left)
        j += int(grow_right)
        expansions += 1


def pieces(pat, text):
    return [(m.start(), m.end(), m.group()) for m in pat.finditer(text)]


def repair(enc, pat, before, p, n, insert, counts):
    after = before[:p] + insert + before[p+n:]
    old, new = pieces(pat, before), pieces(pat, after)
    fr = 0
    while fr < min(len(old), len(new)) and old[fr][1] <= p and old[fr] == new[fr]:
        fr += 1
    a, b = len(old), len(new)
    while a > fr and b > fr and old[a-1][0] >= p+n and new[b-1][0] >= p+len(insert) and old[a-1][2] == new[b-1][2]:
        a -= 1
        b -= 1
    old_area = ''.join(x for _, _, x in old[fr:a])
    new_area = ''.join(x for _, _, x in new[fr:b])
    left_chars = p - (old[fr][0] if fr < len(old) else len(before))
    left = len(old_area[:left_chars].encode())
    old_end = left + len(before[p:p+n].encode())
    shift = len(new_area.encode()) - len(old_area.encode())
    stable = []
    off = 0
    for idx, (_, _, text) in enumerate(old[fr:a]):
        for tok in enc._core_bpe.encode_single_piece(text.encode()):
            end = off + len(enc.decode_single_token_bytes(tok))
            if end <= left:
                stable.append((off, end, (idx, 0), tok))
            elif off >= old_end:
                stable.append((off+shift, end+shift, (idx, 1), tok))
            off = end
    off = 0
    h = 0
    for _, _, text in new[fr:b]:
        data = text.encode()
        end = off + len(data)
        groups = []
        previous = None
        pos = off
        while h < len(stable) and stable[h][0] < end:
            start, stop, label, tok = stable[h]
            h += 1
            if start < pos or stop > end:
                continue
            if pos < start:
                groups.append(enc._core_bpe.encode_single_piece(data[pos-off:start-off]))
                previous = None
            if label != previous:
                groups.append([])
            groups[-1].append(tok)
            previous = label
            pos = stop
        if pos < end:
            groups.append(enc._core_bpe.encode_single_piece(data[pos-off:]))
        result = []
        for group in groups:
            result = join(enc, result, group, counts)
        assert result == enc._core_bpe.encode_single_piece(data), (p, text)
        off = end
    return after


def run(name, vocab):
    enc = tiktoken.get_encoding(vocab)
    pat = regex.compile(enc._pat_str)
    with gzip.open(Path(sys.argv[1]) / (name+'.json.gz'), 'rt') as file:
        trace = json.load(file)
    edits = [patch for txn in trace["txns"] for patch in txn["patches"]]
    starts = [len(edits)*i//4 for i in (1,2,3)]
    text = trace["startContent"]
    counts = Counter()
    edits_with_joins = 0
    seen = 0
    for t,(p,n,insert) in enumerate(edits):
        if any(s <= t < s+64 for s in starts):
            prev = sum(counts.values())
            text = repair(enc, pat, text, p, n, insert, counts)
            edits_with_joins += sum(counts.values()) > prev
            seen += 1
        else:
            text = text[:p] + insert + text[p+n:]
    assert text == trace["endContent"] and seen == 192
    return dict(trace=name, vocab=vocab, edits=seen, edits_with_joins=edits_with_joins,
                expansions_per_join=dict(sorted(counts.items())))


if __name__ == "__main__":
    rows = []
    for name in ("automerge-paper", "clownschool_flat"):
        for vocab in ("cl100k_base", "o200k_base"):
            item = run(name, vocab)
            rows.append(item)
            print("SPLICE_RESULT", json.dumps(item), flush=True)
    Path("splice_results.json").write_text(json.dumps(rows, indent=2))
