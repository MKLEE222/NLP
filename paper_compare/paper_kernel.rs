// Included in the pinned tiktoken Python extension. Only ordinary tokens.
use mtc_inc_bpe::{Dictionary, IncBpeTokenization, IncBpeTokenizer, NormalizedDict, Vocab};
use std::sync::Arc;

type PaperState = IncBpeTokenization<Arc<IncBpeTokenizer>>;

#[pyclass]
struct PaperModel {
    model: Arc<IncBpeTokenizer>,
}

#[pymethods]
impl PaperModel {
    #[new]
    fn new(enc: &CoreBPE) -> PyResult<Self> {
        let err = |s: String| exceptions::PyValueError::new_err(s);
        let mut tokens = vec![Vec::new(); enc.encoder.len()];
        for (bytes, &id) in &enc.encoder {
            let slot = tokens.get_mut(id as usize).ok_or_else(|| err("non-dense ranks".into()))?;
            slot.clone_from(bytes);
        }
        let mut rules = Vec::new();
        for (rank, token) in tokens.iter().enumerate() {
            for k in 1..token.len() {
                let (left, right) = token.split_at(k);
                if let (Some(&a), Some(&b)) = (enc.encoder.get(left), enc.encoder.get(right)) {
                    if (a as usize) < rank && (b as usize) < rank { rules.push((a, b)); }
                }
            }
        }
        let vocab = Vocab::new(tokens).map_err(|e| err(e.to_string()))?;
        let dict = Dictionary::new_from_id_pair(vocab, rules).map_err(|e| err(e.to_string()))?;
        let normalized = NormalizedDict::new_in_bytes(dict).map_err(|e| err(e.to_string()))?;
        Ok(Self { model: Arc::new(IncBpeTokenizer::new(normalized)) })
    }
}

fn paper_piece(state: &mut PaperState, piece: &[u8], ids: &mut Vec<Rank>) {
    state.reset();
    state.reserve(piece.len());
    for &byte in piece {
        let id = state.tokenizer().find_by_byte_unchecked(byte);
        state.feed(id);
    }
    let start = ids.len();
    ids.extend(state.current_token_chain().token_ids().map(|t| t.inner()));
    ids[start..].reverse();
}

#[pyfunction]
fn snapshot_edges(before: &str, after: &str) -> (usize, usize) {
    let a = before.as_bytes();
    let b = after.as_bytes();
    let mut common = a.iter().zip(b).take_while(|(x, y)| x == y).count();
    while !before.is_char_boundary(common) || !after.is_char_boundary(common) { common -= 1; }
    let mut suffix = a[common..].iter().rev().zip(b[common..].iter().rev())
        .take_while(|(x, y)| x == y).count();
    while !before.is_char_boundary(a.len()-suffix) || !after.is_char_boundary(b.len()-suffix) { suffix -= 1; }
    (before[..common].chars().count(), before[a.len()-suffix..].chars().count())
}
