"""Sparse certified block prototype for cl100k_base/o200k_base ordinary text.
Run: python exact_edit_tokenizer.py [--native cl100k_base|o200k_base]
Requires regex; native mode also requires tiktoken and its vocabulary.
Python toy mode validates the mechanism, not production throughput.
Offsets are Unicode code points; valid Unicode scalar strings only.
"""
import argparse
import bisect
import itertools
import random
from dataclasses import dataclass
from functools import lru_cache
from time import perf_counter
import regex

PATTERNS = {
    'cl100k_base': r"'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}++|\p{N}{1,3}+| ?[^\s\p{L}\p{N}]++[\r\n]*+|\s++$|\s*[\r\n]|\s+(?!\S)|\s",
    'o200k_base': '|'.join([
        r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?",
        r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?",
        r"\p{N}{1,3}", r" ?[^\s\p{L}\p{N}]+[\r\n/]*", r"\s*[\r\n]+", r"\s+(?!\S)", r"\s+"]),
}
NARROW_ANCHOR = regex.compile(r'(?<=[A-Za-z]) (?=[A-Za-z])')
WIDE_ANCHOR = regex.compile(r'(?<=\p{L})[ 。！？；，、：](?=\p{L})')


def cuts(text, target, anchor):
    # No artificial cut when no certified anchor exists.
    pos = 0
    while pos + target < len(text):
        match = anchor.search(text, pos + target)
        if match is None:
            break
        pos = match.start()
        yield pos
    yield len(text)


@dataclass
class Block:
    n: int
    ids: list[int]


class SparseBlocks:
    def __init__(self, text, encode, target=512, anchor=WIDE_ANCHOR):
        self.text, self.encode, self.target = text, encode, target
        self.anchor = anchor
        self.blocks = self.build(text)

    def build(self, text):
        result, start = [], 0
        for end in cuts(text, self.target, self.anchor):
            if end > start:
                result.append(Block(end-start, self.encode(text[start:end])))
            start = end
        return result

    def ids(self):
        return list(itertools.chain.from_iterable(b.ids for b in self.blocks))

    def edit(self, a, b, replacement):
        assert 0 <= a <= b <= len(self.text)
        offsets = [0, *itertools.accumulate(x.n for x in self.blocks)]
        # Interior retained boundaries have their entire 3-char witness
        # outside the edit: p+1 < a on left; p-1 >= b on right.
        i = max(0, bisect.bisect_left(offsets, a-1)-1)
        j = min(len(self.blocks), bisect.bisect_left(offsets, b+1))
        l, r = offsets[i], offsets[j]
        changed = self.text[l:a] + replacement + self.text[b:r]
        self.blocks[i:j] = self.build(changed)
        self.text = self.text[:a] + replacement + self.text[b:]
        assert sum(x.n for x in self.blocks) == len(self.text)
        return self.ids()


def toy_encoder(pattern):
    # Fixed, deterministic, valid byte BPE merge rules, deliberately tiny.
    merges = [b'ab', b'bc', b' a', b' b', b' t', b'th', b'he', b'in', b'er',
              b'ing', b'the', b' th', b' the', b'abc', b'12', b'123', b'\r\n',
              b'\xe4\xb8', b'\xe4\xb8\xad']
    ranks = {bytes([i]):i for i in range(256)}
    for token in merges:
        ranks[token] = len(ranks)
    @lru_cache(maxsize=16384)
    def piece(s):
        seq = [bytes([b]) for b in s.encode('utf-8')]
        while len(seq)>1:
            rank, i = min((ranks.get(x+y, 10**9), i)
                          for i,(x,y) in enumerate(zip(seq,seq[1:])))
            if rank == 10**9:
                break
            seq[i:i+2] = [seq[i]+seq[i+1]]
        return tuple(ranks[x] for x in seq)
    def encode(s):
        return list(itertools.chain.from_iterable(piece(m.group()) for m in pattern.finditer(s)))
    return encode


def test_pattern(name, native=False):
    pattern = regex.compile(PATTERNS[name])
    if native:
        import tiktoken
        enc = tiktoken.get_encoding(name)
        assert enc._pat_str == PATTERNS[name], 'Pattern changed: re-audit certificates.'
        encode = enc.encode_ordinary
    else:
        encode = toy_encoder(pattern)
    rng = random.Random(73019)
    alphabet = ['a','b','A','z',' ',' ', '\t','\n','\r','1','2','!',"'",'s','中','あ','é','\u0301','🙂','\u00a0','/', '。','，','！','？','；','、','：','ß','한','字','K']
    # Force a certified cut into random contexts and compare the actual
    # pre-token sequence, stronger than checking concatenated bytes.
    checks = 0
    for _ in range(20000):
        a = ''.join(rng.choices(alphabet,k=rng.randrange(32)))+rng.choice('aA中éß한K')
        b = rng.choice(' 。！？；，、：')+rng.choice('bB文éß한K')+''.join(rng.choices(alphabet,k=rng.randrange(32)))
        assert pattern.findall(a+b)==pattern.findall(a)+pattern.findall(b), (a,b)
        checks+=1
    n_edits=0
    for run in range(20):
        text = ('The abc thing is here. We are editing words 123.\r\n' * 16) if run%2 else ''.join(rng.choices(alphabet,k=800))
        state = SparseBlocks(text, encode, target=64)
        assert state.ids()==encode(text)
        for k in range(150):
            a = rng.randrange(len(text)+1)
            if k%11==0:
                b = min(len(text),a+rng.randrange(0,400))
                repl = ''.join(rng.choices(alphabet,k=rng.randrange(0,400)))
            elif k%3==0:
                b=min(len(text),a+rng.randrange(0,6)); repl=''
            else:
                b=min(len(text),a+rng.randrange(0,3)); repl=''.join(rng.choices(alphabet,k=rng.randrange(0,7)))
            text=text[:a]+repl+text[b:]
            got=state.edit(a,b,repl)
            assert state.text==text
            assert got==encode(text), (name,run,k,a,b,repl)
            n_edits+=1
    # Unbroken letters, punctuation and numbers; no safe anchors: full block.
    for text in ['a'*512,' '*512,'1'*512,'中'*512, 'a b'*512, '\n'*512, '']:
        state=SparseBlocks(text,encode,64)
        assert state.ids()==encode(text)
        a=len(text)//2
        assert state.edit(a,a,' a b ')==encode(text[:a]+' a b '+text[a:])
        n_edits+=1
    print(f'{name}: {checks} certificate checks; {n_edits} edit ID checks; zero mismatches ({"native" if native else "toy BPE"})')

def work_experiment():
    from collections import Counter
    from statistics import mean
    for label, unit in [('English','The algorithm processes the edited text. '),
                        ('Chinese','增量分词算法处理编辑后的文本。'),
                        ('Mixed','The algorithm processes the edited text. 增量分词算法处理编辑后的文本。 ')]:
        initial = (unit*10000)[:100000]
        for name, anchor in [('narrow', NARROW_ANCHOR), ('wide', WIDE_ANCHOR)]:
            text, rng, work = initial, random.Random(71), Counter()
            def enc(s):
                work['chars'] += len(s)
                work['calls'] += 1
                return []  # deliberately no BPE or output materialization
            state = SparseBlocks(text, enc, 512, anchor)
            init = work.copy()
            full, sparse, rows = 0, 0, []
            for i in range(200):
                large = i%20==0
                a = rng.randrange(len(text)+1)
                b = min(len(text), a+(20000 if large else i%3))
                repl = unit*max(1,15000//len(unit)) if large else 'x'
                work.clear()
                state.edit(a,b,repl)
                text = text[:a]+repl+text[b:]
                assert text==state.text
                full += len(text)
                sparse += work['chars']
                rows.append(work['chars'])
            print(label, name, 'initial_chars', len(initial), 'initial_calls', init['calls'],
                  'full_chars',full,'block_chars',sparse,
                  'large_mean',round(mean(rows[::20])), 'next_mean',round(mean(rows[1::20])))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--native',choices=PATTERNS)
    parser.add_argument('--work',action='store_true')
    args=parser.parse_args()
    if args.work:
        work_experiment()
    elif args.native:
        test_pattern(args.native,True)
    else:
        for name in PATTERNS:
            test_pattern(name)
