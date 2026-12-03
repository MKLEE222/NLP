from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
source = root / "src/py.rs"
text = source.read_text()
anchor = "    m.add_class::<EditIndex>()?;"
assert text.count(anchor) == 1
source.write_text(text.replace(anchor,anchor+"\n    m.add_class::<CursorIndex>()?;")
                  + '\ninclude!("cursor.rs");\n')
shutil.copyfile(Path(__file__).with_name("cursor.rs"), root / "src/cursor.rs")
