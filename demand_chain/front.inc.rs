fn demand_doc<const LAZY:bool,const TRACE:bool>(c:&CoreBPE,g:&Tokenizer,p:&IncBpeTokenizer,text:&str) -> (Vec<u32>,[usize;9]) {
    let mut s=[0;9]; // raw bytes, computed prefix states, cold, repeated (doc gate, length gate, slot displaced), raw calls, cache hits, dict
    let mut seen=std::collections::HashSet::new();
    let mut flat=if text.len()>=4096 {vec![Slot{key:&[], start:0,end:0};1024]} else {vec![]};
    let mut ws=mtc_inc_bpe::DemandScratch::default();
    let mut out=Vec::with_capacity(text.len()/4);
    for piece in g.split(text) {
        let b=piece.as_bytes();
        let slot=if !flat.is_empty() && b.len()<=32 {
            let i=FxBuildHasher.hash_one(b) as usize & 1023; let v=flat[i];
            if v.key==b {out.extend_from_within(v.start..v.end); if TRACE{s[7]+=1;} continue;} Some(i)
        } else {None};
        let start=out.len();
        if let Some(&id)=c.encoder.get(b){out.push(id);if TRACE{s[8]+=1;}}
        else {
            let k=p.research_bytes::<LAZY,TRACE>(b,&mut out,&mut ws);
            if TRACE {s[0]+=b.len();s[1]+=k;s[6]+=1;
                let j=if seen.insert(b){2}else if flat.is_empty(){3}else if b.len()>32{4}else{5};
                s[j]+=1;}
        }
        if let Some(i)=slot {flat[i]=Slot{key:b,start,end:out.len()};}
    }
    (out,s)
}
