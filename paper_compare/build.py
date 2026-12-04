from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
project = Path(__file__).parent


def replace(path, old, new):
    data = path.read_text()
    if data.count(old) != 1:
        raise ValueError(f"unexpected source in {path}: {old}")
    path.write_text(data.replace(old, new, 1))


replace(root / "Cargo.toml", "[dependencies]", '[dependencies]\nmtc-inc-bpe = { path = "../paper-source" }')
src = root / "src"
shutil.copyfile(project / "paper_kernel.rs", src / "paper_kernel.rs")
py = src / "py.rs"
replace(py, "    m.add_class::<EditIndex>()?;", """    m.add_class::<EditIndex>()?;
    m.add_class::<PaperModel>()?;
    m.add_function(pyo3::wrap_pyfunction!(snapshot_edges, m)?)?;""")
with py.open("a") as out:
    out.write('\ninclude!("paper_kernel.rs");\n')
edit = src / "edit_index.rs"
replace(edit, "    split: bool,", "    paper: Option<PaperState>,\n    split: bool,")
replace(edit, "Ok(Self { cuts:", "Ok(Self { paper: None, cuts:")
replace(edit, "    fn initialize(", """    fn bind_paper(&mut self, model: &PaperModel) {
        self.paper = Some(IncBpeTokenization::new(Arc::clone(&model.model)));
    }

    fn initialize(""")
replace(edit, "let encoded = byte_pair_encode(piece, &enc.encoder);", """let encoded = if let Some(state) = self.paper.as_mut() {
                    let mut result = Vec::new();
                    paper_piece(state, piece, &mut result);
                    result
                } else { byte_pair_encode(piece, &enc.encoder) };""")
replace(edit, "        } else {\n            ids.extend(byte_pair_encode(piece, &enc.encoder));", """        } else if let Some(state) = self.paper.as_mut() {
            paper_piece(state, piece, ids);
        } else {
            ids.extend(byte_pair_encode(piece, &enc.encoder));""")
