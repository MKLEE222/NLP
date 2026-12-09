"""Check whether nonempty serialized cell payloads are exactly representable by a contiguous token slice."""
import base64,bisect,csv,io,json,sys
from pathlib import Path
import tiktoken
def payloads(buf):
    rows=[];row=[]; i=0
    while i<len(buf):
        if buf[i]==34:
            i+=1;a=i
            valbuf=bytearray()
            while buf[i]!=34:
                if buf[i]==92:
                    i+=1
                    assert buf[i] in (34,92)
                valbuf.append(buf[i]);i+=1
            z=i;i+=1;val=bytes(valbuf)
        else:
            a=i
            while i<len(buf) and buf[i] not in (10,13,44):i+=1
            z=i;val=buf[a:z]
        row.append((a,z,val.decode()))
        if i<len(buf) and buf[i]==44:
            i+=1
            if i==len(buf):row.append((i,i,''))
        else:
            if i<len(buf):
                assert buf[i] in (10,13);i+=2 if buf[i:i+2]==b'\r\n' else 1
            rows.append(row);row=[]
    if row:rows.append(row)
    assert [[v for a,z,v in r] for r in rows]==list(csv.reader(io.StringIO(buf.decode(),newline=''),escapechar=chr(92),doublequote=False))
    return rows
root,docs=map(Path,sys.argv[1:3]); records=[]
from collections import defaultdict
questions=defaultdict(list)
if len(sys.argv)>3:
    meta={r['source']:r['name'] for r in json.loads(Path(sys.argv[3]).read_text())}
    for file in map(Path,sys.argv[4:]):
        with file.open() as f:
            for r in csv.DictReader(f,delimiter='\t',quoting=csv.QUOTE_NONE):
                if r['context'] in meta: questions[meta[r['context']]].append((r['id'],r['targetValue']))

for v in ('cl100k_base','o200k_base'):
 ranks={base64.b64decode(b):int(i) for b,i in (l.split() for l in (root/'ranks'/v).read_bytes().splitlines())}
 enc=tiktoken.Encoding(name=v,pat_str=(root/(v+'.pattern')).read_text(),mergeable_ranks=ranks,special_tokens={})
 for p in sorted(docs.iterdir()):
    b=p.read_bytes(); rows=payloads(b);ids=enc.encode_ordinary(b.decode()); edges=[0]
    for id in ids:
        t=enc.decode_single_token_bytes(id); assert b[edges[-1]:edges[-1]+len(t)]==t;edges.append(edges[-1]+len(t))
    assert edges[-1]==len(b); bounds=set(edges)
    parts=enc.decode_tokens_bytes(ids)
    n=bad=0
    for row in rows:
        for a,z,_ in row:
            if a==z:continue
            n+=1;bad+=a not in bounds or z not in bounds
            i=bisect.bisect_right(edges,a)-1;j=bisect.bisect_left(edges,z)
            assert edges[i]<=a<edges[i+1] and edges[j-1]<z<=edges[j]
            window=b''.join(parts[i:j])
            assert window[a-edges[i]:z-edges[i]]==b[a:z]
    ans=defaultdict(list)
    for row in rows[1:]:
        for a,z,val in row:
            if a<z and b[a:z]==val.encode():
                i=bisect.bisect_right(edges,a)-1;j=bisect.bisect_left(edges,z)
                exact=a in bounds and z in bounds
                cover=b[edges[i]:edges[j]]
                ans[val].append((exact, exact or cover.strip(b' \r\n\t",')==b[a:z]))
    matched=blocked=after_trim=0
    for q,target in questions[p.name]:
        if '|' in target or chr(92) in target or target not in ans: continue
        matched+=1;blocked+=not any(x[0] for x in ans[target]);after_trim+=not any(x[1] for x in ans[target])
    records.append(dict(questions=len(questions[p.name]),after_exact_or_generic_strip=after_trim,literal_single_cell=matched,all_matching_cells_require_clip=blocked,v=v,name=p.name,rows=len(rows),ids=len(ids),nonempty_payloads=n,requires_byte_offset=bad))
print(json.dumps(records,indent=2))
