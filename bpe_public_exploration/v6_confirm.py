"""V6 holdout, complete owned ID list per edit, pinned inputs and fixed gates."""
import argparse
from array import array
from collections import Counter, defaultdict
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import random
import statistics
import sys
import time
import tracemalloc

import regex
import tiktoken
import experiment as v5
from v6_repair import Document

ROOT=Path(__file__).resolve().parent
CANDIDATE='bilateral'
CONTROLS=tuple(v5.METHODS)+('matched_native','piece_native','paper')
METHODS=CONTROLS+(CANDIDATE,)
VOCABS=('cl100k_base','o200k_base')
LIMITS={'code':1.10,'prose':1.10,'reflow':0.95,'stress':0.95}


def state(enc,text,mode):
    if mode in v5.METHODS:
        return v5.state(enc,text,mode)
    return Document(enc,text,mode)


def workload(manifest=None):
    spec=json.loads((manifest or (ROOT/'v6_manifest.json')).read_text())
    groups={g:[] for g in LIMITS}
    for repo,info in spec.items():
        for path,hashes in info['files'].items():
            contents=[]
            for revision,expected in zip(info['revisions'],hashes):
                local=ROOT/'fixtures'/repo/revision/path
                blob=local.read_bytes() if local.exists() else v5.download(repo,revision,path).encode()
                blob_id=hashlib.sha1(b'blob '+str(len(blob)).encode()+b'\0'+blob).hexdigest()
                if blob_id!=expected: raise ValueError((repo,path,revision,blob_id,expected))
                contents.append(blob.decode())
            old,new=contents
            changes=v5.diff_edits(old,new)
            assert changes
            groups['code' if path.endswith('.py') else 'prose'].append((repo+'/'+path,old,changes))
    for name,old,edits in groups['prose']:
        groups['reflow'].append((name,old.replace('\n',' '),[(p,q,x.replace('\n',' ')) for p,q,x in edits]))
    for i,(name,text) in enumerate([
            ('spaces',' '*4096),('punctuation','=-'*2048),
            ('han','中文编辑无需空格。'*500),('mixed',"word7 修订\r\nA42 ไทย🙂 "*320),
            ('long_word','a'*1792+'z'*1024),('no_whitespace','ababb'*927)]):
        old,edits=v5.synthetic(text,610701+i,16)
        groups['stress'].append((name,old,edits))
    return groups


def correctness(enc):
    checks=0
    for s in ('','a',"'m 中\r\n", '9'*144,' '*4096,'xy!!z'*303):
        old,edits=v5.synthetic(s,90872,40)
        for mode in ('matched_native','piece_native','paper',CANDIDATE):
            current=old
            st=state(enc,current,mode)
            previous=st.output()
            assert previous==enc.encode_ordinary(current)
            for e in edits:
                saved=previous.copy()
                current=v5.replace(current,e)
                got=st.edit(e)
                assert previous==saved and got==enc.encode_ordinary(current)
                got.append(-1)
                previous=st.output()
                assert previous==enc.encode_ordinary(current)
                checks+=1
    return checks


def q95(numbers):
    s=sorted(numbers)
    return s[math.ceil(.95*len(s))-1]


def one(enc,name,old,edits,gold,mode):
    tick=time.perf_counter_ns
    t=tick()
    st=state(enc,old,mode)
    out=st.output()
    init=tick()-t
    assert array('I',out)==gold[0],(name,mode,'init')
    latency=[]
    for i,e in enumerate(edits):
        t=tick()
        out=st.edit(e)
        latency.append(tick()-t)
        assert array('I',out)==gold[i+1],(name,mode,i)
    return init,latency,dict(getattr(st,'stats',{}))


def measure(enc,sessions):
    prepared=[(p,t,ed,v5.oracle(enc,t,ed)) for p,t,ed in sessions]
    rounds=defaultdict(list)
    session=defaultdict(lambda:defaultdict(list))
    latency=defaultdict(list)
    counts=defaultdict(Counter)
    rng=random.Random(80611)
    for r in range(5):
        order=list(METHODS)
        rng.shuffle(order)
        for m in order:
            gc.collect()
            total=0
            for p,t,eds,ref in prepared:
                init,lat,ct=one(enc,p,t,eds,ref,m)
                elapsed=init+sum(lat)
                total+=elapsed
                session[m][p].append({'initial':init,'edit':sum(lat),'total':elapsed})
                latency[m].extend(lat)
                if r==0: counts[m].update(ct)
            rounds[m].append(total)
    scores={m:statistics.median(ts)/1e6 for m,ts in rounds.items()}
    best=min(CONTROLS,key=scores.get)
    peak={}
    p,src,ed,_=max(prepared,key=lambda row:len(row[1]))
    for m in dict.fromkeys((best,'native_full','piece_native','paper',CANDIDATE)):
        gc.collect()
        tracemalloc.start()
        st=state(enc,src,m)
        ids=st.output()
        for e in ed: ids=st.edit(e)
        peak[m]=tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        del st,ids
    return dict(edits=sum(len(es) for _,_,es in sessions),refs=[p for p,_,_ in sessions],
                best=best,ratio=scores[best]/scores[CANDIDATE],total_ms=scores,
                p50_us={m:statistics.median(v)/1000 for m,v in latency.items()},
                p95_us={m:q95(v)/1000 for m,v in latency.items()},
                peak_python_alloc_bytes=peak,peak_session=p,counters=counts,
                rounds_total_ns=rounds,per_session_ns=session)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--output',type=Path,default=Path('v6_results.json'))
    args=ap.parse_args()
    groups=workload()
    out=dict(protocol='v6-whole-document-bilateral',environment={
        'replica':os.getenv('PYTHONHASHSEED'),'python':sys.version,'tiktoken':tiktoken.__version__,
        'regex':regex.__version__},limits=LIMITS,methods=METHODS,vocabs={})
    def save():args.output.write_text(json.dumps(out,indent=2)+'\n')
    save()
    for n in VOCABS:
        enc=tiktoken.get_encoding(n)
        assert v5.sha(enc._pat_str)==v5.PAT_HASH[n]
        table={}
        out['vocabs'][n]={'workloads':table,'ownership_checks':correctness(enc)}
        save()
        for g,ss in groups.items():
            result=measure(enc,ss)
            table[g]=result
            save()
            print('V6_RESULT',json.dumps(dict(vocab=n,group=g,edits=result['edits'],best=result['best'],
                baseline_ms=result['total_ms'][result['best']],candidate_ms=result['total_ms'][CANDIDATE],
                paper_ms=result['total_ms']['paper'],native_ms=result['total_ms']['native_full'],
                ratio=result['ratio'],repairs=result['counters'][CANDIDATE].get('piece_repairs',0),
                fallback=result['counters'][CANDIDATE].get('widening_fallbacks',0),
                p95_us=result['p95_us'][CANDIDATE],peak=result['peak_python_alloc_bytes'][CANDIDATE])),flush=True)
    passed=all(out['vocabs'][n]['workloads'][g]['ratio']>=limit for n in VOCABS for g,limit in LIMITS.items())
    out['performance_gate']=passed
    save()
    print('V6_PERFORMANCE_GATE',passed,flush=True)


if __name__=='__main__':
    main()
