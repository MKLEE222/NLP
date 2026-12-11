// Stratified vocab blocks, miss-only memoization, Theorem 3a/3b/4/5 operators,
// and paired benchmark/verification suite for quotient_regime.

mod quotient_ops {
    use super::{core, paper_model, CoreBPE, IncBpeTokenizer, Tokenizer};
    use bpe_openai::quotient_dfa::{Frontends, QuotientAutomaton};
    use mtc_inc_bpe::{DemandScratch, FastEagerScratch};
    use rustc_hash::FxBuildHasher;
    use std::hash::BuildHasher;
    use std::hint::black_box;
    use std::path::Path;
    use std::time::Instant;

    const CANON_BIT: u32 = 1 << 24;
    const ID_MASK: u32 = 0x00FF_FFFF;

    #[inline(always)]
    fn pack_short(b: &[u8]) -> u64 {
        let len = b.len();
        debug_assert!((3..=8).contains(&len));
        let p = b.as_ptr();
        if len == 3 {
            unsafe {
                let lo = p.cast::<u16>().read_unaligned().to_le() as u64;
                lo | ((*p.add(2) as u64) << 16)
            }
        } else {
            unsafe {
                let lo = p.cast::<u32>().read_unaligned().to_le() as u64;
                let hi = p.add(len - 4).cast::<u32>().read_unaligned().to_le() as u64;
                lo | (hi << ((len - 4) << 3))
            }
        }
    }

    #[inline(always)]
    fn hash_short(word: u64, len: usize) -> usize {
        let mut h = (word ^ ((len as u64) << 56)).wrapping_mul(0x517cc1b727220a95);
        h ^= h >> 32;
        h ^= h >> 17;
        h as usize
    }

    #[repr(C)]
    #[derive(Clone, Copy, Default)]
    struct ShortVocabSlot {
        word: u64,
        meta: u32,
        _pad: u32,
    }

    #[repr(C)]
    #[derive(Clone, Copy, Default)]
    struct LongVocabSlot {
        hash32: u32,
        offset: u32,
        len: u16,
        flags: u16,
        id: u32,
    }

    pub struct ArenaVocab {
        pub byte_id: [u32; 256],
        pub pair_id: Box<[u32; 65536]>,
        short_slots: Vec<ShortVocabSlot>,
        short_mask: usize,
        long_arena: Vec<u8>,
        long_slots: Vec<LongVocabSlot>,
        long_mask: usize,
        pub max_len_by_first: [u8; 256],
        pub non_canon_count: usize,
        pub build_ns: u128,
        pub bytes_total: usize,
    }

    impl ArenaVocab {
        pub fn new(c: &CoreBPE, g: &Tokenizer) -> Self {
            let t0 = Instant::now();
            let mut byte_id = [u32::MAX; 256];
            let mut pair_id = Box::new([u32::MAX; 65536]);
            let mut max_len_by_first = [0u8; 256];
            let mut short_items: Vec<(&[u8], u32, bool)> = Vec::new();
            let mut long_items: Vec<(&[u8], u32, bool)> = Vec::new();
            let mut long_bytes = 0usize;
            let mut non_canon_count = 0usize;

            for (k, &id) in &c.encoder {
                let len = k.len();
                assert!((1..=255).contains(&len));
                if len as u8 > max_len_by_first[k[0] as usize] {
                    max_len_by_first[k[0] as usize] = len as u8;
                }
                let canon = g.bpe.encode_via_backtracking(k).as_slice() == [id];
                if !canon {
                    non_canon_count += 1;
                }
                if len == 1 {
                    assert!(canon, "non-canonical 1-byte token");
                    byte_id[k[0] as usize] = id;
                } else if len == 2 {
                    assert!(canon, "non-canonical 2-byte token");
                    pair_id[((k[0] as usize) << 8) | (k[1] as usize)] = id;
                } else if len <= 8 {
                    short_items.push((k.as_slice(), id, canon));
                } else {
                    long_bytes += len;
                    long_items.push((k.as_slice(), id, canon));
                }
            }
            assert!(byte_id.iter().all(|&x| x != u32::MAX));

            let short_cap = ((short_items.len() * 3) / 2 + 8).next_power_of_two();
            let short_mask = short_cap - 1;
            let mut short_slots = vec![ShortVocabSlot::default(); short_cap];
            for (k, id, canon) in &short_items {
                assert!(*id <= ID_MASK);
                let len = k.len();
                let word = pack_short(k);
                let mut idx = hash_short(word, len) & short_mask;
                while short_slots[idx].meta != 0 {
                    idx = (idx + 1) & short_mask;
                }
                let meta = ((len as u32) << 25) | (if *canon { CANON_BIT } else { 0 }) | *id;
                short_slots[idx] = ShortVocabSlot {
                    word,
                    meta,
                    _pad: 0,
                };
            }

            let long_cap = (long_items.len() * 2 + 8).next_power_of_two();
            let long_mask = long_cap - 1;
            let mut long_arena = Vec::with_capacity(long_bytes);
            let mut long_slots = vec![LongVocabSlot::default(); long_cap];
            for (k, id, canon) in &long_items {
                let offset = u32::try_from(long_arena.len()).unwrap();
                long_arena.extend_from_slice(k);
                let h = FxBuildHasher.hash_one(*k) as u32;
                let mut idx = (h as usize) & long_mask;
                while long_slots[idx].len != 0 {
                    idx = (idx + 1) & long_mask;
                }
                long_slots[idx] = LongVocabSlot {
                    hash32: h,
                    offset,
                    len: k.len() as u16,
                    flags: if *canon { 1 } else { 0 },
                    id: *id,
                };
            }

            let bytes_total = std::mem::size_of_val(&byte_id)
                + std::mem::size_of_val(&*pair_id)
                + short_slots.capacity() * std::mem::size_of::<ShortVocabSlot>()
                + long_arena.capacity()
                + long_slots.capacity() * std::mem::size_of::<LongVocabSlot>()
                + std::mem::size_of_val(&max_len_by_first);
            let build_ns = t0.elapsed().as_nanos();

            let table = Self {
                byte_id,
                pair_id,
                short_slots,
                short_mask,
                long_arena,
                long_slots,
                long_mask,
                max_len_by_first,
                non_canon_count,
                build_ns,
                bytes_total,
            };

            // Exhaustive membership bijection check against CoreBPE.encoder.
            for (k, &id) in &c.encoder {
                assert_eq!(table.get_any(k), Some(id));
            }
            for probe in [
                b"".as_slice(),
                b"___not_a_token___",
                b"123456789",
                b"\xff\xfe\xfd",
                &[0u8; 7],
            ] {
                assert_eq!(table.get_any(probe), c.encoder.get(probe).copied());
            }
            table
        }

        #[inline(always)]
        pub fn get_short_meta(&self, word: u64, len: usize) -> Option<u32> {
            let mut idx = hash_short(word, len) & self.short_mask;
            let len_tag = (len as u32) << 25;
            loop {
                let slot = unsafe { *self.short_slots.get_unchecked(idx) };
                if slot.meta == 0 {
                    return None;
                }
                if slot.word == word && (slot.meta & 0xFE00_0000) == len_tag {
                    return Some(slot.meta);
                }
                idx = (idx + 1) & self.short_mask;
            }
        }

        #[inline(always)]
        pub fn get_long(&self, b: &[u8]) -> Option<u32> {
            let len = b.len();
            if len > unsafe { *self.max_len_by_first.get_unchecked(*b.get_unchecked(0) as usize) }
                as usize
            {
                return None;
            }
            let h = FxBuildHasher.hash_one(b) as u32;
            let mut idx = (h as usize) & self.long_mask;
            loop {
                let slot = unsafe { *self.long_slots.get_unchecked(idx) };
                if slot.len == 0 {
                    return None;
                }
                if slot.hash32 == h && slot.len as usize == len {
                    let off = slot.offset as usize;
                    if unsafe { self.long_arena.get_unchecked(off..off + len) } == b {
                        return Some(slot.id);
                    }
                }
                idx = (idx + 1) & self.long_mask;
            }
        }

        #[inline(always)]
        pub fn get_any(&self, b: &[u8]) -> Option<u32> {
            match b.len() {
                0 => None,
                1 => Some(unsafe { *self.byte_id.get_unchecked(*b.get_unchecked(0) as usize) }),
                2 => {
                    let key = unsafe { ((*b.get_unchecked(0) as usize) << 8) | (*b.get_unchecked(1) as usize) };
                    let v = unsafe { *self.pair_id.get_unchecked(key) };
                    if v != u32::MAX { Some(v) } else { None }
                }
                3..=8 => self.get_short_meta(pack_short(b), b.len()).map(|m| m & ID_MASK),
                _ => self.get_long(b),
            }
        }

        #[inline(always)]
        pub fn get_canonical_le8(&self, b: &[u8]) -> Option<u32> {
            match b.len() {
                1 => Some(unsafe { *self.byte_id.get_unchecked(*b.get_unchecked(0) as usize) }),
                2 => {
                    let key = unsafe { ((*b.get_unchecked(0) as usize) << 8) | (*b.get_unchecked(1) as usize) };
                    let v = unsafe { *self.pair_id.get_unchecked(key) };
                    if v != u32::MAX { Some(v) } else { None }
                }
                3..=8 => {
                    let m = self.get_short_meta(pack_short(b), b.len())?;
                    if (m & CANON_BIT) != 0 {
                        Some(m & ID_MASK)
                    } else {
                        None
                    }
                }
                _ => None,
            }
        }
    }

    #[derive(Clone, Copy)]
    struct FlatSlot<'a> {
        key: &'a [u8],
        start: usize,
        end: usize,
    }

    #[repr(C)]
    #[derive(Clone, Copy, Default)]
    struct ShortMiss {
        word: u64,
        out_start: u32,
        pack: u32, // (len << 16) | count; 0 = empty
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    struct LongMiss<'a> {
        key: &'a [u8],
        out_start: u32,
        out_end: u32,
    }

    impl Default for LongMiss<'_> {
        #[inline(always)]
        fn default() -> Self {
            Self {
                key: &[],
                out_start: 0,
                out_end: 0,
            }
        }
    }

    #[inline(always)]
    fn solve_theorem_3b(vocab: &ArenaVocab, b: &[u8], out: &mut Vec<u32>) {
        let b0 = unsafe { *b.get_unchecked(0) } as usize;
        let b1 = unsafe { *b.get_unchecked(1) } as usize;
        let b2 = unsafe { *b.get_unchecked(2) } as usize;
        let rl = unsafe { *vocab.pair_id.get_unchecked((b0 << 8) | b1) };
        let rr = unsafe { *vocab.pair_id.get_unchecked((b1 << 8) | b2) };
        if (rl & rr) == u32::MAX {
            out.extend_from_slice(&[
                unsafe { *vocab.byte_id.get_unchecked(b0) },
                unsafe { *vocab.byte_id.get_unchecked(b1) },
                unsafe { *vocab.byte_id.get_unchecked(b2) },
            ]);
        } else if rl <= rr {
            out.extend_from_slice(&[rl, unsafe { *vocab.byte_id.get_unchecked(b2) }]);
        } else {
            out.extend_from_slice(&[unsafe { *vocab.byte_id.get_unchecked(b0) }, rr]);
        }
    }

    #[inline(always)]
    fn solve_smooth_miss<const KERNEL: usize>(
        vocab: &ArenaVocab,
        g: &Tokenizer,
        inc: &IncBpeTokenizer,
        b: &[u8],
        out: &mut Vec<u32>,
        fast_ws: &mut FastEagerScratch,
        old_ws: &mut DemandScratch,
        bt_scratch: &mut Vec<u64>,
    ) {
        if KERNEL == 0 {
            inc.research_bytes::<false, false>(b, out, old_ws);
            return;
        }
        if KERNEL >= 2 && (4..=16).contains(&b.len()) {
            let try_spec = if KERNEL == 2 {
                unsafe { *b.get_unchecked(0) } < 0x80
            } else {
                true
            };
            if try_spec {
                if let Some(t1) = g.bpe.next_match(b) {
                    let l1 = g.bpe.token_len(t1);
                    if l1 < b.len() {
                        let rem = unsafe { b.get_unchecked(l1..) };
                        if rem.len() <= 8 {
                            if let Some(t2) = vocab.get_canonical_le8(rem) {
                                if g.bpe.is_valid_token_pair(t1, t2) {
                                    out.push(t1);
                                    out.push(t2);
                                    return;
                                }
                            }
                        }
                        if unsafe { *b.get_unchecked(0) } < 0x80
                            && g.bpe.research_append_seeded_budgeted(
                                b,
                                t1,
                                out,
                                bt_scratch,
                                b.len(),
                            )
                        {
                            return;
                        }
                    }
                }
            }
        }
        inc.research_bytes_fast(b, out, fast_ws);
    }

    /// Unified Q12 / Q123 encoder with configurable Quotient coasting, Kernel mode, and Miss Memo.
    /// KERNEL: 0 = original byte_eager, 1 = K_eager_star, 2 = K_smooth_ascii, 3 = K_smooth_all.
    fn encode_quotient_unified<const COAST: bool, const KERNEL: usize, const MISS_MEMO: bool>(
        fe: &Frontends,
        vocab: &ArenaVocab,
        g: &Tokenizer,
        inc: &IncBpeTokenizer,
        text: &str,
    ) -> Vec<u32> {
        let mut out = Vec::with_capacity(text.len() / 4 + 8);
        let mut fast_ws = FastEagerScratch::default();
        let mut old_ws = DemandScratch::default();
        let mut bt_scratch = Vec::new();
        let use_memo = MISS_MEMO && text.len() >= 4096;
        let mut short_memo = if use_memo {
            vec![ShortMiss::default(); 512]
        } else {
            Vec::new()
        };
        let mut long_memo = if use_memo {
            vec![LongMiss::default(); 512]
        } else {
            Vec::new()
        };

        let mut rest = text;
        while !rest.is_empty() {
            let (piece, tail) = fe.quotient.next_piece::<COAST>(rest);
            rest = tail;
            let b = piece.as_bytes();
            let len = b.len();
            match len {
                1 => {
                    out.push(unsafe { *vocab.byte_id.get_unchecked(*b.get_unchecked(0) as usize) });
                }
                2 => {
                    let key = unsafe {
                        ((*b.get_unchecked(0) as usize) << 8) | (*b.get_unchecked(1) as usize)
                    };
                    let v = unsafe { *vocab.pair_id.get_unchecked(key) };
                    if v != u32::MAX {
                        out.push(v);
                    } else {
                        out.push(unsafe { *vocab.byte_id.get_unchecked(*b.get_unchecked(0) as usize) });
                        out.push(unsafe { *vocab.byte_id.get_unchecked(*b.get_unchecked(1) as usize) });
                    }
                }
                3 => {
                    let word = pack_short(b);
                    if let Some(meta) = vocab.get_short_meta(word, 3) {
                        out.push(meta & ID_MASK);
                    } else {
                        solve_theorem_3b(vocab, b, &mut out);
                    }
                }
                4..=8 => {
                    let word = pack_short(b);
                    if let Some(meta) = vocab.get_short_meta(word, len) {
                        out.push(meta & ID_MASK);
                    } else if use_memo {
                        let slot_idx = hash_short(word, len) & 511;
                        let hit = unsafe { *short_memo.get_unchecked(slot_idx) };
                        let expected_len = (len as u32) << 16;
                        if hit.word == word && (hit.pack & 0xFFFF_0000) == expected_len {
                            let s = hit.out_start as usize;
                            let e = s + ((hit.pack & 0xFFFF) as usize);
                            out.extend_from_within(s..e);
                            continue;
                        }
                        let start = out.len();
                        solve_smooth_miss::<KERNEL>(
                            vocab,
                            g,
                            inc,
                            b,
                            &mut out,
                            &mut fast_ws,
                            &mut old_ws,
                            &mut bt_scratch,
                        );
                        unsafe {
                            *short_memo.get_unchecked_mut(slot_idx) = ShortMiss {
                                word,
                                out_start: start as u32,
                                pack: expected_len | ((out.len() - start) as u32),
                            };
                        }
                    } else {
                        solve_smooth_miss::<KERNEL>(
                            vocab,
                            g,
                            inc,
                            b,
                            &mut out,
                            &mut fast_ws,
                            &mut old_ws,
                            &mut bt_scratch,
                        );
                    }
                }
                _ => {
                    if let Some(id) = vocab.get_long(b) {
                        out.push(id);
                    } else if use_memo && len <= 32 {
                        let slot_idx = (FxBuildHasher.hash_one(b) as usize) & 511;
                        let hit = unsafe { *long_memo.get_unchecked(slot_idx) };
                        if hit.key == b {
                            out.extend_from_within((hit.out_start as usize)..(hit.out_end as usize));
                            continue;
                        }
                        let start = out.len();
                        solve_smooth_miss::<KERNEL>(
                            vocab,
                            g,
                            inc,
                            b,
                            &mut out,
                            &mut fast_ws,
                            &mut old_ws,
                            &mut bt_scratch,
                        );
                        unsafe {
                            *long_memo.get_unchecked_mut(slot_idx) = LongMiss {
                                key: b,
                                out_start: start as u32,
                                out_end: out.len() as u32,
                            };
                        }
                    } else {
                        solve_smooth_miss::<KERNEL>(
                            vocab,
                            g,
                            inc,
                            b,
                            &mut out,
                            &mut fast_ws,
                            &mut old_ws,
                            &mut bt_scratch,
                        );
                    }
                }
            }
        }
        out
    }

    fn encode_dense_a_bt(
        c: &CoreBPE,
        fe: &Frontends,
        g: &Tokenizer,
        text: &str,
    ) -> Vec<u32> {
        let mut out = Vec::with_capacity(text.len() / 4);
        let mut scratch = Vec::new();
        let mut rest = text;
        while !rest.is_empty() {
            let (piece, tail) = fe.dense_a.next_piece(rest);
            rest = tail;
            let b = piece.as_bytes();
            if let Some(&x) = c.encoder.get(b) {
                out.push(x);
            } else {
                g.bpe.research_append_backtrack(b, &mut out, &mut scratch);
            }
        }
        out
    }

    fn encode_frontend_eager<const FRONT: usize>(
        c: &CoreBPE,
        fe: &Frontends,
        inc: &IncBpeTokenizer,
        text: &str,
    ) -> Vec<u32> {
        // FRONT: 0 = DenseA, 1 = Q1_pure, 2 = Q1_coast
        let mut out = Vec::with_capacity(text.len() / 4);
        let mut ws = DemandScratch::default();
        let active = text.len() >= 4096;
        let mut flat = if active {
            vec![
                FlatSlot {
                    key: &[],
                    start: 0,
                    end: 0,
                };
                1024
            ]
        } else {
            Vec::new()
        };
        let mut rest = text;
        while !rest.is_empty() {
            let (piece, tail) = match FRONT {
                0 => fe.dense_a.next_piece(rest),
                1 => fe.quotient.next_piece::<false>(rest),
                _ => fe.quotient.next_piece::<true>(rest),
            };
            rest = tail;
            let b = piece.as_bytes();
            let slot = if active && b.len() <= 32 {
                let i = (FxBuildHasher.hash_one(b) as usize) & 1023;
                let hit = flat[i];
                if hit.key == b {
                    out.extend_from_within(hit.start..hit.end);
                    continue;
                }
                Some(i)
            } else {
                None
            };
            let start = out.len();
            if let Some(&id) = c.encoder.get(b) {
                out.push(id);
            } else {
                inc.research_bytes::<false, false>(b, &mut out, &mut ws);
            }
            if let Some(i) = slot {
                flat[i] = FlatSlot {
                    key: b,
                    start,
                    end: out.len(),
                };
            }
        }
        out
    }

    fn encode_dense_a_eager_nc(
        c: &CoreBPE,
        fe: &Frontends,
        inc: &IncBpeTokenizer,
        text: &str,
    ) -> Vec<u32> {
        let mut out = Vec::with_capacity(text.len() / 4);
        let mut ws = DemandScratch::default();
        let mut rest = text;
        while !rest.is_empty() {
            let (piece, tail) = fe.dense_a.next_piece(rest);
            rest = tail;
            let b = piece.as_bytes();
            if let Some(&id) = c.encoder.get(b) {
                out.push(id);
            } else {
                inc.research_bytes::<false, false>(b, &mut out, &mut ws);
            }
        }
        out
    }

    fn collect_pieces_quotient<const COAST: bool>(q: &QuotientAutomaton, mut text: &str) -> Vec<(usize, usize)> {
        let mut res = Vec::new();
        while !text.is_empty() {
            let (raw_end, pat_idx) = q.raw_usize::<COAST>(text);
            let (piece, tail) = q.next_piece::<COAST>(text);
            assert!(piece.len() > 0 && piece.len() <= raw_end);
            res.push((piece.len(), pat_idx));
            text = tail;
        }
        res
    }

    fn verify_all_invariants(
        c: &CoreBPE,
        g: &Tokenizer,
        inc: &IncBpeTokenizer,
        fe: &Frontends,
        vocab_data: &ArenaVocab,
        vocab: &str,
    ) {
        let mut rng: u64 = 0x9E37_79B9_7F4A_7C15;
        let mut step = || -> usize {
            rng ^= rng << 13;
            rng ^= rng >> 7;
            rng ^= rng << 17;
            rng as usize
        };
        let alphabet = [
            "a", "A", "é", "\u{0301}", "猫", "亚洲", "𠮷", "あ", "\u{200d}", "🦀", "🇯🇵",
            "0", "\r", "\n", " ", "\t", "'s", "'t", "'ll", "/", "ᾈ", "\u{a0}", "\u{4dc0}",
            "HK", "abcdefg", "abcdefgh", "1234567890", "\u{0627}\u{0644}", "，", "。", "\0",
        ];
        let mut named = vec![
            "a猫亚洲AVx".to_owned(),
            "HK".to_owned(),
            "HKa".to_owned(),
            "このバンドの運営会社であるHK".to_owned(),
            " ".repeat(5500),
            "校".repeat(1200),
            "ABc".repeat(6000),
            "hello world abcdefghijklmnop ".repeat(32),
            "\r\n  \r\n   x".to_owned(),
            "\u{4dc0}\u{4dc1}\u{4dc2}".to_owned(),
            "".to_owned(),
        ];
        for _ in 0..2000 {
            let n = step() % 75;
            let s = (0..n)
                .map(|_| alphabet[step() % alphabet.len()])
                .collect::<String>();
            named.push(s);
        }

        let mut raw_checked = 0usize;
        for text in &named {
            // Check exact regex half-match equivalence on every piece split!
            let mut rem = text.as_str();
            while !rem.is_empty() {
                let expected_raw = fe.native_half_raw(rem);
                assert_eq!(fe.dense_a.raw_usize(rem), expected_raw, "{vocab} DenseA {rem:?}");
                assert_eq!(
                    fe.quotient.raw_usize::<false>(rem),
                    expected_raw,
                    "{vocab} Q1_pure {rem:?}"
                );
                assert_eq!(
                    fe.quotient.raw_usize::<true>(rem),
                    expected_raw,
                    "{vocab} Q1_coast {rem:?}"
                );
                let (p_ref, t_ref) = fe.dense_a.next_piece(rem);
                let (p_q0, t_q0) = fe.quotient.next_piece::<false>(rem);
                let (p_q1, t_q1) = fe.quotient.next_piece::<true>(rem);
                assert_eq!(p_q0, p_ref);
                assert_eq!(t_q0, t_ref);
                assert_eq!(p_q1, p_ref);
                assert_eq!(t_q1, t_ref);
                raw_checked += 1;
                rem = t_ref;
            }
            let expected = g.encode(text.as_str());
            assert_eq!(encode_dense_a_bt(c, fe, g, text), expected);
            assert_eq!(encode_frontend_eager::<0>(c, fe, inc, text), expected);
            assert_eq!(encode_frontend_eager::<1>(c, fe, inc, text), expected);
            assert_eq!(encode_frontend_eager::<2>(c, fe, inc, text), expected);
            assert_eq!(encode_quotient_unified::<false, 0, true>(fe, vocab_data, g, inc, text), expected);
            assert_eq!(encode_quotient_unified::<false, 1, true>(fe, vocab_data, g, inc, text), expected);
            assert_eq!(encode_quotient_unified::<false, 2, true>(fe, vocab_data, g, inc, text), expected);
            assert_eq!(encode_quotient_unified::<false, 3, true>(fe, vocab_data, g, inc, text), expected);
            assert_eq!(encode_quotient_unified::<true, 1, true>(fe, vocab_data, g, inc, text), expected);
            assert_eq!(encode_quotient_unified::<true, 2, true>(fe, vocab_data, g, inc, text), expected);
            assert_eq!(encode_quotient_unified::<false, 1, false>(fe, vocab_data, g, inc, text), expected);
            assert_eq!(encode_quotient_unified::<false, 2, false>(fe, vocab_data, g, inc, text), expected);
        }
        println!(
            "Q_VERIFY,{vocab},{},{raw_checked},{}",
            named.len(),
            vocab_data.non_canon_count
        );
    }

    pub fn run_suite(
        vocab: &str,
        root: &Path,
        dir: &Path,
        mut seed: u64,
        rounds: usize,
        suite: &str,
    ) {
        let pat = std::fs::read_to_string(root.join(format!("{vocab}.pattern"))).unwrap();
        let c = core(&root.join("ranks").join(vocab), &pat);
        let g = if vocab == "cl100k_base" {
            bpe_openai::cl100k_base()
        } else {
            bpe_openai::o200k_base()
        };
        let fe = Frontends::from_last_recorded();
        let inc = paper_model(&c);
        let vocab_data = ArenaVocab::new(&c, &g);

        println!(
            "Q_TABLES,{vocab},{},{},{},{},{},{},{},{},{},{}",
            fe.quotient.raw_states,
            fe.quotient.live_states,
            fe.quotient.min_states,
            fe.quotient.num_classes,
            fe.dense_a.table_bytes,
            fe.quotient.table_bytes,
            fe.quotient.build_ns,
            vocab_data.bytes_total,
            vocab_data.build_ns,
            fe.quotient.raw_states - fe.quotient.min_states,
        );

        verify_all_invariants(&c, &g, &inc, &fe, &vocab_data, vocab);

        let mut files: Vec<_> = std::fs::read_dir(dir)
            .unwrap()
            .map(|x| x.unwrap().path())
            .collect();
        files.sort_unstable();

        // Arms:
        // 0: tiktoken, 1: rust_gems, 2: flat_fused, 3: byte_eager,
        // 4: dense_a_bt, 5: dense_a_eager,
        // 6: q1_pure_eager, 7: q1_coast_eager, 8: q12_arena_eager,
        // 9: q123_sentinel, 10: q123_smooth_ascii, 11: q123_smooth_all,
        // 12: q1c_sentinel, 13: q1c_smooth_ascii
        let arm_names = [
            "tiktoken",
            "rust_gems",
            "flat_fused",
            "byte_eager",
            "dense_a_bt",
            "dense_a_eager",
            "q1_pure_eager",
            "q1_coast_eager",
            "q12_arena_eager",
            "q123_sentinel",
            "q123_smooth_ascii",
            "q123_smooth_all",
            "q1c_sentinel",
            "q1c_smooth_ascii",
        ];

        for file in files {
            let name = file.file_name().unwrap().to_str().unwrap();
            let text = std::fs::read_to_string(&file).unwrap();
            let gold = c.encode_ordinary(&text);
            let stock = g.encode(text.as_str());
            assert_eq!(stock, gold, "stock reference mismatch on {vocab} {name}");

            // Check piece partitions against g.split() and exact IDs across ALL 14 cache-on + 4 cache-off arms.
            let stock_pieces: Vec<&str> = g.split(&text).collect();
            let mut rem = text.as_str();
            let mut idx = 0usize;
            while !rem.is_empty() {
                let (pa, ta) = fe.dense_a.next_piece(rem);
                let (pq0, tq0) = fe.quotient.next_piece::<false>(rem);
                let (pq1, tq1) = fe.quotient.next_piece::<true>(rem);
                assert_eq!(pa, stock_pieces[idx]);
                assert_eq!(pq0, stock_pieces[idx]);
                assert_eq!(pq1, stock_pieces[idx]);
                assert_eq!(ta, tq0);
                assert_eq!(tq0, tq1);
                rem = ta;
                idx += 1;
            }
            assert_eq!(idx, stock_pieces.len());
            let _ = collect_pieces_quotient::<false>(&fe.quotient, &text);

            for arm_idx in 0..arm_names.len() {
                let got = run_arm(arm_idx, &c, &g, &inc, &fe, &vocab_data, &text);
                assert_eq!(got, gold, "{vocab} {name} {}", arm_names[arm_idx]);
            }
            assert_eq!(encode_dense_a_eager_nc(&c, &fe, &inc, &text), gold);
            assert_eq!(encode_quotient_unified::<false, 1, false>(&fe, &vocab_data, &g, &inc, &text), gold);
            assert_eq!(encode_quotient_unified::<false, 2, false>(&fe, &vocab_data, &g, &inc, &text), gold);
            assert_eq!(encode_quotient_unified::<true, 2, false>(&fe, &vocab_data, &g, &inc, &text), gold);

            println!(
                "Q_DOC,{suite},{vocab},{name},{},{},{}",
                text.len(),
                stock_pieces.len(),
                gold.len()
            );

            let reps = (140_000 / text.len().max(1)).clamp(4, 48);

            // 1. Main full-output paired timing (cache-on & controls)
            for round in 0..rounds {
                let mut order: Vec<usize> = (0..arm_names.len()).collect();
                for i in (1..order.len()).rev() {
                    seed ^= seed << 13;
                    seed ^= seed >> 7;
                    seed ^= seed << 17;
                    order.swap(i, (seed as usize) % (i + 1));
                }
                for arm_idx in order {
                    let t0 = Instant::now();
                    for _ in 0..reps {
                        black_box(run_arm(arm_idx, &c, &g, &inc, &fe, &vocab_data, black_box(&text)));
                    }
                    let ns = t0.elapsed().as_nanos() / (reps as u128);
                    println!("Q_TIME,{suite},{vocab},{name},{round},{},{ns}", arm_names[arm_idx]);
                }
            }

            // 2. Cache-forced-OFF paired timing
            let nc_names = [
                "nc_dense_a_bt",
                "nc_dense_a_eager",
                "nc_q123_sentinel",
                "nc_q123_smooth_ascii",
                "nc_q1c_smooth_ascii",
            ];
            for round in 0..rounds {
                let mut order: Vec<usize> = (0..nc_names.len()).collect();
                for i in (1..order.len()).rev() {
                    seed ^= seed << 13;
                    seed ^= seed >> 7;
                    seed ^= seed << 17;
                    order.swap(i, (seed as usize) % (i + 1));
                }
                for arm_idx in order {
                    let t0 = Instant::now();
                    for _ in 0..reps {
                        let res = match arm_idx {
                            0 => encode_dense_a_bt(&c, &fe, &g, black_box(&text)),
                            1 => encode_dense_a_eager_nc(&c, &fe, &inc, black_box(&text)),
                            2 => encode_quotient_unified::<false, 1, false>(&fe, &vocab_data, &g, &inc, black_box(&text)),
                            3 => encode_quotient_unified::<false, 2, false>(&fe, &vocab_data, &g, &inc, black_box(&text)),
                            _ => encode_quotient_unified::<true, 2, false>(&fe, &vocab_data, &g, &inc, black_box(&text)),
                        };
                        black_box(res);
                    }
                    let ns = t0.elapsed().as_nanos() / (reps as u128);
                    println!("Q_NC_TIME,{suite},{vocab},{name},{round},{},{ns}", nc_names[arm_idx]);
                }
            }

            // 3. Frontend-only paired timing
            let f_names = ["f_split", "f_half", "f_dense_a", "f_q1_pure", "f_q1_coast"];
            for round in 0..rounds {
                let mut order: Vec<usize> = (0..f_names.len()).collect();
                for i in (1..order.len()).rev() {
                    seed ^= seed << 13;
                    seed ^= seed >> 7;
                    seed ^= seed << 17;
                    order.swap(i, (seed as usize) % (i + 1));
                }
                for arm_idx in order {
                    let t0 = Instant::now();
                    for _ in 0..reps {
                        let s = black_box(text.as_str());
                        match arm_idx {
                            0 => g.split(s).for_each(|p| { black_box(p); }),
                            1 => g.split_half(s).for_each(|p| { black_box(p); }),
                            2 => {
                                let mut r = s;
                                while !r.is_empty() {
                                    let (p, t) = fe.dense_a.next_piece(r);
                                    black_box(p);
                                    r = t;
                                }
                            }
                            3 => {
                                let mut r = s;
                                while !r.is_empty() {
                                    let (p, t) = fe.quotient.next_piece::<false>(r);
                                    black_box(p);
                                    r = t;
                                }
                            }
                            _ => {
                                let mut r = s;
                                while !r.is_empty() {
                                    let (p, t) = fe.quotient.next_piece::<true>(r);
                                    black_box(p);
                                    r = t;
                                }
                            }
                        }
                    }
                    let ns = t0.elapsed().as_nanos() / (reps as u128);
                    println!("Q_FRONT,{suite},{vocab},{name},{round},{},{ns}", f_names[arm_idx]);
                }
            }
        }
    }

    #[inline(never)]
    fn run_arm(
        arm_idx: usize,
        c: &CoreBPE,
        g: &Tokenizer,
        inc: &IncBpeTokenizer,
        fe: &Frontends,
        vocab_data: &ArenaVocab,
        text: &str,
    ) -> Vec<u32> {
        match arm_idx {
            0 => c.encode_ordinary(text),
            1 => g.encode(text),
            2 => super::encode_mode::<8>(c, g, text),
            3 => super::demand_doc::<false, false>(c, g, inc, text).0,
            4 => encode_dense_a_bt(c, fe, g, text),
            5 => encode_frontend_eager::<0>(c, fe, inc, text),
            6 => encode_frontend_eager::<1>(c, fe, inc, text),
            7 => encode_frontend_eager::<2>(c, fe, inc, text),
            8 => encode_quotient_unified::<false, 0, true>(fe, vocab_data, g, inc, text),
            9 => encode_quotient_unified::<false, 1, true>(fe, vocab_data, g, inc, text),
            10 => encode_quotient_unified::<false, 2, true>(fe, vocab_data, g, inc, text),
            11 => encode_quotient_unified::<false, 3, true>(fe, vocab_data, g, inc, text),
            12 => encode_quotient_unified::<true, 1, true>(fe, vocab_data, g, inc, text),
            _ => encode_quotient_unified::<true, 2, true>(fe, vocab_data, g, inc, text),
        }
    }
}
