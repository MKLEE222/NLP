from pathlib import Path
d=Path('quotient_regime')
p=d/'kernel_fast.inc.rs'
s=p.read_text()
s=s.replace('pub struct AdaptiveKernel {','''pub struct AdaptiveKernel {
    seed2: Vec<(ACNodeId,ForestNodeId,ForestNodeId)>,
    tail3: Vec<(ACNodeId,ForestNodeId)>,
    seed3: Vec<(ACNodeId,ForestNodeId,ForestNodeId,ForestNodeId)>,''')
s=s.replace('        AdaptiveKernel {\n            root_step,','''        let started=std::time::Instant::now();
        let mut seed2=Vec::with_capacity(65536);
        for k in 0..65536usize {
            let (a,f)=root_step[k>>8];
            let z=self.trans_table.get(a,k as u8);
            seed2.push((z,f,self.forest_data.longest_token_node[z]));
        }
        let t2=started.elapsed().as_nanos();
        let mut seed3=Vec::with_capacity(65536);
        for k in 0..65536usize {
            let x=0xe0|(k>>12);
            let y=0x80|((k>>6)&63);
            let (a,f,g)=seed2[x*256+y];
            let z=self.trans_table.get(a,0x80|(k as u8 & 63));
            let longest=self.forest_data.longest_token_node[z];
            let n=&self.forest_data[longest];
            let get=|j:usize| match j {1=>g,2=>f,_=>FOREST_VIRTUAL_ROOT};
            let h=if n.skip_len<=2 && !n.verify(get) { self.trees.get(longest).search(get) } else { longest };
            seed3.push((z,f,g,h));
        }
        eprintln!("SEED_TABLE bytes2={} bytes3={} ns2={} ns3={}",std::mem::size_of_val(&seed2[..]),std::mem::size_of_val(&seed3[..]),t2,started.elapsed().as_nanos()-t2);
        let tail3: Vec<_> = seed3.iter().map(|&(z,_,_,h)| (z,h)).collect();
        let distinct = seed3.iter().map(|&(z,f,g,h)| (z.inner(),f.inner(),g.inner(),h.inner()))
            .collect::<std::collections::HashSet<_>>().len();
        eprintln!("HISTORY distinct={} tail_bytes={}",distinct,std::mem::size_of_val(&tail3[..]));
        AdaptiveKernel {
            seed2,seed3,tail3,root_step,''')
a=s.index('    pub fn research_bytes_fast(')
b=s.index('    /// Adaptive unconditional',a)
fun=s[a:b].replace('research_bytes_fast(', 'research_seed<const THREE:bool, const SPLIT:bool>(').replace('        &self,','        &self, ak:&AdaptiveKernel,',1)
fun=fun[:fun.index('        // i = 0')]+'''        if len<4 {return self.research_bytes_fast(b,out,ws);}
        let (mut ac,mut i)=if THREE && b[0]&0xf0==0xe0 {
            // Caller supplies complete UTF-8 pieces; index by payload, not language.
            let k=((b[0] as usize&15)<<12)|((b[1] as usize&63)<<6)|(b[2] as usize&63);
            let (z,f,g,h) = if SPLIT {
                let (_, f, g) = ak.seed2[((b[0] as usize)<<8) | b[1] as usize];
                let (z, h) = ak.tail3[k];
                (z, f, g, h)
            } else {
                ak.seed3[k]
            };
            ws.eager[1]=f;ws.eager[2]=g;ws.eager[3]=h;
            (z,3usize)
        } else {
            let (z,f,g)=ak.seed2[((b[0] as usize)<<8)|b[1] as usize];
            ws.eager[1]=f;ws.eager[2]=g;
            (z,2usize)
        };
        let eager_ptr=ws.eager.as_mut_ptr();
'''+fun[fun.index('        while i < len'):]
fun=fun.replace('        let eager_ptr = ws.eager.as_mut_ptr();','')
s=s[:b]+'    #[inline]\n'+fun+s[b:]
assert 'let mut seed3' in s
p.write_text(s)
p=d/'operators.inc.rs'
s=p.read_text().replace('const MISS_ENABLE: bool>','const MISS_ENABLE: bool, const SEED:usize>')
import re
s=re.sub(r'encode_adaptive_unified::<([^>]+)>',r'encode_adaptive_unified::<\1, 0>',s)
s=s.replace('solve_eager_choice::<ADAPT_KERNEL>(inc, ak, b, &mut out, &mut fast_ws);','''if SEED==0 {solve_eager_choice::<ADAPT_KERNEL>(inc,ak,b,&mut out,&mut fast_ws);}
                        else if SEED==2 {inc.research_seed::<false,false>(ak,b,&mut out,&mut fast_ws);}
                        else if SEED==4 {inc.research_seed::<true,true>(ak,b,&mut out,&mut fast_ws);}
                        else {inc.research_seed::<true,false>(ak,b,&mut out,&mut fast_ws);}''')
s=s.replace('            "density_a1",','            "density_a1", "root2", "root3", "moore_root2", "moore_root3",')
s=s.replace('            13 => {',''.join(f'            {i} => encode_adaptive_unified::<{front},false,false,true,{seed}>(fe,vocab_data,inc,ak,text),\n' for i,(front,seed) in enumerate([(0,2),(0,3),(1,2),(1,3)],14))+'            13 => {')
# All routed arms call the same precompiled fixed implementations.
fixed = [(2, 2), (2, 3), (1, 4), (2, 4)]
routes = [(18, 16), (19, 17), (19, 7), (21, 20)]
names = ['adapt_root2', 'adapt_root3', 'moore_split', 'adapt_split',
         'density_root2', 'density_root3', 'density_gated', 'density_split']

s = s.replace('"moore_root3",', '"moore_root3",\n            ' + ', '.join(f'"{name}"' for name in names) + ',')
arms = ''.join(f'            {i} => encode_adaptive_unified::<{front},false,false,true,{seed}>(fe,vocab_data,inc,ak,text),\n'
               for i, (front, seed) in enumerate(fixed, 18))
for i, (dense, sparse) in enumerate(routes, 22):
    arms += f'''            {i} => {{
                let arm = if dense_triples(text) {{ {dense} }} else {{ {sparse} }};
                run_arm(arm, c, g, inc, ak, fe, vocab_data, text)
            }}
'''
s = s.replace('            13 => {', arms + '            13 => {')
assert '25 => {' in s and '"density_split"' in s
assert '"root2"' in s and '14 => encode' in s
p.write_text(s)
