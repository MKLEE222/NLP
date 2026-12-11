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

/// Packed AC-node fast gate table eliminating forest_data pointer chases
/// for unconditional (zero-dependency) and prefix-covering nodes.
#[repr(C)]
#[derive(Clone, Copy)]
pub struct AcFastEntry {
    pub longest: ForestNodeId,
    pub gate: u32, // u32::MAX if verify() reads zero predecessors; otherwise n.skip_len as u32
}

pub struct AdaptiveKernel {
    pub root_step: [(ACNodeId, ForestNodeId); 256],
    pub ac_fast: Vec<AcFastEntry>,
    pub node_emit: Vec<u32>, // ((skip_len as u32) << 24) | repr_id.inner(), u32::MAX if fallback
    pub total_ac_nodes: usize,
    pub uncond_ac_nodes: usize,
}

impl IncBpeTokenizer {
    /// Build compact L1/L2 lookup tables for adaptive zero-check and fast-emit execution.
    pub fn build_adaptive_kernel(&self) -> AdaptiveKernel {
        let mut root_step = [(AC_NODE_ROOT, FOREST_VIRTUAL_ROOT); 256];
        let mut visited = vec![false; 4096];
        let mut queue = Vec::with_capacity(4096);
        let mut max_ac = AC_NODE_ROOT.inner() as usize;
        let mut max_fid = 0usize;

        visited[AC_NODE_ROOT.inner() as usize] = true;
        queue.push(AC_NODE_ROOT);
        let mut head = 0usize;
        while head < queue.len() {
            let ac = queue[head];
            head += 1;
            let fid = self.forest_data.longest_token_node[ac];
            if (fid.inner() as usize) > max_fid {
                max_fid = fid.inner() as usize;
            }
            for byte in 0u8..=255u8 {
                let next = self.trans_table.get(ac, byte);
                let ni = next.inner() as usize;
                if ni >= visited.len() {
                    visited.resize(ni + 1024, false);
                }
                if !visited[ni] {
                    visited[ni] = true;
                    queue.push(next);
                    if ni > max_ac {
                        max_ac = ni;
                    }
                }
            }
        }

        for byte in 0usize..256 {
            let ac1 = self.trans_table.get(AC_NODE_ROOT, byte as u8);
            let fid1 = self.forest_data.longest_token_node[ac1];
            root_step[byte] = (ac1, fid1);
        }

        let default_entry = AcFastEntry {
            longest: FOREST_VIRTUAL_ROOT,
            gate: 0,
        };
        let mut ac_fast = vec![default_entry; max_ac + 1];
        let mut node_emit = vec![u32::MAX; max_fid + 1];
        let mut uncond_ac_nodes = 0usize;

        for &ac in &queue {
            let longest = self.forest_data.longest_token_node[ac];
            let n = &self.forest_data[longest];
            let mut touched = false;
            let ok = n.verify(|_| {
                touched = true;
                FOREST_VIRTUAL_ROOT
            });
            let gate = if ok && !touched {
                uncond_ac_nodes += 1;
                u32::MAX
            } else {
                n.skip_len as u32
            };
            ac_fast[ac.inner() as usize] = AcFastEntry { longest, gate };

            let fi = longest.inner() as usize;
            if (n.skip_len as u32) <= 255 && n.repr_id.inner() <= 0x00FF_FFFF {
                node_emit[fi] = ((n.skip_len as u32) << 24) | n.repr_id.inner();
            }
        }

        AdaptiveKernel {
            root_step,
            ac_fast,
            node_emit,
            total_ac_nodes: queue.len(),
            uncond_ac_nodes,
        }
    }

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

    /// Adaptive unconditional-gate eager BPE using `AdaptiveKernel`: skips `forest_data`
    /// lookups for both `i < 2`, prefix-covering nodes, and zero-dependency AC states,
    /// and avoids `forest_data` reads during packed backward emission.
    #[inline]
    pub fn research_bytes_adaptive(
        &self,
        b: &[u8],
        out: &mut Vec<u32>,
        ws: &mut FastEagerScratch,
        kernel: &AdaptiveKernel,
    ) {
        let len = b.len();
        if len == 0 {
            return;
        }
        if ws.eager.len() <= len {
            ws.eager.resize(len + 1, FOREST_VIRTUAL_ROOT);
        }
        let eager_ptr = ws.eager.as_mut_ptr();
        let bytes_ptr = b.as_ptr();
        let ac_fast_ptr = kernel.ac_fast.as_ptr();
        let emit_ptr = kernel.node_emit.as_ptr();
        let emit_len = kernel.node_emit.len();

        let (mut ac, id0) = unsafe { *kernel.root_step.get_unchecked(*bytes_ptr as usize) };
        unsafe { *eager_ptr.add(1) = id0 };

        if len >= 2 {
            ac = self.trans_table.get(ac, unsafe { *bytes_ptr.add(1) });
            let id1 = unsafe { *ac_fast_ptr.add(ac.inner() as usize) }.longest;
            unsafe { *eager_ptr.add(2) = id1 };
        }

        let mut i = 2usize;
        while i < len {
            let p_idx = i + 1;
            let x = unsafe { *bytes_ptr.add(i) };
            ac = self.trans_table.get(ac, x);
            let entry = unsafe { *ac_fast_ptr.add(ac.inner() as usize) };
            let longest = entry.longest;
            let id = if (entry.gate as usize) <= i {
                let n = &self.forest_data[longest];
                let get = |s: usize| -> ForestNodeId {
                    if s == 0 || s > i {
                        FOREST_VIRTUAL_ROOT
                    } else {
                        unsafe { *eager_ptr.add(p_idx - s) }
                    }
                };
                if !n.verify(get) {
                    self.trees.get(longest).search(get)
                } else {
                    longest
                }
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
            let fi = fid.inner() as usize;
            let pack = if fi < emit_len {
                unsafe { *emit_ptr.add(fi) }
            } else {
                u32::MAX
            };
            let (skip, repr) = if pack != u32::MAX {
                ((pack >> 24) as usize, pack & 0x00FF_FFFF)
            } else {
                let n = &self.forest_data[fid];
                (n.skip_len as usize, n.repr_id.inner())
            };
            out.push(repr);
            p -= skip;
        }
        out[start..].reverse();
    }
}
