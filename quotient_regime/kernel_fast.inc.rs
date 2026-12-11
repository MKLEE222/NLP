// Appended to pinned mtc-inc-bpe src/inc_bpe.rs alongside demand_chain/kernel.inc.rs.

/// Reusable scratch buffer for sentinel-indexed prefix-horizon eager BPE.
pub struct FastEagerScratch {
    eager: Vec<ForestNodeId>,
}

impl Default for FastEagerScratch {
    fn default() -> Self {
        Self {
            eager: vec![FOREST_VIRTUAL_ROOT],
        }
    }
}

impl IncBpeTokenizer {
    /// Exact byte-normalized eager BPE using Theorem 4 (zero verify/search for i < 2)
    /// and a persistent 1-indexed sentinel buffer with unchecked prefix reads.
    #[inline]
    pub fn research_bytes_fast(
        &self,
        b: &[u8],
        out: &mut Vec<u32>,
        ws: &mut FastEagerScratch,
    ) {
        let len = b.len();
        if len == 0 {
            return;
        }
        if ws.eager.len() <= len {
            ws.eager.resize(len + 1, FOREST_VIRTUAL_ROOT);
        }
        // ws.eager[0] stays FOREST_VIRTUAL_ROOT across all invocations.
        let eager_ptr = ws.eager.as_mut_ptr();
        let bytes_ptr = b.as_ptr();

        // i = 0 (p_idx = 1): skip_len == 1, Theorem 4 guarantees zero verify/search.
        let mut ac = self.trans_table.get(AC_NODE_ROOT, unsafe { *bytes_ptr });
        let id0 = self.forest_data.longest_token_node[ac];
        unsafe { *eager_ptr.add(1) = id0 };

        if len >= 2 {
            // i = 1 (p_idx = 2): skip_len == 2 or ([b0, b1] not canonical), Theorem 4 guarantees exactness.
            ac = self.trans_table.get(ac, unsafe { *bytes_ptr.add(1) });
            let id1 = self.forest_data.longest_token_node[ac];
            unsafe { *eager_ptr.add(2) = id1 };
        }

        let mut i = 2usize;
        while i < len {
            let p_idx = i + 1;
            let x = unsafe { *bytes_ptr.add(i) };
            ac = self.trans_table.get(ac, x);
            let longest = self.forest_data.longest_token_node[ac];
            let n = &self.forest_data[longest];
            let get = |s: usize| -> ForestNodeId {
                if s == 0 || s > i {
                    FOREST_VIRTUAL_ROOT
                } else {
                    unsafe { *eager_ptr.add(p_idx - s) }
                }
            };
            let id = if (n.skip_len as usize) <= i && !n.verify(get) {
                self.trees.get(longest).search(get)
            } else {
                longest
            };
            unsafe { *eager_ptr.add(p_idx) = id };
            i += 1;
        }

        let start = out.len();
        out.reserve(len);
        let mut p = len;
        while p > 0 {
            let fid = unsafe { *eager_ptr.add(p) };
            let n = &self.forest_data[fid];
            out.push(n.repr_id.inner());
            p -= n.skip_len as usize;
        }
        out[start..].reverse();
    }
}
