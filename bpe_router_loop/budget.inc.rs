// Attach to the same temporary pinned rust-gems copy as fused.inc.rs.
impl BytePairEncoding {
    /// Returns success and candidate checks spent. On failure truncates the
    /// partial piece, preserving the already committed caller prefix.
    pub fn research_append_budgeted(
        &self, text: &[u8], out: &mut Vec<u32>, scratch: &mut Vec<u64>, limit: usize,
    ) -> (bool, usize) {
        let floor = out.len();
        if limit == 0 && !text.is_empty() { return (false, 0); }
        let mut inline = [u64::MAX; 4];
        let words = (text.len() + 1).div_ceil(64);
        let bits = if words <= inline.len() {
            &mut inline[..words]
        } else {
            scratch.resize(words, u64::MAX);
            scratch.fill(u64::MAX);
            &mut scratch[..]
        };
        let mut pos = 0;
        let mut next = self.next_match(text);
        let mut used = 0;
        while let Some(mut token) = next {
            let last = if out.len() == floor { None } else { out.last().copied() };
            loop {
                if used == limit {
                    out.truncate(floor);
                    return (false, used);
                }
                used += 1;
                let end = pos + self.token_len(token);
                if bits[end / 64] & (1u64 << (end % 64)) != 0
                    && last.is_none_or(|t| self.is_valid_token_pair(t, token))
                {
                    out.push(token);
                    pos = end;
                    next = self.next_match(&text[end..]);
                    break;
                } else if let Some(shorter) = self.next_prefix(token) {
                    token = shorter;
                } else {
                    bits[pos / 64] &= !(1u64 << (pos % 64));
                    if let Some(left) = last {
                        out.pop();
                        pos -= self.token_len(left);
                    }
                    next = last;
                    break;
                }
            }
        }
        debug_assert_eq!(pos, text.len());
        (true, used)
    }
}
