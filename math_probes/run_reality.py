"""Reproduce the historical reality audit with its original source files.
The archive remains immutable. Run results are written to scratch and exported.
"""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from run_suite import VOCABS

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent/"math-output"/"reality"
PIN="79dc2c0533685b893616c78160b5d9e40876e724"
PAT_HASH="954392738e60d0fb6dca1dad80872efc47c8e2733babecbbf0a23970ed66c2cb"

def checked(url,sha):
    with urllib.request.urlopen(url,timeout=60) as response:
        data=response.read()
    if hashlib.sha256(data).hexdigest()!=sha:
        raise ValueError("source hash mismatch: "+url)
    return data

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    for license in ("GPL-3","Apache-2.0","CC0-1.0"):
        if not (Path("/usr/share/common-licenses")/license).is_file():
            raise FileNotFoundError("Historical public corpus missing: "+license)
    with tempfile.TemporaryDirectory(prefix="bpe-reality-") as d:
        root=Path(d)
        with tarfile.open(ROOT/"historical"/"reality_supplement.tar.xz","r:xz") as archive:
            archive.extractall(root,filter="data")
        src=root/"bpe_math"
        for name in ("fringe_lab.py","interval_lab.py","cut_projection.py","structure_lab.py"):
            shutil.copy2(ROOT/"src"/name,src/name)
        for old in src.glob("*.json"):
            old.unlink()
        pattern=checked("https://raw.githubusercontent.com/openai/tiktoken/"+PIN+"/tiktoken_ext/openai_public.py",PAT_HASH)
        with zipfile.ZipFile(root/"tiktoken-main.zip","w") as z:
            z.writestr("tiktoken-main/tiktoken_ext/openai_public.py",pattern)
        paths=[]
        for name,sha in VOCABS.items():
            p=root/(name+".tiktoken")
            p.write_bytes(checked("https://openaipublic.blob.core.windows.net/encodings/"+p.name,sha))
            paths.append(str(p))
        try:
            for script in ("reality_audit.py","reality_execution.py"):
                subprocess.run([sys.executable,"-u",str(src/script),*paths],cwd=root,check=True)
        finally:
            for p in src.glob("*.json"):
                shutil.copy2(p,OUT/p.name)

if __name__=="__main__":
    main()
