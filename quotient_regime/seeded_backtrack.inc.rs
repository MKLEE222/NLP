// Appended to pinned rust-gems crates/bpe/src/byte_pair_encoding.rs alongside fused.inc.rs.

impl BytePairEncoding {
    #[inline(always)]
    pub fn research_next_match(&self, text: &[u8]) -> Option<u32> {
        self.next_match(text)
    }

    #[inline(always)]
    pub fn research_is_valid_token_pair(&self, token1: u32, token2: u32) -> bool {
        self.is_valid_token_pair(token1, token2)
    }

    /// Seeded L-bounded backtracking that reuses already-computed `first_token` at byte 0.
    /// On budget exhaustion, truncates `out` back to initial length and returns `false`.
    #[inline]
    pub fn research_append_seeded_budgeted(
        &self,
        text: &[u8],
        first_token: u32,
        out: &mut Vec<u32>,
        scratch: &mut Vec<u64>,
        limit: usize,
    ) -> bool {
        let floor = out.len();
        let mut inline = [u64::MAX; 2];
        let words = (text.len() + 1).div_ceil(64);
        let bits = if words <= inline.len() {
            &mut inline[..words]
        } else {
            scratch.resize(words, u64::MAX);
            scratch.fill(u64::MAX);
            &mut scratch[..]
        };
        let mut pos = 0usize;
        let mut next = Some(first_token);
        let mut used = 0usize;
        while let Some(mut token) = next {
            let last = if out.len() == floor {
                None
            } else {
                out.last().copied()
            };
            loop {
                if used == limit {
                    out.truncate(floor);
                    return false;
                }
                used += 1;
                let end = pos + self.token_len(token);
                if (bits[end / 64] & (1u64 << (end % 64))) != 0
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
        true
    }
}
