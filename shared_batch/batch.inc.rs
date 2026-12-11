
mod shared_batch {
    use super::BytePairEncoding;
    use regex_automata::{
        dfa::{dense, Automaton}, meta::Regex, util::primitives::{PatternID, StateID}, Anchored, Input,
    };
    use std::{collections::BTreeSet, hint::black_box, path::Path, time::Instant};

    const WIDTH: usize = 4;
    const CLASSES: [&[u8]; 4] = [
        b"abcdefghijklmnopqrstuvwxyz", b"ABCDEFGHIJKLMNOPQRSTUVWXYZ", b"0123456789", b" \t",
    ];

    #[derive(Clone, Copy)]
    struct Entry {
        end: StateID,
        accept: Option<(usize, PatternID)>,
        self_loop: bool,
    }

    #[derive(Default)]
    struct Work {
        scalar: usize,
        probes: usize,
        blocks: usize,
    }

    struct Matcher {
        dfa: dense::DFA<Vec<u32>>,
        rows: Vec<[Option<Entry>; 4]>,
        shift: u32,
    }

    impl Matcher {
        fn new(patterns: &[&str]) -> Self {
            let dfa = dense::Builder::new().build_many(patterns).unwrap();
            let start = dfa.start_state_forward(&Input::new("").anchored(Anchored::Yes)).unwrap();
            let mut reachable = BTreeSet::from([start]);
            let mut queue = vec![start];
            let mut head = 0;
            while head < queue.len() {
                let state = queue[head];
                head += 1;
                for byte in 0..=255 {
                    let next = dfa.next_state(state, byte);
                    if !dfa.is_dead_state(next) && !dfa.is_quit_state(next) && reachable.insert(next) {
                        queue.push(next);
                    }
                }
            }
            let shift = queue.iter().map(|q| q.as_usize().trailing_zeros()).min().unwrap().min(usize::BITS - 1);
            let mut rows = vec![[None; 4]; (queue.iter().map(|q| q.as_usize()).max().unwrap() >> shift) + 1];
            for state in queue {
                for (class_id, class) in CLASSES.iter().enumerate() {
                    let mut q = state;
                    let mut accept = None;
                    let mut self_loop = true;
                    let mut consumed = 0;
                    for offset in 0..WIDTH {
                        let next = dfa.next_state(q, class[0]);
                        if dfa.is_dead_state(next) || dfa.is_quit_state(next) ||
                            !class[1..].iter().all(|&b| dfa.next_state(q, b) == next) {
                            break;
                        }
                        self_loop &= next == q;
                        q = next;
                        consumed += 1;
                        if dfa.is_match_state(q) {
                            accept = Some((offset, dfa.match_pattern(q, 0)));
                        }
                    }
                    if consumed == WIDTH {
                        rows[state.as_usize() >> shift][class_id] = Some(Entry { end: q, accept, self_loop });
                    }
                }
            }
            Self { dfa, rows, shift }
        }

        #[inline]
        fn raw<const ARM: usize, const COUNT: bool>(&self, text: &str, work: &mut Work)
            -> (usize, PatternID)
        {
            let bytes = text.as_bytes();
            let mut pos = 0;
            let mut accept = None;
            let mut q = self.dfa.start_state_forward(&Input::new(text).anchored(Anchored::Yes)).unwrap();
            while pos < bytes.len() {
                if ARM != 0 {
                    if let Some(block) = bytes.get(pos..pos + WIDTH) {
                        if COUNT { work.probes += 1; }
                        if let Some(class) = byte_class(block[0]) {
                            if let Some(entry) = self.rows[q.as_usize() >> self.shift][class] {
                                if (ARM == 2 || entry.self_loop) &&
                                    block[1..].iter().all(|&b| byte_class(b) == Some(class)) {
                                    if COUNT { work.blocks += 1; }
                                    if let Some((offset, pattern)) = entry.accept {
                                        accept = Some((pos + offset, pattern));
                                    }
                                    q = entry.end;
                                    pos += WIDTH;
                                    continue;
                                }
                            }
                        }
                    }
                }
                if COUNT { work.scalar += 1; }
                q = self.dfa.next_state(q, bytes[pos]);
                if self.dfa.is_match_state(q) { accept = Some((pos, self.dfa.match_pattern(q, 0))); }
                if self.dfa.is_dead_state(q) { return accept.unwrap(); }
                assert!(!self.dfa.is_quit_state(q));
                pos += 1;
            }
            q = self.dfa.next_eoi_state(q);
            if self.dfa.is_match_state(q) { accept = Some((pos, self.dfa.match_pattern(q, 0))); }
            accept.unwrap()
        }
    }

    #[inline]
    fn byte_class(byte: u8) -> Option<usize> {
        match byte {
            b'a'..=b'z' => Some(0),
            b'A'..=b'Z' => Some(1),
            b'0'..=b'9' => Some(2),
            b' ' | b'\t' => Some(3),
            _ => None,
        }
    }

    fn native(regex: &Regex, text: &str) -> (usize, PatternID) {
        let m = regex.search_half(&Input::new(text).anchored(Anchored::Yes)).unwrap();
        (m.offset(), m.pattern())
    }

    fn boundary(rest: &str, (end, rule): (usize, PatternID), lookahead: &[bool]) -> usize {
        if lookahead[rule.as_usize()] {
            end - rest[..end].chars().next_back().unwrap().len_utf8()
        } else { end }
    }

    fn visit<const ARM: usize>(matcher: &Matcher, regex: &Regex, lookahead: &[bool], mut text: &str,
                               mut emit: impl FnMut(&str)) {
        let mut work = Work::default();
        while !text.is_empty() {
            let event = if ARM == 3 { native(regex, text) }
                        else { matcher.raw::<ARM, false>(text, &mut work) };
            let end = boundary(text, event, lookahead);
            emit(&text[..end]);
            text = &text[end..];
        }
    }

    fn encode<const ARM: usize>(matcher: &Matcher, regex: &Regex, lookahead: &[bool],
                                bpe: &BytePairEncoding, text: &str) -> Vec<u32> {
        let mut ids = Vec::with_capacity(text.len() / 4);
        let mut scratch = Vec::new();
        visit::<ARM>(matcher, regex, lookahead, text, |piece| {
            bpe.research_append_backtrack(piece.as_bytes(), &mut ids, &mut scratch);
        });
        ids
    }

    fn verify(m: &Matcher, regex: &Regex, flags: &[bool], mut text: &str) -> [Work; 3] {
        let mut w: [Work; 3] = std::array::from_fn(|_| Work::default());
        while !text.is_empty() {
            let reference = native(regex, text);
            assert_eq!(m.raw::<0, true>(text, &mut w[0]), reference, "{text:?}");
            assert_eq!(m.raw::<1, true>(text, &mut w[1]), reference, "{text:?}");
            assert_eq!(m.raw::<2, true>(text, &mut w[2]), reference, "{text:?}");
            let end = boundary(text, reference, flags);
            assert!(end > 0);
            text = &text[end..];
        }
        w
    }

    fn measure<const ARM: usize>(m: &Matcher, regex: &Regex, flags: &[bool], bpe: &BytePairEncoding,
                                text: &str, reps: usize, full: bool) -> u128 {
        let t = Instant::now();
        for _ in 0..reps {
            if full { black_box(encode::<ARM>(m, regex, flags, bpe, black_box(text))); }
            else { visit::<ARM>(m, regex, flags, black_box(text), |piece| { black_box(piece); }); }
        }
        t.elapsed().as_nanos() / reps as u128
    }

    pub fn run(pats: &[&str], regex: &Regex, flags: &[bool], bpe: &BytePairEncoding, panel: &Path) {
        let start = Instant::now();
        let m = Matcher::new(pats);
        println!("BATCH_TABLE,{},{},{}", m.rows.capacity() * std::mem::size_of_val(&m.rows[0]),
                 m.dfa.memory_usage(), start.elapsed().as_nanos());
        for prefix in ["", "このバンドの運営会社である", " ", "'", "🦀", "\r\n"] {
            for run in ["HK", "HKAA", "HKAAAAAA", "abcdefghijklmnopqrstuvwxyz", "abcdefgh",
                        "123456789", "    ", "\t \t ", "あAAＡ"] {
                for suffix in ["", "a", "!", "'s", "漢", "１", "\r\n"] {
                    verify(&m, regex, flags, &format!("{prefix}{run}{suffix}"));
                }
            }
        }
        let mut files: Vec<_> = std::fs::read_dir(panel).unwrap().map(|f| f.unwrap().path()).collect();
        files.sort();
        let mut seed = std::env::var("BPE_BATCH_SEED").unwrap().parse::<u64>().unwrap();
        for file in files {
            let name = file.file_name().unwrap().to_str().unwrap();
            let text = std::fs::read_to_string(&file).unwrap();
            let w = verify(&m, regex, flags, &text);
            let reference = encode::<3>(&m, regex, flags, bpe, &text);
            assert_eq!(encode::<0>(&m, regex, flags, bpe, &text), reference);
            assert_eq!(encode::<1>(&m, regex, flags, bpe, &text), reference);
            assert_eq!(encode::<2>(&m, regex, flags, bpe, &text), reference);
            for (arm, x) in w.iter().enumerate() {
                assert_eq!(x.scalar + WIDTH * x.blocks, w[0].scalar);
                println!("BATCH_WORK,{name},{arm},{},{},{},{},{}", text.len(), reference.len(),
                         x.scalar, x.probes, x.blocks);
            }
            let reps = (160_000 / text.len().max(1)).clamp(3, 36);
            for full in [false, true] {
                for round in 0..11 {
                    let mut order = [0, 1, 2, 3];
                    for i in (1..order.len()).rev() {
                        seed ^= seed << 13;
                        seed ^= seed >> 7;
                        seed ^= seed << 17;
                        order.swap(i, seed as usize % (i + 1));
                    }
                    for arm in order {
                        let ns = match arm {
                            0 => measure::<0>(&m, regex, flags, bpe, &text, reps, full),
                            1 => measure::<1>(&m, regex, flags, bpe, &text, reps, full),
                            2 => measure::<2>(&m, regex, flags, bpe, &text, reps, full),
                            _ => measure::<3>(&m, regex, flags, bpe, &text, reps, full),
                        };
                        println!("BATCH_TIME,{name},{},{round},{arm},{ns}", full as usize);
                    }
                }
            }
        }
    }
}
