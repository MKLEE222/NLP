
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

    pub fn research_bytes<const DEMAND: bool,const TRACE: bool>(&self,b: &[u8],out:&mut Vec<u32>,ws:&mut DemandScratch)->usize {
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
            for (i,&x) in b.iter().enumerate() {
                ac=self.trans_table.get(ac,x);
                let longest=self.forest_data.longest_token_node[ac];
                let n=&self.forest_data[longest];
                let get=|s:usize| if s==0 || s>i {FOREST_VIRTUAL_ROOT} else {ws.eager[i-s]};
                let id=if (n.skip_len as usize)<=i && !n.verify(get) {self.trees.get(longest).search(get)} else {longest};
                ws.eager.push(id);
            }
            while p>0 {let n=&self.forest_data[ws.eager[p-1]]; out.push(n.repr_id.inner()); p-=n.skip_len as usize;}
            out[start..].reverse();
            b.len()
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
