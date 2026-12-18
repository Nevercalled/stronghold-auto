"""Offline validation of fixed-field templates on the saved 2400×1080 shop captures."""
import csv
from pathlib import Path
from statistics import median
from time import perf_counter

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
# Verified from the native pixel crops of captures listed in samples/frames.csv.
# The archive covers only 1 and 2 in occupied price fields. None marks an empty field.
PRICE_GROUPS = (
    ((15, 16, 45, 46, 47, 48, 49), (1, 2, 2, 2)),
    ((17, 18, 20, 21, 22, 23, 24, 25), (1, 2, 2, None)),
    ((26, 27, 30, 31, 32, 33, 34, 37, 38), (1, None, 2, None)),
    ((53, 54, 56), (1, None, 2, 2)),
    ((39, 41, 42, 43), (1, None, None, None)),
    ((58, 59, 60), (None, 1, None, 2, 2)),
    ((61,), (None, 1, None, None, 2)),
)
PRICES = {index: values for indices, values in PRICE_GROUPS for index in indices}
GOLD_GROUPS = (
    ((15, 16), 6),
    ((17, 18, 20, 21, 22, 23, 24, 25), 4),
    ((26, 27, 30, 31, 32, 33, 34, 37, 38), 2),
    ((39, 41, 42, 43), 0),
    ((45, 46, 47, 48, 49), 7),
    ((53, 54, 56, 58, 59, 60), 5),
    ((61,), 3),
)
GOLD = {index: value for indices, value in GOLD_GROUPS for index in indices}


def feature(image, x, y, width=7, invert=True):
    crop = image.crop(((x-width)*3, (y-5)*3, (x+width)*3, (y+6)*3)).convert("L")
    if invert:
        crop = ImageOps.invert(crop)
    return ImageOps.autocontrast(crop).resize((16, 12), Image.Resampling.BOX).tobytes()


def fields(row, image):
    index = int(row["id"])
    if index in GOLD:
        yield "gold", GOLD[index], feature(image, 758, 264, width=13)
    if row["round"]:
        yield "round", int(row["round"]), feature(image, 322, 16, invert=False)
    prices = PRICES.get(index, ())
    for i, value in enumerate(prices):
        yield "price", value, feature(image, 684 - 81*(len(prices)-1-i), 264)


def predict(sample, templates):
    distances = {}
    for value, ref in templates:
        distance = sum(abs(a-b) for a, b in zip(sample, ref)) / len(sample)
        distances[value] = min(distance, distances.get(value, 256))
    ordered = sorted((distance, value) for value, distance in distances.items())
    if len(ordered) >= 2 and ordered[0][0] <= 8 and ordered[1][0] - ordered[0][0] >= 4:
        return ordered[0][1]
    return None


def benchmark():
    with (ROOT / "samples/frames.csv").open(encoding="utf8", newline="") as manifest:
        rows = list(csv.DictReader(manifest))
    observations = []
    decode_ms = []
    prep_ms = []
    missing = 0
    for row in rows:
        if row["width"] != "2400" or row["page"] not in ("shop", "confirm"):
            continue
        path = ROOT / "captures" / row["file"]
        if not path.is_file():
            missing += 1
            continue
        index = int(row["id"])
        group = 0 if index <= 30 else 1 if index < 58 else 2
        start = perf_counter()
        with Image.open(path) as image:
            image.load()
            loaded = perf_counter()
            observations.extend((group, *field) for field in fields(row, image))
        decode_ms.append((loaded - start) * 1000)
        prep_ms.append((perf_counter() - loaded) * 1000)
    if not observations:
        raise SystemExit("No local shop captures")
    match_ms = []
    counts = {k: dict(correct=0, unknown=0, wrong=0, empty_rejected=0, unseen_label=0)
              for k in ("round", "price", "gold")}
    for group, kind, expected, sample in observations:
        start = perf_counter()
        templates = [(v, ref) for g, k, v, ref in observations
                     if g != group and k == kind and v is not None]
        value = predict(sample, templates)
        if expected is not None and all(v != expected for v, _ in templates):
            counts[kind]["unseen_label"] += 1
        match_ms.append((perf_counter() - start) * 1000)
        if expected is None and value is None:
            counts[kind]["empty_rejected"] += 1
        elif value is None:
            counts[kind]["unknown"] += 1
        elif value == expected:
            counts[kind]["correct"] += 1
        else:
            counts[kind]["wrong"] += 1
    print("frames", len(decode_ms), "missing", missing)
    for kind, results in counts.items():
        print(kind, results)
    for stage, times in (("png_decode", decode_ms), ("field_preparation", prep_ms),
                         ("field_matching", match_ms)):
        print(stage, "median_ms", round(median(times), 3), "max_ms", round(max(times), 3))


if __name__ == "__main__":
    benchmark()
