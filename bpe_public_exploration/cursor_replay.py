"""Replay consecutive edits recorded in VS Code / a text editor, query all IDs per patch."""
from array import array
from collections import defaultdict
import gzip
import json
from pathlib import Path
import random
import statistics
import time

import tiktoken
from tiktoken import _tiktoken
from v7_confirm import CheckpointDocument


def windows(path, length=320):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        trace=json.load(f)
    text=trace['startContent']
    edits=[(p,p+d,x) for txn in trace['txns'] for p,d,x in txn['patches']]
    starts={len(edits)*i//4 for i in (1,2,3)}
    result=[]
    for j,(p,q,x) in enumerate(edits):
        if j in starts:
            es=edits[j:j+length]
            assert len(es)==length
            result.append((text,es))
        assert 0<=p<=q<=len(text)
        text=text[:p]+x+text[q:]
    assert text==trace['endContent']
    return result


class Replay(CheckpointDocument):
    def __init__(self, enc, text, mode):
        self.kernel=enc._core_bpe
        if mode in ("cursor64","cursor_local"):
            self.index=_tiktoken.CursorIndex(mode=="cursor_local")
        else:
            self.index=_tiktoken.EditIndex(mode=="split64",1 if mode=="scan1" else 64)
        self.text=text
        self.ids=self.index.initialize(self.kernel,text)


def measure(enc, panel, name):
    modes=["scan64","split64","scan1","cursor64","cursor_local"]
    work=[]
    for initial,events in panel:
        text=initial
        gold=[array('I',enc.encode_ordinary(text))]
        for p,q,x in events:
            text=text[:p]+x+text[q:]
            gold.append(array('I',enc.encode_ordinary(text)))
        work.append((initial,events,gold))
    med=statistics.median
    times=defaultdict(list)
    # One untimed check of every output; keep verification outside the timed runs.
    for m in modes:
        for text,events,gold in work:
            doc=Replay(enc,text,m)
            assert array('I',doc.output())==gold[0]
            for event,ref in zip(events,gold[1:],strict=True):
                assert array('I',doc.edit(event))==ref,(name,m,event)
    order=random.Random(62713)
    for _ in range(5):
        order.shuffle(modes)
        for m in modes:
            elapsed=0
            for text,events,gold in work:
                start=time.perf_counter_ns()
                doc=Replay(enc,text,m)
                ids=doc.output()
                for event in events:
                    ids=doc.edit(event)
                elapsed+=time.perf_counter_ns()-start
                assert array('I',ids)==gold[-1]
                del ids,doc
            times[m].append(elapsed)
    ms={m:med(ts)/1e6 for m,ts in times.items()}
    return dict(trace=name,vocab=enc.name,edits=sum(len(v) for _,v in panel),
                initial_chars=[len(t) for t,_ in panel],ms=ms,round_ns=times)


def main():
    results=[]
    out=Path('bpe-output')
    out.mkdir(exist_ok=True)
    for name in ('rustcode','sveltecomponent','seph-blog1'):
        panel=windows(Path('editing-traces/sequential_traces')/(name+'.json.gz'))
        for vocab in ('cl100k_base','o200k_base'):
            row=measure(tiktoken.get_encoding(vocab),panel,name)
            print("CURSOR_RESULT",json.dumps(row),flush=True)
            results.append(row)
            (out/'results.json').write_text(json.dumps(results,indent=2))


if __name__=='__main__':
    main()
