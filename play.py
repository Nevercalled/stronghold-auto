"""Bounded purchase and offline replay for the 2400x1080 quick simulation."""
import argparse
import json
from pathlib import Path
import subprocess
from PIL import Image
from round_one import Phone, feature
from shop_screen import scan

SAMPLES = json.loads(Path(__file__).with_name("shop_samples.json").read_text(encoding="utf-8"))


def snapshot(path):
    nums, cards, labels = scan(path)
    with Image.open(path) as img:
        frame = img.convert("L").resize((800, 360))

    def matches(box, key):
        ref = SAMPLES[key]
        return sum(abs(a-b) for a,b in zip(feature(frame, box), ref))/len(ref) < 4

    if nums[0] is None and matches((754,260,764,269), "five"):
        nums[0] = 5
    for i, name in enumerate(cards):
        x = 635 - 81*(len(cards)-1-i)
        if name is None and nums[i+2] is None and matches((x,281,x+65,344), "empty"):
            cards[i] = ""
    print(nums, cards, flush=True)
    return nums, cards, labels


def shop(labels):
    return ("极速模拟" in labels and "刷新" in labels and "收起" in labels
            and "确认升级" not in labels and "确认购买" not in labels
            and any("休息一下" in s for s in labels))


def card_id(name):
    # Keep argv and stdin identical across Windows code pages.
    return name.encode("utf-8").hex()


def decide(first, second, targets, reserve):
    nums, cards, labels = second
    if (not shop(first[2]) or not shop(labels) or first[:2] != second[:2]
            or None in nums[:2] or reserve < 0):
        raise RuntimeError("商店不稳定或回合、资金、预留值无效")
    lines = [f"{len(cards)} {reserve}"]
    for numbers, names, _ in (first, second):
        lines.append(str(numbers[0]))
        for name, price in zip(names, numbers[2:]):
            if name and not any(c.isspace() for c in name) and price:
                lines.append(f"{card_id(name)} {price}")
            else:
                lines.append("- 0")
    result = subprocess.check_output([str(Path(__file__).resolve().parent / "build/shop_probe"), *map(card_id, targets)],
                                     input="\n".join(lines), text=True).strip()
    if not result:
        raise RuntimeError("没有可负担的目标")
    return int(result)


def buy(phone, targets, reserve=0):
    first = snapshot(phone.capture())
    second = snapshot(phone.capture())
    i = decide(first, second, targets, reserve)
    nums, cards, _ = second
    target, cost = cards[i], nums[i+2]
    x = 2004 - (len(cards)-1-i)*243
    print("选择", target, "卡位", i+1, "价格", cost)
    check, confirm, detail = snapshot(phone.act("tap", x, 920))
    expected = cards.copy()
    expected[i] = "确认购买"
    if check[:2] != nums[:2] or check[i+2] != cost or confirm != expected or target not in detail:
        raise RuntimeError("确认页未核实")
    after, remaining, labels = snapshot(phone.act("tap", x, 920))
    expected[i] = ""
    if not shop(labels) or after[:2] != [nums[0]-cost, nums[1]] or remaining != expected:
        raise RuntimeError("成交待核实，不重复点击")
    print("成交", target)


class Replay:
    def __init__(self, paths):
        if len({Path(p).resolve() for p in paths}) != 4:
            raise ValueError("需要四张独立截图")
        self.paths = iter(paths)

    def capture(self):
        return next(self.paths)

    def act(self, *args):
        print("模拟", *args)
        return self.capture()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("serial", help="设备序列号，离线时填 replay")
    parser.add_argument("targets", nargs="+")
    parser.add_argument("--reserve", type=int, default=0)
    parser.add_argument("--frames", nargs=4)
    args = parser.parse_args()
    if (args.serial == "replay") != bool(args.frames):
        parser.error("replay 必须与 --frames 一起使用")
    buy(Replay(args.frames) if args.frames else Phone(args.serial), args.targets, args.reserve)
