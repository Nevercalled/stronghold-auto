"""Check the annotated sample set locally, without any device or network access."""
import csv
import hashlib
from collections import Counter
from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parent.parent
seen = set()
counts = Counter()
for manifest in ("frames", "external"):
    with (root / "samples" / f"{manifest}.csv").open() as f:
        for row in csv.DictReader(f):
            if manifest == "external":
                if row["git_blob"] in seen:
                    raise ValueError(f"duplicate blob {row['id']}")
                seen.add(row["git_blob"])
                if row["scope"] == "candidate":
                    counts["unverified"] += 1
                    continue
                path = root / "build/research/external" / row["file"]
                raw = path.read_bytes()
                actual = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
                expected = row["git_blob"]
                if len(raw) != int(row["bytes"]):
                    raise ValueError(f"wrong size {path}")
                counts[row["scope"]] += 1
            else:
                path = root / "captures" / row["file"]
                actual = hashlib.sha256(path.read_bytes()).hexdigest()
                expected = row["sha256"]
                counts["local"] += 1
            if actual != expected:
                raise ValueError(f"hash mismatch {path}")
            with Image.open(path) as image:
                if image.size != (int(row["width"]), int(row["height"])):
                    raise ValueError(f"wrong dimensions {path}")
                image.load()
print(dict(counts))
