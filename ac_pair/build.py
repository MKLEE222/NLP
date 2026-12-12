"""Run after dag/build.py on the same generated Rust sources."""
from pathlib import Path
import sys
w=Path(sys.argv[1])
p=w/'source/mtc/src/inc_bpe.rs'
s=p.read_text()
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b)
i=s.index('pub fn root_dual<')
f=s[i:s.index('\n    }',i)+6]
f=one(f,'root_dual<','ac_pair<const MODE:u8,')
i=f.index('        while i < len')
j=f.index('            let n = &self.forest_data[longest];',i)
end=f.index('            i += 1;',j)
body=f[j:end]
f=f[:i]+"""        let mut hits=0usize;
        let mut attempts=0usize;
        let base=if MODE==3 {
            PAIR_PLAN.with(|p| {let mut t=p.borrow_mut();let base=t.1;t.1+=len;base})
        } else {0};
        if MODE==4 {PAIR_PLAN.with(|p|{let mut t=p.borrow_mut();let n=t.0.len();t.0.resize(n+len,0);t.1=n;});}
        let begin=i;
        while i<len {
            let x=b[i];
            let possible=i+1<len;
            let take=possible && if MODE==3 {
                PAIR_PLAN.with(|p|p.borrow().0[base+i]!=0)
            } else {
                (ak.pair_mask[ac.inner() as usize][x as usize/64]>>(x%64))&1!=0
            };
            if MODE==4 {
                attempts+=possible as usize;
                if take {hits+=1;PAIR_PLAN.with(|p|{let mut t=p.borrow_mut();let k=t.1+i;t.0[k]=1;});}
            }
            let mut step=|i:usize,longest:ForestNodeId| {
                let p_idx=i+1;
"""+body+"""
            };
            if take {
                let y=b[i+1];
                if MODE==1 {
                    ac=self.trans_table.get(ac,x);
                    step(i,self.forest_data.longest_token_node[ac]);
                    ac=self.trans_table.get(ac,y);
                    step(i+1,self.forest_data.longest_token_node[ac]);
                } else {
                    let (z,l,r)=ak.seed2[(x as usize)*256+y as usize];
                    if MODE==4 {
                        let mid=self.trans_table.get(ac,x);
                        let last=self.trans_table.get(mid,y);
                        assert_eq!(mid.inner(),ak.root_step[x as usize].0.inner());
                        assert_eq!(z.inner(),last.inner());
                        assert_eq!(l.inner(),self.forest_data.longest_token_node[mid].inner());
                        assert_eq!(r.inner(),self.forest_data.longest_token_node[last].inner());
                    }
                    step(i,l);step(i+1,r);ac=z;
                }
                i+=2;
            } else {
                ac=self.trans_table.get(ac,x);
                step(i,self.forest_data.longest_token_node[ac]);i+=1;
            }
        }
        if MODE==4 {
            let mut scratch=FastEagerScratch::default();
            let mut tmp=Vec::new();
            self.research_seed::<true,false>(ak,b,&mut tmp,&mut scratch);
            assert_eq!(&scratch.eager[..=len],&ws.eager[..=len]);
            println!("PAIR,{},{},{}",len-begin,attempts,hits);
        }
"""+f[f.index('        let start = out.len();',end):]
# Keep the detection branch observable, symmetrically in B and C.
f=f.replace('            if take {\n                let y','            let take=if MODE==1 || MODE==2 {std::hint::black_box(take)} else {take};\n            if take {\n                let y')
s=one(s,'pub struct AdaptiveKernel {','pub struct AdaptiveKernel {\n    pair_mask: Vec<[u64;4]>,')
s=one(s,'seed2,seed3,tail3,root_step,',"""seed2,seed3,tail3,root_step,
            pair_mask: {
                let started=std::time::Instant::now();
                let mut m=vec![[0u64;4];max_ac+1];
                for &q in &queue {
                    for x in 0..256usize {
                        if self.trans_table.get(q,x as u8).inner()==root_step[x].0.inner() {
                            m[q.inner() as usize][x/64]|=1u64<<(x%64);
                        }
                    }
                }
                println!("PAIR_BUILD,{},{}",m.len()*32,started.elapsed().as_nanos());
                m
            },""")
p.write_text(s+"""
std::thread_local! {static PAIR_PLAN:std::cell::RefCell<(Vec<u8>,usize)>=std::cell::RefCell::new((Vec::new(),0));}
impl IncBpeTokenizer {
    pub fn reset_pair(&self,clear:bool){PAIR_PLAN.with(|p|{let mut t=p.borrow_mut();t.1=0;if clear {t.0.clear();}});}
    #[inline]
"""+f+'\n}\n')
p=w/'probe/src/operators.inc.rs'
s=p.read_text()
s=one(s,'"root_dual", "trace_piece",','"root_dual", "trace_piece", "pair_audit","pair_b","pair_c","pair_d",')
s=one(s,'vec![0,1,3,5,6,13,23,26,27,28,29,30,32];','vec![28,32,35,36,37];')
arms=''
calls=''
for arm,mode in [(34,4),(35,1),(36,2),(37,3)]:
    seed=arm+10
    calls+=f'if SEED=={seed} {{inc.ac_pair::<{mode},true,false>(ak,&mut records,b,&mut out,&mut fast_ws);}} else '
    reset={4:'inc.reset_pair(true);',3:'inc.reset_pair(false);'}.get(mode,'')
    arms+=f'''            {arm} => {{ {reset} if dense_triples(text) {{
                encode_adaptive_unified::<2,false,false,true,{seed}>(fe,vocab_data,inc,ak,text)
            }} else {{ encode_adaptive_unified::<1,false,false,true,{seed}>(fe,vocab_data,inc,ak,text) }} }},
'''
assert s.count('if SEED==14 {')==4
s=s.replace('if SEED==14 {',calls+'if SEED==14 {')
s=one(s,'            29 => super::encode',arms+'            29 => super::encode')
s=one(s,'if arm_idx == 33','if arm_idx == 34 {println!("PAIR_DOC,{suite},{vocab},{name}");}\n                if arm_idx == 33')
p.write_text(s)
