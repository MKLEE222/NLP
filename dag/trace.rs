    // Verification only. All three consume the very same cache miss.
    pub fn trace_piece(&self, ak: &AdaptiveKernel, b: &[u8], out: &mut Vec<u32>, ws: &mut FastEagerScratch) {
        let n = b.len();
        assert!(n >= 4);
        let seed = if b[0] & 0xf0 == 0xe0 { 3 } else { 2 };
        let mut state = self.tokenization();
        state.reserve(n);
        let mut reference = Vec::new();
        for mode in 0..3 {
            let reads = std::cell::RefCell::new(vec![Vec::<usize>::new(); n + 1]);
            let mut searches = Vec::new();
            let mut ids = Vec::new();
            if mode == 0 {
                for &ch in b {
                    state.trace_feed(self.find_by_byte_unchecked(ch), &reads, &mut searches);
                }
                ids.extend(state.current_token_chain().token_ids().map(|t| t.inner()));
                ids.reverse();
                reference = ids.clone();
                out.extend_from_slice(&ids);
            } else {
                if mode == 1 {
                    self.trace_bytes_fast(b, &mut ids, ws, &reads, &mut searches);
                } else {
                    self.trace_seed::<true,false>(ak, b, &mut ids, ws, &reads, &mut searches);
                }
                assert_eq!(ids, reference);
                assert_eq!(&ws.eager[1..=n], state.forest_ids.as_slice());
            }
            let skips: Vec<usize> = state.inc_tokens().iter().map(|t| t.skip_len as usize).collect();
            let k = if mode == 2 { seed } else { 0 };
            println!("DAG|{mode}|{k}|{:?}|{:?}|{:?}", skips, reads.into_inner(), searches);
        }
    }
