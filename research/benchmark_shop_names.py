"""Benchmark recognition-only local OCR on the phone shop's annotated text crops."""
import argparse
import csv
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np
from PIL import Image
from rapidocr import ModelType, OCRVersion, RapidOCR

ROOT = Path(__file__).resolve().parents[1]

# Zero-based card slot or detail name. Empty cells are included as negative examples.
CASES = {
    15: {1: "摆渡人", 2: "摆渡人", 3: "拜松"},
    16: {1: "摆渡人", 2: "摆渡人", 3: "确认购买", "detail": "拜松"},
    17: {1: "摆渡人", 2: "摆渡人", 3: ""},
    58: {0: "", 1: "源石溶剂", 2: "", 3: "镜匠", 4: "摆渡人"},
    59: {0: "", 1: "源石溶剂", 2: "", 3: "镜匠", 4: "摆渡人"},
    60: {0: "", 1: "源石溶剂", 2: "", 3: "确认购买", 4: "摆渡人", "detail": "镜匠"},
    61: {0: "", 1: "源石溶剂", 2: "", 3: "", 4: "摆渡人"},
}


def crops(frame, count, positions, *, tight=False):
    for field in positions:
        if field == "detail":
            box = (6, 89, 83, 107)
        else:
            x = 385 + 81 * (field - (count - 4))
            box = (x + 19, 333, x + 69, 344) if tight else (x + 9, 331, x + 69, 347)
        image = frame.crop(tuple(3 * coordinate for coordinate in box)).convert("RGB")
        yield np.ascontiguousarray(np.asarray(image)[:, :, ::-1])


def run(model, version, confidence, *, tight_shop=False):
    engine = RapidOCR(params={
        "Rec.ocr_version": OCRVersion(version),
        "Rec.model_type": ModelType("mobile" if version == "PP-OCRv5" else "small"),
        "Rec.model_path": str(model),
        "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        "EngineConfig.onnxruntime.inter_op_num_threads": 1,
    })
    with (ROOT / "samples/frames.csv").open(encoding="utf8", newline="") as source:
        rows = {int(row["id"]): row for row in csv.DictReader(source)}
    timings, loaded_ms = [], []
    correct = unknown = wrong = empty_ok = 0
    for index, labels in CASES.items():
        row = rows[index]
        start = perf_counter()
        with Image.open(ROOT / "captures" / row["file"]) as frame:
            fields = list(crops(frame, int(row["slots"]), labels,
                                tight=tight_shop and row["page"] == "shop"))
        prepared = perf_counter()
        recognized = engine.recognize_txt(fields)
        elapsed = (perf_counter() - prepared) * 1000
        predictions = list(zip(recognized.txts, recognized.scores, strict=True))
        if len(predictions) != len(labels):
            raise RuntimeError(f"incomplete model output for frame {index}")
        timings.append(elapsed)
        loaded_ms.append((prepared - start) * 1000)
        for (field, expected), (text, score) in zip(labels.items(), predictions, strict=True):
            accepted = text if score >= confidence else ""
            if not expected and not accepted:
                empty_ok += 1
            elif accepted == expected:
                correct += 1
            elif not accepted:
                unknown += 1
            else:
                wrong += 1
            if accepted != expected:
                print(f"frame={index} field={field} expected={expected!r} raw={text!r} "
                      f"score={score:.3f} accepted={accepted!r}")
    print("correct", correct, "unknown", unknown, "wrong", wrong, "empty_rejected", empty_ok)
    print("first_frame_ms", round(timings[0], 1),
          "warm_median_ms", round(median(timings[1:]), 1),
          "warm_max_ms", round(max(timings[1:]), 1),
          "png_and_crop_median_ms", round(median(loaded_ms), 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--version", default="PP-OCRv5", choices=["PP-OCRv5", "PP-OCRv6"])
    parser.add_argument("--confidence", type=float, default=0.8)
    parser.add_argument("--tight-shop", action="store_true", help="compare tighter crops on shop pages")
    args = parser.parse_args()
    run(args.model.resolve(strict=True), args.version, args.confidence, tight_shop=args.tight_shop)
