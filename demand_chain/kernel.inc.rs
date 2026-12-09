
// Ordinary, byte-normalized dictionary only. CurrentTokenChain() is queried at EOF.
#[derive(Default)]
pub struct DemandScratch {
    heads: Vec<ForestNodeId>,
    memo: Vec<std::cell::Cell<ForestNodeId>>,
    eager: Vec<ForestNodeId>,
}

impl IncBpeTokenizer {
    fn demand_at<const TRACE: bool>(&self, p: usize, ws: &DemandScratch, count: &std::cell::Cell<usize>) -> ForestNodeId {
        let cached = ws.memo[p-1].get();
        if cached != FOREST_VIRTUAL_ROOT { return cached; }
        if TRACE { count.set(count.get()+1); }
        let longest = ws.heads[p-1];
        let n = &self.forest_data[longest];
        let get = |s| if s == 0 || s >= p { FOREST_VIRTUAL_ROOT }
            else { self.demand_at::<TRACE>(p-s,ws,count) };
        let id = if (n.skip_len as usize) < p && !n.verify(get) {
            self.trees.get(longest).search(get)
        } else { longest };
        ws.memo[p-1].set(id);
        id
    }

    pub fn research_bytes<const DEMAND: bool,const TRACE: bool,const GUARD: bool>(&self,b: &[u8],out:&mut Vec<u32>,ws:&mut DemandScratch)->usize {
        let mut ac = AC_NODE_ROOT;
        let start = out.len();
        let mut p = b.len();
        // Limit call stack independently of text; longer pieces run the iterative kernel.
        if DEMAND && p <= 256 {
            ws.heads.clear();
            ws.heads.reserve(p);
            for &x in b { ac=self.trans_table.get(ac,x); ws.heads.push(self.forest_data.longest_token_node[ac]); }
            ws.memo.clear(); ws.memo.resize_with(p,|| std::cell::Cell::new(FOREST_VIRTUAL_ROOT));
            let count=std::cell::Cell::new(0);
            while p>0 { let n=&self.forest_data[self.demand_at::<TRACE>(p,ws,&count)];
                out.push(n.repr_id.inner()); p-=n.skip_len as usize; }
            out[start..].reverse();
            count.get()
        } else {
            ws.eager.clear(); ws.eager.reserve(p);
            let mut bypassed = 0;
            for (i,&x) in b.iter().enumerate() {
                ac=self.trans_table.get(ac,x);
                let longest=self.forest_data.longest_token_node[ac];
                let n=&self.forest_data[longest];
                let get=|s:usize| if s==0 || s>i {FOREST_VIRTUAL_ROOT} else {ws.eager[i-s]};
                let mut id = longest;
                if (n.skip_len as usize) <= i {
                    let flag = if GUARD { self.history_guards[longest.inner() as usize] } else { 0 };
                    let valid = match flag { 1 => true, 2 => false, _ => n.verify(get) };
                    if GUARD && TRACE && flag != 0 {
                        assert_eq!(valid, n.verify(get));
                        bypassed += 1;
                    }
                    if !valid { id = self.trees.get(longest).search(get); }
                }
                ws.eager.push(id);
            }
            while p>0 {let n=&self.forest_data[ws.eager[p-1]]; out.push(n.repr_id.inner()); p-=n.skip_len as usize;}
            out[start..].reverse();
            if GUARD && TRACE { bypassed } else { b.len() }
        }
    }
}

impl IncBpeTokenizer {
    pub fn audit_byte_dependencies(&self,b:&[u8], out:&mut Vec<u32>)->[usize;7] {
        let mut ac=AC_NODE_ROOT;
        let mut resolved=vec![FOREST_VIRTUAL_ROOT;b.len()+1];
        let mut reads=vec![Vec::new();b.len()+1];
        let mut search=vec![false;b.len()+1];
        let mut check=vec![false;b.len()+1];
        for (i,&x) in b.iter().enumerate(){
            let p=i+1;
            ac=self.trans_table.get(ac,x);
            let longest=self.forest_data.longest_token_node[ac];
            let n=&self.forest_data[longest];
            let edges=std::cell::RefCell::new(&mut reads[p]);
            let get=|s:usize| if s==0 || s>=p {FOREST_VIRTUAL_ROOT} else {
                edges.borrow_mut().push(p-s); resolved[p-s]
            };
            resolved[p]=if (n.skip_len as usize)<p {
                check[p]=true;
                if !n.verify(get){search[p]=true;self.trees.get(longest).search(get)}else{longest}
            }else{longest};
        }
        let start=out.len();
        let mut pending=Vec::new();
        let mut p=b.len();
        while p>0 {
            pending.push(p);
            let n=&self.forest_data[resolved[p]];
            out.push(n.repr_id.inner());
            p-=n.skip_len as usize;
        }
        let emitted=out.len()-start;
        out[start..].reverse();
        let mut used=vec![false;b.len()+1];
        let (mut close,mut closed_reads,mut closed_search)=(0,0,0);
        while let Some(q)=pending.pop(){
            if std::mem::replace(&mut used[q],true){continue;}
            close+=1;closed_reads+=reads[q].len();closed_search+=usize::from(search[q]);
            pending.extend(reads[q].iter().copied());
        }
        [emitted, close, reads.iter().map(Vec::len).sum(), closed_reads, search.iter().filter(|&&x|x).count(), closed_search, check.iter().filter(|&&x|x).count()]
    }
}

impl IncBpeTokenizer {
    fn build_history_guards(&self) -> Vec<u8> {
        use std::collections::HashMap;
        const WIDTH: usize = 4;
        let mut tails: HashMap<&[u8], Vec<ForestNodeId>> = HashMap::new();
        let mut exact: HashMap<&[u8], Vec<ForestNodeId>> = HashMap::new();
        for (id, node) in self.forest_data.enumerate() {
            if id == FOREST_VIRTUAL_ROOT { continue; }
            let b = self.get_token(node.repr_id).unwrap();
            for w in 1..=WIDTH.min(b.len()) {
                tails.entry(&b[b.len()-w..]).or_default().push(id);
            }
            if b.len() < WIDTH { exact.entry(b).or_default().push(id); }
        }
        self.forest_data.enumerate().map(|(id, n)| {
            let s = n.suc_skip_len as usize;
            let len = n.skip_len as usize;
            if id == FOREST_VIRTUAL_ROOT || s == 0 || s >= len { return 0; }
            let b = self.get_token(n.repr_id).unwrap();
            assert_eq!(len, b.len());
            let cut = len - s;
            let w = WIDTH.min(cut);
            let visible = &b[cut-w..cut];
            let (lo, hi) = n.valid_range;
            let mut inside = false;
            let mut outside = false;
            if let Some(ids) = tails.get(visible) {
                let first = ids.partition_point(|&x| x < lo);
                let end = ids.partition_point(|&x| x < hi);
                inside = first < end;
                outside = end - first < ids.len();
            }
            for offset in 1..w {
                if let Some(ids) = exact.get(&visible[offset..]) {
                    for &prior in ids {
                        let valid = n.verify_skipped(prior);
                        inside |= valid;
                        outside |= !valid;
                    }
                }
            }
            match (inside, outside) {
                (true, false) => 1,
                (false, true) => 2,
                _ => 0,
            }
        }).collect()
    }
}
