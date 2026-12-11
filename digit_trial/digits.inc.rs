/// Specialized for the two pinned patterns with the numeric rule N{1,3}.
#[inline]
pub fn research_digit_endpoint(text: &str) -> Option<usize> {
    let bytes = text.as_bytes();
    if !bytes.first()?.is_ascii_digit() {
        return None;
    }
    for offset in 1..3 {
        match bytes.get(offset) {
            Some(value) if value.is_ascii_digit() => {}
            Some(value) if !value.is_ascii() => return None,
            _ => return Some(offset),
        }
    }
    Some(3)
}

impl Tokenizer {
    /// Pinned cl100k/o200k benchmark only.
    pub fn research_split_digits<'a>(&'a self, text: &'a str) -> impl Iterator<Item = &'a str> {
        self.pre.as_ref().unwrap().split_digits::<true>(text)
    }
}

