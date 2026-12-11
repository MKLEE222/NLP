from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

source, dest, receipt = map(Path, sys.argv[1:])
dest.mkdir(parents=True, exist_ok=True)
works = ("austen-emma", "bible-kjv", "bryant-stories", "burgess-busterbrown",
         "carroll-alice", "chesterton-ball", "edgeworth-parents", "melville-moby_dick")
rows = []
with ZipFile(source) as archive:
    for work in works:
        data = archive.read(f"gutenberg/{work}.txt")
        assert len(data) >= 20_000, work
        try:
            data.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            encoding = "latin-1"
        previous_end = 0
        for index in (1,2):
            start = data.index(b"\n", len(data)*index//3)+1
            end = data.index(b"\n", start+4095)+1
            assert previous_end < start < end <= len(data)
            previous_end = end
            raw = data[start:end]
            contents = raw.decode(encoding).encode("utf-8")
            name = f"{work}__{index}"
            (dest / name).write_bytes(contents)
            rows.append(dict(name=name, encoding=encoding, start=start, end=end,
                             member_sha256=sha256(data).hexdigest(), sha256=sha256(contents).hexdigest()))
receipt.write_text(json.dumps(dict(archive_sha256=sha256(source.read_bytes()).hexdigest(), windows=rows), indent=2)+"\n")
