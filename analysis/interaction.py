"""Development only. Usage: python3 analysis/interaction.py /path/to/artifact.zip ..."""
import csv
import io
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import median
from zipfile import ZipFile

ARMS = ("a1_moore_only", "moore_root3", "a1_utf8_adapt", "adapt_root3",
        "density_a1", "density_root2", "density_root3")
for path in sorted(map(Path, sys.argv[1:])):
    print(path.name, sha256(path.read_bytes()).hexdigest())
    rows = defaultdict(dict)
    with ZipFile(path) as archive:
        for name in archive.namelist():
            if name.endswith("cpu.txt"):
                print(archive.read(name).decode().strip())
            if not name.endswith(".log"):
                continue
            for row in csv.reader(io.StringIO(archive.read(name).decode())):
                if not row or row[0] != "Q_TIME":
                    continue
                _, suite, vocab, doc, rnd, arm, ns = row
                if suite == "calibration" or arm not in ARMS:
                    continue
                record = rows[suite, vocab, doc, int(rnd)]
                assert arm not in record
                record[arm] = int(ns)
    docs = sorted({key[:3] for key in rows})
    assert len(docs) == 264 and len(rows) == len(docs) * 9
    grouped = defaultdict(list)
    for suite, vocab, doc in docs:
        values = []
        for rnd in range(9):
            s0, s3, a0, a3, d0, d2, d3 = (rows[suite, vocab, doc, rnd][a] for a in ARMS)
            values.append((s0-s3, a0-a3, (a0-a3)-(s0-s3), d0-d3, d2-d3, d0, d3))
        group = doc.split("__")[0] if suite == "transfer" else "prior"
        grouped[vocab, group].append(tuple(map(median, zip(*values))))
    print("vocab group n scalar_save adapt_save interaction density_save extra_vs_R2 total_base_us total_R3_us")
    for (vocab, group), records in sorted(grouped.items()):
        columns = list(zip(*records))
        print(vocab, group, len(records), *map(median, columns[:5]),
              *(round(sum(col)/1000, 3) for col in columns[5:]))
