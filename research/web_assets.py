"""Cache versioned reference images for the private Web preview."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from io import BytesIO
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "build/research"
CACHE = ROOT / "build/previews/reference-assets"
REPO = "bingyunhe/hongxue-stronghold-companion"
REVISION = "098c9014ba47fff7c64730c5b5534c6e96bc18d0"
IMAGE_ALIASES = {
    name: f"icons/operators/{name}(卫戍协议).png"
    for name in ("郁金香", "Sharp", "Mechanist", "Stormeye", "Pith", "Touch", "Raidian", "Misery")
} | {"暴躁铁皮": "icons/operators/“暴躁铁皮”.png",
     "Pith（优等生）": "icons/operators/Pith(卫戍协议).png"}
MAP_VIEW = {number: 2 if number == "09" else 1 for number in ("01", "02", "03", "04", "05", "06", "09", "10", "11", "12")}


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": "StrongholdAuto-offline-reference"}), timeout=12) as response:
        return response.read()


def verified(raw, git_hash):
    if git_hash and hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != git_hash:
        raise ValueError("Git blob mismatch")
    with Image.open(BytesIO(raw)) as image:
        if min(image.size) < 32:
            raise ValueError("invalid image dimensions")
        image.verify()


def cache_image(filename, urls, git_hash):
    destination = CACHE / filename
    for url in urls:
        try:
            raw = destination.read_bytes() if destination.is_file() else fetch(url)
            verified(raw, git_hash)
            if not destination.is_file():
                temporary = destination.with_suffix(".part")
                temporary.write_bytes(raw)
                temporary.replace(destination)
            return {"file": filename, "source": urls[0], "digest": hashlib.sha256(raw).hexdigest()}
        except (OSError, ValueError):
            destination.unlink(missing_ok=True)
    return None


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    tree_file = RESEARCH / "hx.json"
    tree_url = f"https://api.github.com/repos/{REPO}/git/trees/{REVISION}?recursive=1"
    tree = json.loads(tree_file.read_bytes() if tree_file.is_file() else fetch(tree_url))
    if tree["sha"] != REVISION:
        raise ValueError("unexpected image source revision")
    blobs = {item["path"]: item["sha"] for item in tree["tree"] if item["type"] == "blob"}
    tasks = {}
    references = {}
    for kind in ("operators", "equipment", "strategies", "bosses"):
        data = json.loads((RESEARCH / "mirror" / f"{kind}.json").read_text(encoding="utf8"))
        references[kind] = {}
        for item in data[kind]:
            name = item["name"]
            path = f"data/{IMAGE_ALIASES.get(name, item.get('iconPath'))}"
            git_hash = blobs.get(path)
            if not git_hash:
                raise ValueError(f"No pinned image entry for {kind}: {name}")
            filename = f"{git_hash}{Path(path).suffix}"
            encoded = quote(path)
            tasks[filename] = (
                f"https://raw.githubusercontent.com/{REPO}/{REVISION}/{encoded}",
                f"https://cdn.jsdelivr.net/gh/{REPO}@{REVISION}/{encoded}",
            ), git_hash
            references[kind][name] = filename
    references["maps"] = {}
    for number, view in MAP_VIEW.items():
        filename = f"map-{number}.webp"
        url = f"https://squad-pool.com/assets/ark-pacts/map/{number}-{view}.webp?v=20261111-2"
        tasks[filename] = (url,), None
        references["maps"][f"m{number}"] = filename
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = {filename: pool.submit(cache_image, filename, *task) for filename, task in tasks.items()}
        assets = {filename: job.result() for filename, job in results.items()}
    manifest = {
        kind: {name: assets[filename] for name, filename in items.items() if assets[filename]}
        for kind, items in references.items()
    }
    variant = manifest["operators"].get("Pith（优等生）")
    if variant:
        variant["note"] = "使用同名干员 Pith 的基础头像"
    out = CACHE / "manifest.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf8")
    print({kind: (len(manifest[kind]), len(items)) for kind, items in references.items()})
    missing = [f"{kind}/{name}" for kind, items in references.items() for name in items if name not in manifest[kind]]
    if missing:
        print("未缓存:", "、".join(missing))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
