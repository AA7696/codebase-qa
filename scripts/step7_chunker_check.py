import json
from pathlib import Path

from app.chunker import chunk_repo

chunks, skipped = chunk_repo(Path("data/repos/requests"))
expected = json.loads(Path("data/chunks_v2.json").read_text(encoding="utf-8"))

print("Chunks:", len(chunks), " Skipped files:", skipped)
print("Identical to chunks_v2.json:", chunks == expected)
if chunks != expected:
    new = {(c["file"], c["name"], c["start"]) for c in chunks}
    old = {(c["file"], c["name"], c["start"]) for c in expected}
    print("Only in the new version:", sorted(new - old)[:5])
    print("Only in the old version:", sorted(old - new)[:5])