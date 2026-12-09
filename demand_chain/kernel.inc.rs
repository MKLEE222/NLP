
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
