"""Immutable prefixes for deterministic, file-only replay."""
import hashlib
import json


def encode_line(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def case_identity(case):
    metadata = {"source": case["source"], "config": case["config"]}
    return hashlib.sha256(encode_line(metadata).encode("utf8")).hexdigest()


def read_prefix(path, case):
    with path.open(encoding="utf8") as stream:
        try:
            records = [json.loads(line) for line in stream]
        except ValueError as error:
            raise ValueError("checkpoint contains an incomplete or malformed record") from error
    if not records or not isinstance(records[0], dict) or (
            records[0].get("format"), records[0].get("case")) != (1, case_identity(case)):
        raise ValueError("checkpoint belongs to a different replay configuration")
    if records[0].get("frames") != len(records) - 1:
        raise ValueError("checkpoint record count does not match its header")
    return records[1:]


def replay_prefix(case, events, previous, count=None):
    """Check existing observations and return the newly replayed decisions separately."""
    limit = len(case["frames"]) if count is None else count
    if not 0 < limit <= len(case["frames"]) or len(previous) > limit:
        raise ValueError("checkpoint frame limit is out of range")
    reconstructed = list(events)
    if len(reconstructed) != limit:
        raise ValueError("replay event count differs from frame count")
    for index, (saved, current) in enumerate(zip(previous, reconstructed), 1):
        if encode_line(saved) != encode_line(current):
            raise ValueError(f"checkpoint diverges at frame {index}")
    return reconstructed[len(previous):]


def write_prefix(path, case, events):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        stream.write(encode_line({"format": 1, "case": case_identity(case), "frames": len(events)}) + "\n")
        for event in events:
            stream.write(encode_line(event) + "\n")
