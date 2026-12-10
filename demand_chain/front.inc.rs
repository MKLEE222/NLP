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

fn audit_doc(c:&CoreBPE,g:&Tokenizer,p:&IncBpeTokenizer,text:&str,name:&str,vocab:&str,cache:bool) -> Vec<u32> {
    let mut flat=vec![Slot{key:&[],start:0,end:0};1024];
    let mut out=Vec::new();
    let mut ws=mtc_inc_bpe::DemandScratch::default();
    let mut lazy=Vec::new();
    let mut pos=0;
    for (index,piece) in g.split(text).enumerate(){
        let b=piece.as_bytes();let begin=pos;pos+=b.len();
        let slot=if cache && b.len()<=32{
            let i=FxBuildHasher.hash_one(b) as usize & 1023;
            let hit=flat[i];
            if hit.key==b {out.extend_from_within(hit.start..hit.end);continue;}
            Some(i)
        }else{None};
        let start=out.len();
        if let Some(&id)=c.encoder.get(b){out.push(id);}
        else {
            let a=p.audit_byte_dependencies(b,&mut out);
            lazy.clear();
            let count=p.research_bytes::<true,true>(b,&mut lazy,&mut ws);
            assert_eq!(lazy,&out[start..]);
            if b.len()<=256 {assert_eq!(a[1],count);}
            println!("DEP,{vocab},{name},{},{index},{begin},{pos},{count},{}",usize::from(cache),a.map(|x|x.to_string()).join(","));
        }
        if let Some(i)=slot{flat[i]=Slot{key:b,start,end:out.len()};}
    }
    assert_eq!(pos,text.len());
    out
}

fn block_doc(c:&CoreBPE,g:&Tokenizer,p:&IncBpeTokenizer,text:&str,name:&str,vocab:&str,cache:bool) -> Vec<u32> {
    let mut flat=vec![Slot{key:&[],start:0,end:0};1024];
    let mut out=Vec::new();
    let mut pos=0;
    for (index,piece) in g.split(text).enumerate(){
        let b=piece.as_bytes();let begin=pos;pos+=b.len();
        let slot=if cache && b.len()<=32{
            let i=FxBuildHasher.hash_one(b) as usize & 1023;
            let hit=flat[i];
            if hit.key==b {out.extend_from_within(hit.start..hit.end);continue;}
            Some(i)
        }else{None};
        let start=out.len();
        if let Some(&id)=c.encoder.get(b){out.push(id);}
        else {
            let prefix = format!("BLOCK,{vocab},{name},{},{index},{begin}",usize::from(cache));
            p.audit_blocks(b,&mut out,&prefix);
        }
        if let Some(i)=slot{flat[i]=Slot{key:b,start,end:out.len()};}
    }
    assert_eq!(pos,text.len());
    out
}

fn planned_doc<const PLAN:bool>(c:&CoreBPE,g:&Tokenizer,p:&IncBpeTokenizer,text:&str,
        plan:&[(usize,usize,usize)], blocks:&[mtc_inc_bpe::BlockPayload]) -> Vec<u32> {
    let mut cursor=0;
    let mut local=Vec::new();
    let mut flat=vec![Slot{key:&[], start:0,end:0};1024];
    let mut ws=mtc_inc_bpe::DemandScratch::default();
    let mut out=Vec::with_capacity(text.len()/4);
    for (piece_id,piece) in g.split(text).enumerate() {
        let b=piece.as_bytes();
        let slot=if !flat.is_empty() && b.len()<=32 {
            let i=FxBuildHasher.hash_one(b) as usize & 1023; let v=flat[i];
            if v.key==b {out.extend_from_within(v.start..v.end); continue;} Some(i)
        } else {None};
        let start=out.len();
        if let Some(&id)=c.encoder.get(b){out.push(id);}
        else {
            if PLAN {
                local.clear();
                while let Some(&(piece_id_plan, offset, block))=plan.get(cursor) {
                    if piece_id_plan!=piece_id { break; }
                    local.push((offset,block));
                    cursor+=1;
                }
                p.planned_bytes(b,&mut out,&mut ws,&local,blocks);
            } else {
                p.research_bytes::<false,false>(b,&mut out,&mut ws);
            }
        }
        if let Some(i)=slot {flat[i]=Slot{key:b,start,end:out.len()};}
    }
    assert_eq!(cursor,plan.len());
    out
}

