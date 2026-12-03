// Included in tiktoken 0.12.0's src/py.rs by the pinned benchmark build.
#[pyclass]
struct EditIndex {
    // Coordinates match the caller's Python str edits and its flat token list.
    cuts: Vec<(usize, usize)>,
    long_pieces: HashMap<Vec<u8>, Vec<Rank>>,
    split: bool,
    stride: usize,
}

fn guard(bytes: &[u8], end: usize) -> bool {
    if end == 0 || end >= bytes.len() { return false; }
    let a = bytes[end - 1];
    let b = bytes[end];
    (a.is_ascii_alphanumeric() && matches!(b, b' ' | b'\t' | b'\r' | b'\n')) ||
        (a.is_ascii_alphabetic() && b.is_ascii_digit()) ||
        (a.is_ascii_digit() && b.is_ascii_alphabetic())
}

impl EditIndex {
    fn piece(&mut self, enc: &CoreBPE, piece: &[u8], ids: &mut Vec<Rank>) {
        if let Some(id) = enc.encoder.get(piece) {
            ids.push(*id);
        } else if (64..=16384).contains(&piece.len()) {
            // Both arms get the same bounded cache for long unbroken strings.
            if let Some(found) = self.long_pieces.get(piece) {
                ids.extend_from_slice(found);
            } else {
                let encoded = byte_pair_encode(piece, &enc.encoder);
                ids.extend_from_slice(&encoded);
                if self.long_pieces.len() >= 128 { self.long_pieces.clear(); }
                self.long_pieces.insert(piece.to_vec(), encoded);
            }
        } else {
            ids.extend(byte_pair_encode(piece, &enc.encoder));
        }
    }

    fn block(&mut self, enc: &CoreBPE, text: &str, ids: &mut Vec<Rank>) {
        for m in enc._get_tl_regex().find_iter(text) {
            self.piece(enc, m.unwrap().as_str().as_bytes(), ids);
        }
    }

    fn encode(&mut self, enc: &CoreBPE, text: &str) -> (Vec<Rank>, Vec<(usize, usize)>) {
        let mut ids = Vec::new();
        let mut points = vec![(0, 0)];
        let mut offset = 0;
        let mut next = self.stride;
        if self.split {
            let mut start = 0;
            for (byte, _) in text.char_indices() {
                if offset >= next && guard(text.as_bytes(), byte) {
                    self.block(enc, &text[start..byte], &mut ids);
                    points.push((offset, ids.len()));
                    next = offset + self.stride;
                    start = byte;
                }
                offset += 1;
            }
            self.block(enc, &text[start..], &mut ids);
        } else {
            for m in enc._get_tl_regex().find_iter(text) {
                let m = m.unwrap();
                self.piece(enc, m.as_str().as_bytes(), &mut ids);
                offset += m.as_str().chars().count();
                if offset >= next && guard(text.as_bytes(), m.end()) {
                    points.push((offset, ids.len()));
                    next = offset + self.stride;
                }
            }
        }
        points.push((offset, ids.len()));
        (ids, points)
    }
}

#[pymethods]
impl EditIndex {
    #[new]
    fn new(split: bool, stride: usize) -> PyResult<Self> {
        if stride == 0 {
            return Err(exceptions::PyValueError::new_err("zero checkpoint spacing"));
        }
        Ok(Self { cuts: Vec::new(), long_pieces: HashMap::default(), split, stride })
    }

    fn initialize(&mut self, enc: &CoreBPE, text: &str) -> Vec<Rank> {
        let (ids, points) = self.encode(enc, text);
        self.cuts = points;
        ids
    }

    fn span(&self, p: usize, q: usize) -> PyResult<(usize, usize, usize, usize, usize, usize)> {
        let end = self.cuts.last().ok_or_else(|| exceptions::PyValueError::new_err("empty index"))?.0;
        if p > q || q > end { return Err(exceptions::PyValueError::new_err("edit bounds")); }
        let i = self.cuts.partition_point(|&(x,_)| x < p).saturating_sub(1);
        let j = self.cuts.partition_point(|&(x,_)| x <= q).min(self.cuts.len()-1);
        let (a, t) = self.cuts[i];
        let (b, u) = self.cuts[j];
        Ok((i,j,a,b,t,u))
    }

    fn replace_window(&mut self, enc: &CoreBPE, i: usize, j: usize, text: &str) -> PyResult<Vec<Rank>> {
        if i >= j || j >= self.cuts.len() {
            return Err(exceptions::PyValueError::new_err("invalid checkpoint interval"));
        }
        let (a,t) = self.cuts[i];
        let (b,u) = self.cuts[j];
        let (ids, local) = self.encode(enc, text);
        let (nc, nt) = *local.last().unwrap();
        for (x,y) in &mut self.cuts[j+1..] {
            *x = (*x-b) + a + nc;
            *y = (*y-u) + t + nt;
        }
        self.cuts.splice(i..=j, local.into_iter().map(|(x,y)| (a+x,t+y)));
        Ok(ids)
    }

    fn checkpoints(&self) -> Vec<(usize, usize)> { self.cuts.clone() }
}
