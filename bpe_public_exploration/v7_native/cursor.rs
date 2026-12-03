// Document endpoints are implicit. Points to the right of the last edit are
// stored in reverse order, measured from the end in both coordinate systems.
#[pyclass]
struct CursorIndex {
    encoder: EditIndex,
    left: Vec<(usize,usize)>,
    right: Vec<(usize,usize)>,
    total: (usize,usize),
    local_stride: usize,
}

impl CursorIndex {
    fn from_end(&self, point: (usize,usize)) -> (usize,usize) {
        (self.total.0-point.0,self.total.1-point.1)
    }
    fn edges(&self, keep: usize) -> ((usize,usize),(usize,usize)) {
        let left = self.left.last().copied().unwrap_or((0,0));
        let right = if keep == 0 { self.total } else { self.from_end(self.right[keep-1]) };
        (left,right)
    }
}

#[pymethods]
impl CursorIndex {
    #[new]
    fn new(dense_at_edit: bool) -> PyResult<Self> {
        Ok(Self { encoder: EditIndex::new(false,64,true)?, left: Vec::new(),
            right: Vec::new(), total: (0,0), local_stride: if dense_at_edit {1} else {64} })
    }
    fn initialize(&mut self, enc: &CoreBPE, text: &str) -> Vec<Rank> {
        self.encoder.stride = 64;
        let (ids,points) = self.encoder.encode(enc,text);
        self.total = *points.last().unwrap();
        self.left.clear();
        self.right = points[1..points.len()-1].iter().rev().map(|p| self.from_end(*p)).collect();
        self.encoder.stride = self.local_stride;
        ids
    }
    fn span(&mut self, p:usize, q:usize) -> PyResult<(usize,usize,usize,usize,usize,usize)> {
        if p > q || q > self.total.0 { return Err(exceptions::PyValueError::new_err("edit bounds")); }
        while self.left.last().is_some_and(|x| x.0>=p) {
            let x = self.left.pop().unwrap();
            let from_end = self.from_end(x);
            self.right.push(from_end);
        }
        while self.right.last().is_some_and(|x| self.total.0-x.0<p) {
            let x = self.right.pop().unwrap();
            let abs = self.from_end(x);
            self.left.push(abs);
        }
        let inside = self.right.iter().rev().take_while(|x| self.total.0-x.0<=q).count();
        let keep = self.right.len()-inside;
        let ((a,t),(b,u)) = self.edges(keep);
        Ok((self.left.len(),keep,a,b,t,u))
    }
    fn replace_window(&mut self, enc: &CoreBPE, left_count: usize, keep:usize, text:&str) -> PyResult<Vec<Rank>> {
        if left_count != self.left.len() || keep>self.right.len() {
            return Err(exceptions::PyValueError::new_err("invalid edit span"));
        }
        let ((a,t),(b,u)) = self.edges(keep);
        let (ids,points) = self.encoder.encode(enc,text);
        let (chars,tokens) = *points.last().unwrap();
        self.right.truncate(keep);
        self.left.extend(points[1..points.len()-1].iter().map(|&(x,y)| (a+x,t+y)));
        self.total = (self.total.0-(b-a)+chars,self.total.1-(u-t)+tokens);
        Ok(ids)
    }
}
