
// Exact comparator at a drain point, omitting allocator capacity and tokenizer
// pointer (both histories are driven by the very same pinned dictionary).
impl<T> EagerBpeTokenization<T> {
    pub fn research_same_drained_state(&self, b: &Self) -> bool {
        self.ac_state == b.ac_state && self.frontier == b.frontier
            && self.num_frontier_bytes == b.num_frontier_bytes && self.num_roots == b.num_roots
            && self.nodes.len() == b.nodes.len()
            && self.nodes.iter().zip(b.nodes.iter()).all(|(a,b)|
                (a.forest_id,a.token_id,a.skip_len,a.num_alive_children,a.feed_len)
                == (b.forest_id,b.token_id,b.skip_len,b.num_alive_children,b.feed_len))
    }
}
