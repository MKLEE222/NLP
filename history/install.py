from pathlib import Path
p=Path('quotient_regime/kernel_fast.inc.rs')
s=p.read_text()
i=s.index('pub fn research_bytes_adaptive(')
j=s.index('out[start..].reverse();',i)
j=s.index('}',j)+1
f=s[i:j].replace('research_bytes_adaptive(', 'history_ab<const WRITE:bool>(\n        &self, records:&mut Vec<(u32,u32)>,').replace('        &self,\n','')
k=f.index('let fi = fid.inner()')
l=f.index('out.push(repr);')
decode=f[k:l]
f=f[:k]+'''let (skip,repr)=if WRITE {{let (k,r)=records[p-1];(k as usize,r)}} else {read_node(fid)};
            '''+f[l:]
f=f.replace('let (mut ac, id0)', 'if WRITE {records.clear(); records.reserve(len);}\n        let read_node=|fid:ForestNodeId| { '+decode+' (skip,repr) };\n        let (mut ac, id0)')
for pos,id in [('1','id0'),('2','id1'),('p_idx','id')]:
 key='unsafe { *eager_ptr.add('+pos+') = '+id+' };'
 assert key in f
 f=f.replace(key,key+' if WRITE { let (k,r)=read_node('+id+'); records.push((k as u32,r)); }')
p.write_text(s[:j]+'\n    #[inline]\n    '+f+s[j:])
p=Path('quotient_regime/operators.inc.rs')
s=p.read_text().replace('let mut official = if SEED','let mut records=Vec::new(); let mut official = if SEED')
assert s.count('if SEED==9 {\n')==4
s=s.replace('if SEED==9 {\n','if SEED==11 {inc.history_ab::<true>(&mut records,b,&mut out,&mut fast_ws,ak);} else if SEED==10 {inc.history_ab::<false>(&mut records,b,&mut out,&mut fast_ws,ak);} else if SEED==9 {\n')
for a,seed,name,new in [(26,10,'official_tokenize','forest_only'),(27,11,'official_reuse','dual_history')]:
 i=s.index(f'            {a} =>')
 j=s.index('\n',i)
 s=s[:i]+f'            {a} => if dense_triples(text) {{encode_adaptive_unified::<2,false,false,true,{seed}>(fe,vocab_data,inc,ak,text)}} else {{encode_adaptive_unified::<1,false,false,true,{seed}>(fe,vocab_data,inc,ak,text)}},'+s[j:]
 s=s.replace('"'+name+'"','"'+new+'"')
p.write_text(s)
