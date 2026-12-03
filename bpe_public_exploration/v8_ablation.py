"""Paired, native same-kernel mechanism ablation on the two previously seen V7 panels."""
from array import array
from collections import Counter, defaultdict
import gc
import json
import os
from pathlib import Path
import random
import statistics
import time

import tiktoken
from tiktoken import _tiktoken
import experiment as v5
import v6_confirm as v6
from v7_confirm import CheckpointDocument

MODES = ("full", "split1024", "split64", "scan64", "scan1", "no_cache64", "cert64")
ROOT = Path(__file__).resolve().parent
tick = time.perf_counter_ns


class Document(CheckpointDocument):
    def __init__(self, enc, text, mode):
        if v5.sha(enc._pat_str) not in (v5.PAT_HASH[n] for n in v6.VOCABS):
            raise ValueError("Uncertified tokenizer")
        self.kernel = enc._core_bpe
        self.mode = mode
        self.text = text
        stride = {"split1024":1024, "scan1":1}.get(mode,64)
        self.index = _tiktoken.EditIndex(mode.startswith("split"), stride, mode != "no_cache64")
        if mode != "full":
            self.ids = self.index.initialize(self.kernel, text)

    def output(self):
        if self.mode == "full":
            return self.index.full_ids(self.kernel, self.text)
        return self.ids.copy()

    def edit(self, event):
        if self.mode == "full":
            self.text = v5.replace(self.text, event)
            return self.output()
        if self.mode != "cert64":
            return super().edit(event)
        p,q,replacement = event
        i,j,a,b,t,u = self.index.span(p,q)
        left, right = self.text[a:p], self.text[q:b]
        window = left + replacement + right
        middle, self.core_bytes = self.index.certified_window(
            self.kernel,i,j,window,left,right,self.ids)
        self.ids[t:u] = middle
        self.text = self.text[:p] + replacement + self.text[q:]
        return self.output()


def validate(enc, sessions):
    stats = Counter()
    for name, text, events, oracle in sessions:
        docs = {m:Document(enc,text,m) for m in MODES}
        previous = {}
        for step, e in enumerate([None,*events]):
            if e is not None:
                ref = docs["scan64"]
                p,q,x = e
                _,_,a,b,_,_ = ref.index.span(p,q)
                size = len((ref.text[a:p]+x+ref.text[q:b]).encode())
                stats.update(window_bytes=size, inserted_bytes=len(x.encode()), edits=1)
            for mode, doc in docs.items():
                got = doc.output() if e is None else doc.edit(e)
                assert array("I",got) == oracle[step], (name,step,mode,"IDs")
                if step:
                    old, saved = previous[mode]
                    assert old == saved, (mode,"old result changed")
                got.append(-1)
                assert array("I",doc.output()) == oracle[step], (mode,"aliased output")
                previous[mode] = (got, got.copy())
            assert docs["cert64"].index.checkpoints() == docs["scan64"].index.checkpoints()
            assert docs["split64"].index.checkpoints() == docs["scan64"].index.checkpoints()
            if e is not None:
                core = docs["cert64"].core_bytes
                assert len(e[2].encode()) <= core <= size
                stats.update(core_bytes=core, narrowed=int(core < size))
            stats["checked_outputs"] += len(MODES)
    return dict(stats)


def bench(enc, sessions, rng):
    total, initial = defaultdict(list), defaultdict(list)
    for _ in range(5):
        order = list(MODES)
        rng.shuffle(order)
        for mode in order:
            gc.collect()
            wall = init = 0
            for name,text,events,oracle in sessions:
                now = tick()
                doc = Document(enc,text,mode)
                ids = doc.output()
                dt = tick()-now
                init += dt
                wall += dt
                assert array("I",ids) == oracle[0], (mode,name)
                for step,e in enumerate(events,1):
                    now = tick()
                    ids = doc.edit(e)
                    wall += tick()-now
                    assert array("I",ids) == oracle[step], (mode,name,step)
                del ids,doc
            total[mode].append(wall)
            initial[mode].append(init)
    return total, initial


def prepared(enc, sessions):
    return [(name,text,events,v5.oracle(enc,text,events)) for name,text,events in sessions]


def main():
    out = Path("bpe-output/results.json")
    out.parent.mkdir(exist_ok=True)
    replica = int(os.environ.get("PYTHONHASHSEED","1"))
    rng = random.Random(810401+replica)
    report = dict(replica=replica, tables={})
    inputs = {k:v6.workload(ROOT/m) for k,m in (("Flask_pytest","v6_manifest.json"),
                                                 ("Click_Jinja","v7_holdout.json"))}
    for vocab in v6.VOCABS:
        enc = tiktoken.get_encoding(vocab)
        special = [("boundary",s,v5.synthetic(s,890214,30)[1]) for s in
                   ("", "Ａ9a🙂"*20, "9"*140+"x Z", " "*2048, "क्"*73, "\r\n你好́"*85)]
        validate(enc,prepared(enc,special))
        for panel,groups in inputs.items():
            for g,sessions in groups.items():
                if g == "stress" and panel == "Flask_pytest":
                    continue  # the synthetic stream is identical on both panels
                inputs_with_oracle = prepared(enc,sessions)
                diag = validate(enc,inputs_with_oracle)
                total,init = bench(enc,inputs_with_oracle,rng)
                ms = {k:statistics.median(v)/1e6 for k,v in total.items()}
                base = min(("split64","scan64"),key=ms.get)
                next_best = min((k for k in MODES if k!="cert64"),key=ms.get)
                summary = dict(panel=panel,vocab=vocab,group=g,ms=ms,diag=diag,
                               v7=base,best_control=next_best,
                               cert_vs_v7=ms[base]/ms["cert64"],
                               cert_vs_control=ms[next_best]/ms["cert64"])
                report["tables"][panel+"/"+vocab+"/"+g] = dict(**summary,total_ns=total,init_ns=init)
                print("V8_ROW",json.dumps(summary),flush=True)
                out.write_text(json.dumps(report,indent=2))
    report["gate"] = all(d["cert_vs_control"] >= v6.LIMITS[d["group"]] for d in report["tables"].values())
    print("V8_CERT_GATE",report["gate"],flush=True)
    out.write_text(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
