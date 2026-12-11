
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



    use std::collections::BTreeMap;

    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    struct Pair {
        state: StateID,
        consumed: usize,
        accept: Option<(usize, PatternID)>,
    }

    #[derive(Default)]
    struct Workload {
        scalar: usize,
        ascii_blocks: usize,
        fused: usize,
        first_stop: usize,
        counts: BTreeMap<(StateID, u8), usize>,
    }

    fn legal_second(first: u8) -> Option<(u8, u8)> {
        match first {
            0xC2..=0xDF | 0xE1..=0xEC | 0xEE..=0xEF | 0xF1..=0xF3 => Some((0x80, 0xBF)),
            0xE0 => Some((0xA0, 0xBF)),
            0xED => Some((0x80, 0x9F)),
            0xF0 => Some((0x90, 0xBF)),
            0xF4 => Some((0x80, 0x8F)),
            _ => None,
        }
    }

    fn scalar_pair(dfa: &impl Automaton, mut state: StateID, a: u8, b: u8) -> Pair {
        let mut accept = None;
        for (offset, byte) in [a, b].into_iter().enumerate() {
            state = dfa.next_state(state, byte);
            if dfa.is_match_state(state) { accept = Some((offset, dfa.match_pattern(state, 0))); }
            if dfa.is_dead_state(state) || dfa.is_quit_state(state) {
                return Pair { state, consumed: offset + 1, accept };
            }
        }
        Pair { state, consumed: 2, accept }
    }

    struct Row {
        distinct: usize,
        intervals: Vec<(u8, Pair)>,
    }

    fn make_row(dfa: &impl Automaton, state: StateID, first: u8, low: u8, high: u8) -> Row {
        let mut intervals: Vec<(u8, Pair)> = Vec::new();
        let mut unique = Vec::new();
        for byte in low..=high {
            let v = scalar_pair(dfa, state, first, byte);
            if !unique.contains(&v) { unique.push(v); }
            match intervals.last_mut() {
                Some((limit, prior)) if *prior == v => *limit = byte,
                _ => intervals.push((byte, v)),
            }
        }
        Row { distinct: unique.len(), intervals }
    }

    fn observed(
        m: &Matcher, text: &str, work: &mut Workload, rows: &mut BTreeMap<(StateID, u8), Row>,
    ) -> (usize, PatternID) {
        let mut pos = 0;
        let mut accept = None;
        let dfa = &m.dfa;
        let mut q = dfa.start_state_forward(&Input::new(text).anchored(Anchored::Yes)).unwrap();
        let bytes = text.as_bytes();
        while pos < bytes.len() {
            // Replay the existing ASCII block policy before considering the residual path.
            if let Some(block) = bytes.get(pos..pos + WIDTH) {
                if let Some(class) = byte_class(block[0]) {
                    if let Some(entry) = m.rows[q.as_usize() >> m.shift][class] {
                        if block[1..].iter().all(|&b| byte_class(b) == Some(class)) {
                            work.ascii_blocks += 1;
                            if let Some((offset, pattern)) = entry.accept { accept = Some((pos + offset, pattern)); }
                            q = entry.end;
                            pos += WIDTH;
                            continue;
                        }
                    }
                }
            }
            let first = bytes[pos];
            if let (Some((low, high)), Some(&second)) = (legal_second(first), bytes.get(pos + 1)) {
                assert!((low..=high).contains(&second));
                let key = (q, first);
                let row = rows.entry(key).or_insert_with(|| make_row(dfa, q, first, low, high));
                let pair = row.intervals.iter().find(|(upper, _)| second <= *upper).unwrap().1;
                assert_eq!(pair, scalar_pair(dfa, q, first, second));
                *work.counts.entry(key).or_default() += 1;
                work.scalar += pair.consumed;
                work.fused += usize::from(pair.consumed == 2);
                work.first_stop += usize::from(pair.consumed == 1);
                if let Some((offset, pattern)) = pair.accept { accept = Some((pos + offset, pattern)); }
                q = pair.state;
                if dfa.is_dead_state(q) { return accept.unwrap(); }
                assert!(!dfa.is_quit_state(q));
                pos += pair.consumed;
                continue;
            }
            work.scalar += 1;
            q = dfa.next_state(q, first);
            if dfa.is_match_state(q) { accept = Some((pos, dfa.match_pattern(q, 0))); }
            if dfa.is_dead_state(q) { return accept.unwrap(); }
            assert!(!dfa.is_quit_state(q));
            pos += 1;
        }
        q = dfa.next_eoi_state(q);
        if dfa.is_match_state(q) { accept = Some((pos, dfa.match_pattern(q, 0))); }
        accept.unwrap()
    }


    struct PackedRow {
        map: [u8; 64],
        values: Vec<Pair>,
        intervals: Vec<(u8, Pair)>,
    }

    struct Words {
        selectors: Vec<[u16;64]>,
        values: Vec<u32>,
        direct: Vec<[u32;64]>,
    }

    impl Words {
        fn pack(pair: Pair) -> u32 {
            let state = u32::try_from(pair.state.as_usize()).unwrap();
            assert!(state < (1 << 28));
            assert!((1..=2).contains(&pair.consumed));
            let code = pair.accept.map_or(0, |(offset, pattern)| {
                assert!(offset < 2 && pattern.as_usize() < 3);
                1 + 2 * pattern.as_usize() + offset
            });
            (state << 4) | ((code as u32) << 1) | ((pair.consumed - 1) as u32)
        }

        #[inline]
        fn unpack(word: u32) -> Pair {
            let code = (word >> 1) & 7;
            Pair {
                state: StateID::new((word >> 4) as usize).unwrap(),
                consumed: (word & 1) as usize + 1,
                accept: if code == 0 { None } else {
                    let x = (code - 1) as usize;
                    Some((x & 1, PatternID::new(x >> 1).unwrap()))
                },
            }
        }

        fn new(rows: &[PackedRow]) -> Self {
            let mut words = Self {
                selectors: Vec::with_capacity(rows.len()),
                values: Vec::with_capacity(rows.iter().map(|r| r.values.len()).sum()),
                direct: Vec::with_capacity(rows.len()),
            };
            for row in rows {
                let offset = words.values.len();
                words.values.extend(row.values.iter().copied().map(Self::pack));
                let mut selectors = [u16::MAX;64];
                let mut direct = [u32::MAX;64];
                for (i, &code) in row.map.iter().enumerate() {
                    if code == u8::MAX { continue; }
                    selectors[i] = u16::try_from(offset + code as usize).unwrap();
                    assert_ne!(selectors[i], u16::MAX);
                    let packed = words.values[selectors[i] as usize];
                    assert_eq!(Self::unpack(packed), row.values[code as usize]);
                    direct[i] = packed;
                }
                words.selectors.push(selectors);
                words.direct.push(direct);
            }
            words
        }
    }

    struct PairTable {
        groups: Vec<u16>,
        directory: Vec<[u16; 64]>,
        rows: Vec<PackedRow>,
        words: Words,
    }

    impl PairTable {
        fn new(m: &Matcher, train: BTreeMap<(StateID, u8), Row>) -> Self {
            let mut table = Self {
                groups: vec![0; m.rows.len()], directory: Vec::new(), rows: Vec::new(),
                words: Words { selectors: Vec::new(), values: Vec::new(), direct: Vec::new() },
            };
            let mut verified = Vec::new();
            for ((q, lead), row) in train {
                if row.intervals.iter().all(|(_, p)| p.consumed == 1) { continue; }
                table.insert(m, q, lead, row);
                verified.push((q,lead));
            }
            table.words = Words::new(&table.rows);
            for (q, lead) in verified {
                let id = table.lookup(m, q, lead).unwrap();
                let (low, high) = legal_second(lead).unwrap();
                for second in low..=high {
                    let i = (second - 0x80) as usize;
                    let expected = scalar_pair(&m.dfa,q,lead,second);
                    assert_eq!(Words::unpack(table.words.values[table.words.selectors[id][i] as usize]), expected);
                    assert_eq!(Words::unpack(table.words.direct[id][i]), expected);
                }
            }
            table
        }

        fn insert(&mut self, m: &Matcher, q: StateID, lead: u8, row: Row) {
            let (low, high) = legal_second(lead).unwrap();
            let existing = self.rows.iter().position(|old| {
                // The legal lower bound is encoded by an invalid selector prefix.
                let old_low = old.map.iter().position(|&v| v != u8::MAX).unwrap() as u8 + 0x80;
                old_low == low && old.intervals.last().unwrap().0 == high &&
                    old.intervals == row.intervals
            });
            let row_id = existing.unwrap_or_else(|| {
                let (mut map, mut values, mut start) = ([u8::MAX;64], Vec::new(), low);
                for &(end, value) in &row.intervals {
                    let id = values.iter().position(|&p| p == value).unwrap_or_else(|| {
                        values.push(value);
                        values.len() - 1
                    });
                    for byte in start..=end { map[(byte - 0x80) as usize] = id as u8; }
                    start = end + 1;
                }
                self.rows.push(PackedRow { map, values, intervals: row.intervals });
                self.rows.len() - 1
            });
            let slot = &mut self.groups[q.as_usize() >> m.shift];
            if *slot == 0 {
                self.directory.push([0;64]);
                *slot = u16::try_from(self.directory.len()).unwrap();
            }
            self.directory[*slot as usize - 1][(lead - 0xC0) as usize] =
                u16::try_from(row_id + 1).unwrap();
        }

        #[inline]
        fn lookup(&self, m: &Matcher, q: StateID, lead: u8) -> Option<usize> {
            let group = *self.groups.get(q.as_usize() >> m.shift)?;
            if group == 0 { return None; }
            let id = self.directory[group as usize - 1][(lead - 0xC0) as usize];
            if id == 0 { None } else { Some(id as usize - 1) }
        }
    }

    #[inline]
    fn recognized_scalar(m: &Matcher, q: StateID, a: u8, b: u8) -> Pair {
        scalar_pair(&m.dfa, q, a, b)
    }

    type Claims = Vec<(usize, usize, Pair)>;

    #[inline(never)]
    fn time_recognized_scalar(
        m: &Matcher, table: &PairTable, regex: &Regex, flags: &[bool], bpe: &BytePairEncoding,
        text: &str, claims: &mut Claims,
    ) -> Vec<u32> {
        paired_encode::<1,false>(m,table,regex,flags,bpe,text,claims)
    }

    #[inline(never)]
    fn pair_raw<const ARM: usize, const CHECK: bool>(
        m: &Matcher, table: &PairTable, text: &str, base: usize, claims: &mut Claims,
    ) -> (usize, PatternID) {
        let dfa = &m.dfa;
        let bytes = text.as_bytes();
        let mut q = dfa.start_state_forward(&Input::new(text).anchored(Anchored::Yes)).unwrap();
        let mut pos = 0;
        let mut accept = None;
        while pos < bytes.len() {
            if let Some(block) = bytes.get(pos..pos + WIDTH) {
                if let Some(class) = byte_class(block[0]) {
                    if let Some(e) = m.rows[q.as_usize() >> m.shift][class] {
                        if block[1..].iter().all(|&b| byte_class(b) == Some(class)) {
                            if let Some((i, p)) = e.accept { accept = Some((pos + i, p)); }
                            q = e.end;
                            pos += WIDTH;
                            continue;
                        }
                    }
                }
            }
            let first = bytes[pos];
            if ARM != 0 && (0xC2..=0xF4).contains(&first) {
                if let Some(&second) = bytes.get(pos + 1) {
                    if let Some(row) = table.lookup(m, q, first) {
                        {
                            // Input is &str, so a real lead has a legal second byte.
                            let pair = match ARM {
                                1 => recognized_scalar(m, q, first, second),
                                2 => {
                                    let r = &table.rows[row];
                                    r.values[r.map[(second - 0x80) as usize] as usize]
                                }
                                3 => Words::unpack(table.words.values[table.words.selectors[row][(second - 0x80) as usize] as usize]),
                                _ => Words::unpack(table.words.direct[row][(second - 0x80) as usize]),
                            };
                            if CHECK {
                                assert_eq!(pair, scalar_pair(dfa, q, first, second));
                                claims.push((base, pos, pair));
                            }
                            if let Some((i, p)) = pair.accept { accept = Some((pos + i, p)); }
                            q = pair.state;
                            if dfa.is_dead_state(q) { return accept.unwrap(); }
                            assert!(!dfa.is_quit_state(q));
                            pos += pair.consumed;
                            continue;
                        }
                    }
                }
            }
            q = dfa.next_state(q, first);
            if dfa.is_match_state(q) { accept = Some((pos, dfa.match_pattern(q, 0))); }
            if dfa.is_dead_state(q) { return accept.unwrap(); }
            assert!(!dfa.is_quit_state(q));
            pos += 1;
        }
        q = dfa.next_eoi_state(q);
        if dfa.is_match_state(q) { accept = Some((pos, dfa.match_pattern(q, 0))); }
        accept.unwrap()
    }

    fn paired_encode<const ARM: usize, const CHECK: bool>(
        m: &Matcher, table: &PairTable, regex: &Regex, flags: &[bool], bpe: &BytePairEncoding,
        text: &str, claims: &mut Claims,
    ) -> Vec<u32> {
        let mut rest = text;
        let mut ids = Vec::with_capacity(text.len() / 4);
        let mut scratch = Vec::new();
        while !rest.is_empty() {
            let event = pair_raw::<ARM, CHECK>(m, table, rest, text.len() - rest.len(), claims);
            if CHECK { assert_eq!(event, native(regex, rest)); }
            let end = boundary(rest, event, flags);
            assert!(end > 0);
            bpe.research_append_backtrack(&rest.as_bytes()[..end], &mut ids, &mut scratch);
            rest = &rest[end..];
        }
        ids
    }

    pub fn run(pats: &[&str], regex: &Regex, flags: &[bool], bpe: &BytePairEncoding, panel: &Path) {
        let m = Matcher::new(pats);
        let mut rows = BTreeMap::new();
        let train = std::env::var_os("BPE_PAIR_TRAIN").unwrap();
        let build = Instant::now();
        for file in std::fs::read_dir(train).unwrap() {
            let text = std::fs::read_to_string(file.unwrap().path()).unwrap();
            let mut rest = text.as_str();
            let mut work = Workload::default();
            while !rest.is_empty() {
                let r = observed(&m, rest, &mut work, &mut rows);
                assert_eq!(r, native(regex, rest));
                let end = boundary(rest, r, flags);
                assert!(end > 0);
                rest = &rest[end..];
            }
        }
        let train_ns = build.elapsed().as_nanos();
        let keys = rows.len();
        let start = Instant::now();
        let table = PairTable::new(&m, rows);
        let table_ns = start.elapsed().as_nanos();
        let index = table.groups.capacity()*2 + table.directory.capacity()*128;
        let header = table.rows.capacity()*std::mem::size_of::<PackedRow>();
        let outcomes = table.rows.iter().map(|r| r.values.capacity()*std::mem::size_of::<Pair>()).sum::<usize>();
        let intervals = table.rows.iter().map(|r| r.intervals.capacity()*std::mem::size_of::<(u8,Pair)>()).sum::<usize>();
        let active = table.directory.iter().flat_map(|g| g.iter()).filter(|&&x| x != 0).count();
        let indirect = table.words.selectors.capacity()*128 + table.words.values.capacity()*4;
        let direct = table.words.direct.capacity()*256;
        println!("DIRECT_TABLE,{keys},{active},{},{index},{header},{outcomes},{intervals},{indirect},{direct},{train_ns},{table_ns}",table.rows.len());
        let mut files: Vec<_> = std::fs::read_dir(panel).unwrap().map(|f| f.unwrap().path()).collect();
        files.sort();
        let mut seed = std::env::var("BPE_BATCH_SEED").unwrap().parse::<u64>().unwrap();
        let mut holdout_rows = BTreeMap::new();
        for file in files {
            let name = file.file_name().unwrap().to_str().unwrap();
            let text = std::fs::read_to_string(&file).unwrap();
            let mut claims: [Claims; 5] = std::array::from_fn(|_| Vec::new());
            let expected = encode::<3>(&m, regex, flags, bpe, &text);
            for (i, claim) in claims.iter_mut().enumerate() {
                let got = match i {
                    0 => paired_encode::<0,true>(&m,&table,regex,flags,bpe,&text,claim),
                    1 => paired_encode::<1,true>(&m,&table,regex,flags,bpe,&text,claim),
                    2 => paired_encode::<2,true>(&m,&table,regex,flags,bpe,&text,claim),
                    3 => paired_encode::<3,true>(&m,&table,regex,flags,bpe,&text,claim),
                    _ => paired_encode::<4,true>(&m,&table,regex,flags,bpe,&text,claim),
                };
                assert_eq!(got, expected, "{name} arm {i}");
            }
            assert_eq!(claims[1], claims[2]);
            assert_eq!(claims[2], claims[3]);
            assert_eq!(claims[3], claims[4]);
            let mut rest = text.as_str();
            let mut work = Workload::default();
            while !rest.is_empty() {
                let r = observed(&m, rest, &mut work, &mut holdout_rows);
                rest = &rest[boundary(rest, r, flags)..];
            }
            println!("PAIR_DOC,{name},{},{},{},{},{},{},{}", text.len(),expected.len(),work.scalar,
                     work.fused,work.first_stop,claims[2].len(),claims[4].len());
            let reps = (220_000 / text.len().max(1)).clamp(4, 50);
            let mut sink = Vec::new();
            for round in 0..17 {
                let mut arms = [0,1,2,3,4,5];
                for i in (1..arms.len()).rev() {
                    seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17;
                    arms.swap(i, seed as usize % (i+1));
                }
                for arm in arms {
                    let start = Instant::now();
                    for _ in 0..reps {
                        let input = black_box(text.as_str());
                        black_box(match arm {
                            0 => paired_encode::<0,false>(&m,&table,regex,flags,bpe,input,&mut sink),
                            1 => time_recognized_scalar(&m,&table,regex,flags,bpe,input,&mut sink),
                            2 => paired_encode::<2,false>(&m,&table,regex,flags,bpe,input,&mut sink),
                            3 => paired_encode::<3,false>(&m,&table,regex,flags,bpe,input,&mut sink),
                            4 => paired_encode::<4,false>(&m,&table,regex,flags,bpe,input,&mut sink),
                            _ => encode::<3>(&m,regex,flags,bpe,input),
                        });
                    }
                    println!("PAIR_TIME,{name},{round},{arm},{}",start.elapsed().as_nanos()/reps as u128);
                }
            }
        }
    }
}
