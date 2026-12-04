"""Build pinned tiktoken source as a local N-API addon, without modifying upstream."""
import ast,hashlib,json,sys,urllib.request
from pathlib import Path
root=Path("vendor-tiktoken")
here=Path("integrated_ui")
def replace(path,a,b):
    s=path.read_text()
    if s.count(a)!=1:raise ValueError((str(path),a))
    path.write_text(s.replace(a,b,1))
replace(root/"Cargo.toml","[dependencies]",'''[dependencies]
napi = { version = "=2.16.17", default-features = false, features = ["napi6"] }
napi-derive = "=2.16.13"
base64 = "=0.22.1"
''')
with (root/"Cargo.toml").open("a") as f:f.write('\n[build-dependencies]\nnapi-build = "=2.1.3"\n')
assert not (root/"build.rs").exists()
(root/"build.rs").write_text("fn main(){napi_build::setup();}\n")
with (root/"src/lib.rs").open("a") as f:f.write("\nmod node_snapshot;\n")
(root/"src/node_snapshot.rs").write_text((here/"node_snapshot.rs").read_text())
tree=ast.parse((root/"tiktoken_ext/openai_public.py").read_text())
patterns={}
for node in tree.body:
    if not isinstance(node,ast.FunctionDef):continue
    if node.name=="cl100k_base":
        for d in ast.walk(node):
            if isinstance(d,ast.Dict):
                for k,v in zip(d.keys,d.values):
                    if isinstance(k,ast.Constant) and k.value=="pat_str":
                        patterns[node.name]=ast.literal_eval(v)
    if node.name=="o200k_base":
        for a in node.body:
            if isinstance(a,ast.Assign) and any(isinstance(x,ast.Name) and x.id=="pat_str" for x in a.targets):
                patterns[node.name]="|".join(ast.literal_eval(a.value.args[0]))
assert set(patterns)=={"cl100k_base","o200k_base"}
(here/"patterns.json").write_text(json.dumps(patterns))
for name,sha in {"cl100k_base":"223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
                 "o200k_base":"446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"}.items():
    with urllib.request.urlopen("https://openaipublic.blob.core.windows.net/encodings/"+name+".tiktoken",timeout=60) as r:data=r.read()
    if hashlib.sha256(data).hexdigest()!=sha:raise ValueError(name)
    (here/(name+".tiktoken")).write_bytes(data)
