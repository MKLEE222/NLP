// Included in tiktoken 0.12.0's src/py.rs by the pinned benchmark build.
#[pyclass]
struct EditIndex {
    // Coordinates match the caller's Python str edits and its flat token list.
    cuts: Vec<(usize, usize)>,
    long_pieces: HashMap<Vec<u8>, Vec<Rank>>,
    cache: bool,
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
    fn commit_points(&mut self, i: usize, j: usize, local: Vec<(usize,usize)>) {
        let (a,t) = self.cuts[i];
        let (b,u) = self.cuts[j];
        let (nc,nt) = *local.last().unwrap();
        for (x,y) in &mut self.cuts[j+1..] {
            *x = (*x-b) + a + nc;
            *y = (*y-u) + t + nt;
        }
        self.cuts.splice(i..=j, local.into_iter().map(|(x,y)| (a+x,t+y)));
    }

    // Rebuild the preexisting stride-spaced index exactly; guards are UTF-8
    // boundaries and token boundaries for the two pinned ordinary encoders.
    fn points_from_ids(&self, enc: &CoreBPE, text: &str, ids: &[Rank])
        -> PyResult<Vec<(usize,usize)>> {
        let mut points = vec![(0,0)];
        let (mut token, mut byte, mut chars) = (0,0,0);
        let mut next = self.stride;
        for (target,_) in text.char_indices() {
            if chars >= next && guard(text.as_bytes(), target) {
                while byte < target {
                    let id = ids.get(token).ok_or_else(|| exceptions::PyValueError::new_err("missing token"))?;
                    byte += enc.decoder[id].len();
                    token += 1;
                }
                if byte != target {
                    return Err(exceptions::PyValueError::new_err("guard inside token"));
                }
                points.push((chars,token));
                next = chars + self.stride;
            }
            chars += 1;
        }
        points.push((chars,ids.len()));
        Ok(points)
    }

    fn piece(&mut self, enc: &CoreBPE, piece: &[u8], ids: &mut Vec<Rank>) {
        if let Some(id) = enc.encoder.get(piece) {
            ids.push(*id);
        } else if self.cache && (64..=16384).contains(&piece.len()) {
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
    #[pyo3(signature=(split,stride,cache=true))]
    fn new(split: bool, stride: usize, cache: bool) -> PyResult<Self> {
        if stride == 0 {
            return Err(exceptions::PyValueError::new_err("zero checkpoint spacing"));
        }
        Ok(Self { cuts: Vec::new(), long_pieces: HashMap::default(), split, stride, cache })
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
        let (ids, local) = self.encode(enc, text);
        self.commit_points(i,j,local);
        Ok(ids)
    }

    fn full_ids(&mut self, enc: &CoreBPE, text: &str) -> Vec<Rank> {
        let mut ids = Vec::new();
        self.block(enc, text, &mut ids);
        ids
    }

    #[allow(clippy::too_many_arguments)]
    fn certified_window(&mut self, enc: &CoreBPE, i: usize, j: usize, text: &str,
                        left: &str, right: &str, old: &Bound<'_,PyList>)
        -> PyResult<(Vec<Rank>,usize)> {
        if i >= j || j >= self.cuts.len() || !text.starts_with(left) ||
                !text.ends_with(right) || left.len() + right.len() > text.len() {
            return Err(exceptions::PyValueError::new_err("invalid window"));
        }
        // A guard entirely inside each unchanged flank survives the edit.
        let prefix = (1..left.len()).rev().find(|&k| guard(left.as_bytes(), k)).unwrap_or(0);
        let tail = (1..right.len()).find(|&k| guard(right.as_bytes(), k))
                                   .map_or(0, |k| right.len()-k);
        if prefix == 0 && tail == 0 {
            let (ids, points) = self.encode(enc, text);
            self.commit_points(i,j,points);
            return Ok((ids,text.len()));
        }
        let (mut front, mut back) = (self.cuts[i].1,self.cuts[j].1);
        if back > old.len() { return Err(exceptions::PyValueError::new_err("missing old IDs")); }
        let mut ids = Vec::new();
        let mut consumed = 0;
        while consumed < prefix && front < back {
            let id: Rank = old.get_item(front)?.extract()?;
            consumed += enc.decoder.get(&id).ok_or_else(|| exceptions::PyValueError::new_err("unknown ID"))?.len();
            ids.push(id);
            front += 1;
        }
        if consumed != prefix { return Err(exceptions::PyValueError::new_err("left guard inside token")); }
        let stop = text.len()-tail;
        self.block(enc, &text[prefix..stop], &mut ids);
        let start_tail = ids.len();
        consumed = 0;
        while consumed < tail && front < back {
            back -= 1;
            let id: Rank = old.get_item(back)?.extract()?;
            consumed += enc.decoder.get(&id).ok_or_else(|| exceptions::PyValueError::new_err("unknown ID"))?.len();
            ids.push(id);
        }
        if consumed != tail { return Err(exceptions::PyValueError::new_err("right guard inside token")); }
        ids[start_tail..].reverse();
        let points = self.points_from_ids(enc,text,&ids)?;
        self.commit_points(i,j,points);
        Ok((ids,stop-prefix))
    }

    fn reindex_oracle(&mut self, enc: &CoreBPE, i: usize, j: usize, outer: &str, ids: Vec<Rank>) -> PyResult<()> {
        let points = self.points_from_ids(enc, outer, &ids)?;
        self.commit_points(i,j,points);
        Ok(())
    }

    // Untimed only: mirror piece() cache admission/eviction starting at its actual pre-edit state.
    fn profile_window(&self, enc: &CoreBPE, text: &str) -> (usize,usize,usize) {
        let mut keys: std::collections::HashSet<Vec<u8>> = self.long_pieces.keys().cloned().collect();
        let (mut max_len, mut hits, mut misses) = (0,0,0);
        for m in enc._get_tl_regex().find_iter(text) {
            let m=m.unwrap(); let b=m.as_str().as_bytes(); max_len=max_len.max(b.len());
            if (64..=16384).contains(&b.len()) && !enc.encoder.contains_key(b) {
                if keys.contains(b) { hits+=1; } else {
                    misses+=1; if keys.len()>=128 { keys.clear(); } keys.insert(b.to_vec());
                }
            }
        }
        (max_len,hits,misses)
    }

    fn checkpoints(&self) -> Vec<(usize, usize)> { self.cuts.clone() }
}
