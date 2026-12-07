"""Locked new modules; the prior periodic panel is not independent evidence."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"native_competition"))
from prepare import VOCABS, export

MODULES=("difflib.py","tarfile.py","inspect.py","dis.py")

if __name__=="__main__":
    cl,o,where=map(Path,sys.argv[1:])
    where.mkdir(parents=True,exist_ok=True)
    for vocab,source in zip(VOCABS,(cl,o),strict=True):
        export(source,vocab,where,MODULES)
