"""Development only. Based on 35d33cd42c0f5a146cf792802c71dcb1b62ca2c3. No G3. One paired experiment with two jobs on four existing panels. Full ordinary IDs. Primary Mask3 vs density_root3 on transfer, anticipate gains on Chinese/Japanese, reject broad speed claim if either vocabulary fails to improve on either transfer job. Remaining panels are regressions, report every cell. Context3 is a secondary conservative refinement, Exact2 and Exact3 use interval indexes, Hybrid tries Mask3 then Exact2, Forced charges a black-box check with no skip. Pristine matched is the external control. Same binary and frontends. Verify output against gold, check jumped AC exits by replay and every prefix forest ID against Root3 in untimed clones. Report nine paired round ratios per document via median then equal-document geometric mean. Offline index generation and loading outside warm timer. No change of default. Local C++ diagnostic predicted that the exact queries may cost more than the work saved. No Rust results seen before this registration."""

from pathlib import Path
import sys,base64,collections,struct,hashlib,time
W=Path(sys.argv[1])
def index(vocab):
    start=time.time()
    raw=(W/'bundle/ranks'/vocab).read_bytes()
    assert hashlib.sha256(raw).hexdigest() in ('223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7','446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d')
    V={base64.b64decode(t):int(i) for t,i in map(bytes.split,raw.splitlines())}
    T=sorted(V,key=V.get)
    assert all(V[x]==i for i,x in enumerate(T))
    P={b'':0}
    right=collections.defaultdict(list)
    edges=[]
    for w in T:
        for j in range(1,len(w)+1):
            P.setdefault(w[:j],len(P))
        if len(w)==1:continue
        p=[w[i:i+1] for i in range(len(w))]
        while len(p)>2:
            r,i=min((V.get(p[i]+p[i+1],10**9),i) for i in range(len(p)-1))
            assert r<V[w]
            p[i:i+2]=[T[r]]
        a,b=map(V.get,p)
        assert max(a,b)<V[w]
        right[b].append(V[w])
        edges.append((a,b,V[w]))
    def euler(tree,roots):
        lo={};hi={}
        def visit(i):
            lo[i]=len(lo)
            for j in reversed(tree.get(i,())):visit(j)
            hi[i]=len(lo)
        for r in roots:visit(r)
        return lo,hi
    lo,hi=euler(right,[V[x] for x in T if len(x)==1])
    from bisect import bisect_right
    blocks=collections.defaultdict(list)
    masks=collections.defaultdict(lambda:[0,0,0])
    def flag(m,x):
        b=x[-1];m[0]|=1<<(b&63)
        if len(x)==1:m[1]|=1<<(b&63)
        else:
            a=x[-2];m[2]|=1<<((a*37+b*13+(a>>3))&63)
    for a,b,w in edges:
        children=right[a];j=bisect_right(children,w)
        end=hi[children[j]] if j<len(children) else lo[a]+1
        blocks[b].append((lo[a],end))
        flag(masks[b],T[a])
    fail=collections.defaultdict(list)
    for x,i in P.items():
        if i:fail[next(P[x[j:]] for j in range(1,len(x)+1) if x[j:] in P)].append(i)
    tin,tout=euler(fail,[0])
    events=collections.defaultdict(list);bits=collections.defaultdict(lambda:[0,0,0])
    for x,i in P.items():
        for n in (2,3):
            if len(x)<=n:continue
            a,b=x[:-n],x[-n:]
            if n==3 and not (224<=b[0]<240 and 128<=b[1]<192 and 128<=b[2]<192):continue
            u=P[a]
            events[b].extend([(tin[u],i),(tout[u],-i)])
            if n==3:flag(bits[b],a)
    data=bytearray()
    def emit(*a):data.extend(struct.pack('<'+'I'*len(a),*a))
    emit(len(P),len(T))
    for x,i in P.items():
        emit(P[x[:-1]],x[-1] if x else 0,tin[i])
    for w in T:
        i=V[w];emit(P[w],lo[i],len(blocks[i]))
        for l,r in blocks[i]:emit(l,r)
    distinct=set()
    for k in range(131072):
        b=k.to_bytes(2,'big') if k<65536 else bytes([224|((k>>12)&15),128|((k>>6)&63),128|(k&63)])
        if k>=65536:
            m=bits[b]
            for j in range(1,4):
                for h,y in enumerate(masks.get(V.get(b[:j]),())):m[h]|=y
            data.extend(struct.pack('<QQQ',*m));distinct.add(m[0])
        emit(*(V.get(b[:j],0xffffffff) if j<=len(b) else 0xffffffff for j in range(1,4)))
        stack=[0]
        emit(len(events[b]))
        for l,z in sorted(events[b]):
            if z<0:stack.pop()
            else:stack.append(z)
            emit(l,stack[-1])
        assert stack==[0]
    assert len(distinct)==(192 if len(T)==100256 else 1510)
    print('INDEX',vocab,len(P),len(distinct),len(data),time.time()-start,flush=True)
    (W/'bundle'/(vocab+'.ir')).write_bytes(data)
for vocab in ('cl100k_base','o200k_base'):index(vocab)

RS=r'''#[derive(Default)]
struct IrIndex {
    masks:Vec<u64>, extra:Vec<(u64,u64)>, ac:Vec<u32>, forest:Vec<u32>,
    banned:Vec<(u32,u32)>, offsets:Vec<usize>,
    tests:Vec<[u32;3]>, bounds:Vec<usize>, exits:Vec<(u32,ACNodeId)>,
}
impl IrIndex {
    #[inline(always)]
    fn exact(&self, k:usize, f:ForestNodeId, a:ACNodeId, fallback:ACNodeId)->Option<ACNodeId>{
        let x=self.forest[f.inner() as usize];
        for &v in &self.tests[k] {
            if v==u32::MAX {continue;}
            let i=v as usize;
            let r=&self.banned[self.offsets[i]..self.offsets[i+1]];
            let j=r.partition_point(|p|p.0<=x);
            if j>0 && x<r[j-1].1 {return None;}
        }
        let r=&self.exits[self.bounds[k]..self.bounds[k+1]];
        if r.is_empty(){return Some(fallback);}
        let y=self.ac[a.inner() as usize];
        let j=r.partition_point(|p|p.0<=y);
        if j==0 || r[j-1].1.inner()==AC_NODE_ROOT.inner(){Some(fallback)}else{Some(r[j-1].1)}
    }
}
impl IncBpeTokenizer {
    pub fn ir_load(&self, ak:&mut AdaptiveKernel, bytes:&[u8]){
        let mut it=bytes.chunks_exact(4);
        let mut read=||u32::from_le_bytes(it.next().unwrap().try_into().unwrap());
        let mut d=IrIndex::default();
        let p=read() as usize;let v=read() as usize;
        assert_eq!(p,ak.total_ac_nodes);
        let mut states=vec![AC_NODE_ROOT;p];
        d.ac=vec![u32::MAX;ak.ac_fast.len()];
        d.forest=vec![u32::MAX;ak.node_emit.len()];
        for i in 0..p {
            let parent=read() as usize;let b=read() as u8;
            if i>0 {states[i]=self.trans_table.get(states[parent],b);}
            let idx=states[i].inner() as usize;
            assert_eq!(d.ac[idx],u32::MAX);d.ac[idx]=read();
        }
        for _ in 0..v {
            let q=states[read() as usize];
            let f=self.forest_data.longest_token_node[q].inner() as usize;
            assert_eq!(d.forest[f],u32::MAX);d.forest[f]=read();
            let start=d.banned.len();d.offsets.push(start);
            for _ in 0..read(){d.banned.push((read(),read()));}
            d.banned[start..].sort_unstable();
            assert!(d.banned[start..].windows(2).all(|w|w[0].1<=w[1].0));
        }
        d.offsets.push(d.banned.len());
        for k in 0..131072 {
            if k>=65536{
                let mut mask=||read() as u64 | ((read() as u64)<<32);
                d.masks.push(mask());d.extra.push((mask(),mask()));
            }
            d.tests.push([read(),read(),read()]);
            d.bounds.push(d.exits.len());
            for _ in 0..read(){d.exits.push((read(),states[read() as usize]));}
        }
        d.bounds.push(d.exits.len());
        assert_eq!(it.len(),0);
        ak.ir=d;
    }
'''
HOP=r'''            let mut jump=0usize;
            if MODE!=2 && i+3<=len && b[i]&0xf0==0xe0 {
                let k=((b[i] as usize&15)<<12)|((b[i+1] as usize&63)<<6)|(b[i+2] as usize&63);
                let bit=1u64<<(b[i-1]&63);
                let mut pass=ak.ir.masks[k]&bit==0;
                if MODE==6 && !pass {
                    let a=b[i-2] as usize;let c=b[i-1] as usize;
                    let (u,v)=ak.ir.extra[k];
                    pass=u&bit==0 && v&(1u64<<((a*37+c*13+(a>>3))&63))==0;
                }
                if MODE==5 {std::hint::black_box(pass);pass=false;}
                let exit=if MODE==3 {
                    ak.ir.exact(65536+k,unsafe { *eager_ptr.add(i) },ac,ak.seed3[k].0)
                } else if pass {Some(ak.seed3[k].0)}else{None};
                if let Some(z)=exit {
                    let (_,f,g,h)=ak.seed3[k];
                    unsafe { *eager_ptr.add(i+1)=f; }unsafe { *eager_ptr.add(i+2)=g; }unsafe { *eager_ptr.add(i+3)=h; }
                    ac=z;jump=3;
                }
            }
            if (MODE==2 || MODE==4) && jump==0 && i+2<=len {
                let k=((b[i] as usize)<<8)|b[i+1] as usize;
                let (base,f,g)=ak.seed2[k];
                if let Some(z)=ak.ir.exact(k,unsafe { *eager_ptr.add(i) },ac,base){
                    unsafe { *eager_ptr.add(i+1)=f; }unsafe { *eager_ptr.add(i+2)=g; }ac=z;jump=2;
                }
            }
            if jump>0 {
                if CHECK {
                    let mut actual=AC_NODE_ROOT;
                    for &byte in &b[..i+jump]{actual=self.trans_table.get(actual,byte);}
                    assert_eq!(ac.inner(),actual.inner());
                }
                i+=jump;continue;
            }
'''

def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b)
src=W/'source/mtc/src/inc_bpe.rs'
s=src.read_text()
s=once(s,'pub struct AdaptiveKernel {','pub struct AdaptiveKernel {\n    ir:IrIndex,')
s=once(s,'seed2,seed3,tail3,root_step,','ir:IrIndex::default(),seed2,seed3,tail3,root_step,')
i=s.index('pub fn research_seed<')
fn=s[i:s.index('\n    }',i)+6]
fn=once(fn,'research_seed<const THREE:bool, const SPLIT:bool>', 'ir_run<const THREE:bool, const SPLIT:bool,const MODE:usize,const CHECK:bool>')
fn=once(fn,'while i < len {','while i < len {\n'+HOP)
fn=once(fn,'let start = out.len();','''if CHECK {
            let mut gold=FastEagerScratch::default();
            let mut ids=Vec::new();
            self.research_seed::<true,false>(ak,b,&mut ids,&mut gold);
            for pos in 1..=len {assert_eq!(ws.eager[pos].inner(),gold.eager[pos].inner());}
        }
        let start = out.len();''')
src.write_text(s+'\n'+RS+'\n    #[inline]\n    '+fn+'\n}\n')
ops=W/'probe/src/operators.inc.rs'
s=ops.read_text()
i=s.index('    fn encode_adaptive_unified')
j=s.index('    fn encode_dense_a_bt',i)
f=s[i:j]
assert f.count('if SEED==14 {')==4
calls=''.join('if SEED=='+str(100+idx)+' {inc.ir_run::<true,false,'+str(mode)+','+check+'>(ak,b,&mut out,&mut fast_ws);} else ' for idx,(mode,check) in enumerate([(k,b) for b in ('false','true') for k in range(1,7)]))
s=s[:i]+f.replace('if SEED==14 {',calls+'if SEED==14 {')+s[j:]
s=once(s,'let ak = inc.build_adaptive_kernel();','''let mut ak = inc.build_adaptive_kernel();
        let ir_bytes=std::fs::read(root.join(format!("{vocab}.ir"))).unwrap();
        let t=Instant::now();
        inc.ir_load(&mut ak,&ir_bytes);
        eprintln!("IR_LOAD {} {}",ir_bytes.len(),t.elapsed().as_nanos());
        drop(ir_bytes);''')
names=['mask3','exact2','exact3','hybrid','forced','context3']
s=once(s,'"pristine_tokenize",','"pristine_tokenize",'+''.join('"'+x+'",' for x in names+['check_'+x for x in names]))
arms=''
for a in range(36,48):
    arms+=f'''            {a} => if dense_triples(text) {{
                encode_adaptive_unified::<2,false,false,true,{a+64}>(fe,vocab_data,inc,ak,text)
            }} else {{ encode_adaptive_unified::<1,false,false,true,{a+64}>(fe,vocab_data,inc,ak,text) }},
'''
s=once(s,'            29 => super::encode',arms+'            29 => super::encode')

import re
s,n=re.subn(r'let mut order: Vec<usize> = vec!\[0,1,3,5,6,13,23,26,27,28,29,30,32,34,35\];','let mut order: Vec<usize> = vec![23,34,36,37,38,39,40,41];',s)
assert n==1
s=once(s,'for arm_idx in 0..arm_names.len() {','for arm_idx in [23usize,34,36,37,38,39,40,41,42,43,44,45,46,47] {')
s=once(s,'// 2. Cache-forced-OFF paired timing','if std::hint::black_box(true) {continue;}\n            // 2. Cache-forced-OFF paired timing')
ops.write_text(s)
