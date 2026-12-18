"""Check the annotated sample set locally, without any device or network access."""
import argparse
import csv
import hashlib
from collections import Counter
from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--only", choices=("frames", "external"))
parser.add_argument("--allow-missing-external", action="store_true",
                    help="report uncached external images while still checking all present files")
args = parser.parse_args()
seen = set()
counts = Counter()
for manifest in ([args.only] if args.only else ("frames", "external")):
    with (root / "samples" / f"{manifest}.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if manifest == "external":
                if row["git_blob"] in seen:
                    raise ValueError(f"duplicate blob {row['id']}")
                seen.add(row["git_blob"])
                if row["scope"] == "candidate":
                    counts["unverified"] += 1
                    continue
                path = root / "build/research/external" / row["file"]
                if args.allow_missing_external and not path.exists():
                    counts["missing_external"] += 1
                    continue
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
