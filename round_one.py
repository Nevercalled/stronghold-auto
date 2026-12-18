"""Local first-round probe for the calibrated phone and shop."""
from contextlib import contextmanager
import sys
import subprocess
import time
from pathlib import Path
from PIL import Image
from device import adb_path, png_size
from vision import inspect, feature, match
import json


def read(path):
    result = inspect(path)
    if result["page"] == "unknown":
        try:
            verify(path, "zero")
        except RuntimeError:
            return result
        result["page"] = "shop"
    if result["page"] != "shop":
        return result
    refs = json.loads(Path(__file__).with_name("cards.json").read_text(encoding="utf-8"))
    with Image.open(path) as img:
        frame = img.convert("L").resize((800, 360))
    result.pop("slot4", None)
    result["slots"] = [match(frame, {k: [box] for k in samples}, samples)
                       for box, samples in refs["cards"]]
    result["highlighted_slots"] = []
    for index, card in enumerate(result["slots"]):
        if card != "unknown":
            continue
        box, expected = refs["board"]["name"][0]
        x = [392,473,554,635][index] - 554
        box = (box[0]+x, box[1], box[2]+x, box[3])
        delta = [a-b for a,b in zip(feature(frame, box), expected)]
        shift = sum(delta)/len(delta)
        bright = refs["board"]["bright"][0][1]
        error = sum(abs(a-b) for a,b in zip(feature(frame,box), bright))/len(bright)
        if error < 8 or (shift > 10 and sum(abs(d-shift) for d in delta)/len(delta) < 10):
            result["slots"][index] = "ferryman"
            result["highlighted_slots"].append(index+1)
    result["gold"] = match(frame, {k: [(754,260,764,269)] for k in refs["gold"]}, refs["gold"])
    return result


@contextmanager
def measure(enabled, stage):
    if not enabled:
        yield
        return
    started = time.perf_counter()
    try:
        yield
    finally:
        elapsed = (time.perf_counter() - started) * 1000
        print(f"timing {stage} {elapsed:.1f} ms", file=sys.stderr, flush=True)


class Phone:
    def __init__(self, serial, *, timing=False, show_preview=True):
        self.adb = [adb_path(), "-s", serial]
        self.timing = timing
        self.show_preview = show_preview

    def check(self):
        with measure(self.timing, "foreground"):
            windows = subprocess.check_output(self.adb + ["shell","dumpsys","window"], timeout=5)
        if not any(b"mCurrentFocus=" in line and b"com.hypergryph.arknights/" in line
                   for line in windows.splitlines()):
            raise RuntimeError("游戏不在前台")

    def capture(self):
        self.check()
        with measure(self.timing, "screencap_adb"):
            data = subprocess.check_output(self.adb + ["exec-out","screencap","-p"], timeout=10)
        with measure(self.timing, "validate_save_png"):
            if png_size(data) != (2400,1080):
                raise RuntimeError("未校准分辨率")
            path = Path("captures") / f"{time.time_ns()}.png"
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
        if self.show_preview:
            with measure(self.timing, "legacy_preview"):
                print(path, read(path), flush=True)
        return path

    def act(self, *args):
        self.check()
        with measure(self.timing, "input_adb"):
            subprocess.run(self.adb + ["shell","input", *map(str,args)], check=True, timeout=5)
        with measure(self.timing, "post_input_wait"):
            time.sleep(0.8)
        return self.capture()


def select(phone):
    frames = [read(phone.capture()) for _ in range(2)]
    costs = {"coin":1, "ferryman":2, "empty":0}
    lines = ["4 2"]
    for f in frames:
        if f.get("slots") != ["coin","ferryman","ferryman","empty"] or f["gold"] != "4":
            raise RuntimeError("商店与测试配置不符")
        lines.append(f["gold"] + " " + " ".join(f"{k} {costs[k]}" for k in f["slots"]))
    index = int(subprocess.check_output(["build/shop_probe", "ferryman"], input="\n".join(lines), text=True))
    if index != 1:
        raise RuntimeError("非预期卡位")
    return phone.act("tap",1515,920)


def purchase(phone):
    f = read(phone.capture())
    if f.get("slots") != ["coin","confirm","ferryman","empty"] or f["gold"] != "4":
        raise RuntimeError("未确认购买页")
    return phone.act("tap",1515,920)


def deploy(phone):
    path = phone.capture()
    verify(path, "bench")
    state = read(path)
    if state.get("gold") != "2" or state["slots"][1] != "empty":
        raise RuntimeError("购买未验证")
    return phone.act("swipe",1615,692,1130,595,650)


def verify(path, label):
    with Image.open(path) as img:
        frame = img.convert("L").resize((800,360))
    refs = json.loads(Path(__file__).with_name("cards.json").read_text(encoding="utf-8"))["board"]
    for box, expected in refs[label]:
        actual = feature(frame, box)
        if sum(abs(a-b) for a,b in zip(actual, expected))/len(actual)>12:
            raise RuntimeError(f"画面与 {label} 不符")


def face(phone):
    verify(phone.capture(), "aim")
    return phone.act("swipe",1075,530,1460,530,350)


def start_battle(phone):
    for _ in range(2):
        path = phone.capture()
        verify(path, "ready")
        state = read(path)
        if state.get("gold") != "0" or state["slots"][1:] != ["empty"] * 3:
            raise RuntimeError("未确认首回合部署状态")
    return phone.act("tap",2260,171)
