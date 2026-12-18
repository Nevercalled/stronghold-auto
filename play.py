"""Bounded purchase and offline replay for the 2400x1080 quick simulation."""
import argparse
import json
from pathlib import Path
import time
from replay import decision_stream
from PIL import Image
from round_one import Phone, feature, measure
from shop_screen import local_text_ocr, ocr_session, scan

SAMPLES = json.loads(Path(__file__).with_name("shop_samples.json").read_text(encoding="utf-8"))


def snapshot(path, *, recognize=None):
    nums, cards, labels = scan(path, recognize=recognize)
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


def observation(snapshot_data, index, deadline):
    numbers, names, labels = snapshot_data
    frame = dict(game="phone-purchase", id=index, own=True, revision=0,
                 round=numbers[1] or 0, gold=numbers[0] if numbers[0] is not None else -1,
                 remaining_ms=max(0, int((deadline-time.monotonic())*1000)))
    if index == 3:
        return dict(frame, page="detail", slot_count=len(names))
    slots = []
    for name, cost in zip(names, numbers[2:]):
        if name == "" and cost is None:
            slots.append("empty")
        elif name and cost and not any(c.isspace() for c in name):
            slots.append(dict(name=name, cost=cost))
        else:
            slots.append(None)
    return dict(frame, page="shop" if shop(labels) else "unknown", slots=slots)


def select_card(first, second, step, deadline):
    if first[:2] != second[:2] or not shop(first[2]) or not shop(second[2]):
        raise RuntimeError("商店不稳定或回合、资金、预留值无效")
    step(observation(first, 1, deadline))
    result = step(observation(second, 2, deadline))
    if result["action"] != "select":
        raise RuntimeError("没有可核实且可负担的目标")
    return result["slot"]


def decide(first, second, targets, reserve):
    with decision_stream(dict(mode="solo", targets=targets, reserve=reserve, budget_ms=1000)) as step:
        return select_card(first, second, step, time.monotonic()+30)


def buy(phone, targets, reserve=0, *, timing=False, recognize=None):
    def read_shop(path):
        with measure(timing, "shop_ocr"):
            return snapshot(path, recognize=recognize) if recognize else snapshot(path)
    deadline = time.monotonic()+30
    with decision_stream(dict(mode="solo", targets=targets, reserve=reserve, budget_ms=1000)) as core:
        def step(frame):
            with measure(timing, "cpp_decision"):
                return core(frame)

        first = read_shop(phone.capture())
        second = read_shop(phone.capture())
        i = select_card(first, second, step, deadline)
        nums, cards, _ = second
        target, cost = cards[i], nums[i+2]
        x = 2004 - (len(cards)-1-i)*243
        print("选择", target, "卡位", i+1, "价格", cost)
        detail = read_shop(phone.act("tap", x, 920))
        expected_names = cards.copy()
        expected_names[i] = "确认购买"
        expected_numbers = nums[:2 + len(cards)]

        def confirmation_state(data):
            numbers, names, labels = data
            observed_numbers = numbers[:len(expected_numbers)]
            if (len(names) != len(cards) or len(observed_numbers) != len(expected_numbers)
                    or names[i] != "确认购买" or target not in labels
                    or numbers[:2] != nums[:2] or numbers[i+2] != cost):
                return "mismatch"
            conflict = any(actual is not None and actual != expected
                           for actual, expected in zip(names, expected_names, strict=True))
            conflict |= any(actual is not None and actual != expected
                            for actual, expected in zip(observed_numbers, expected_numbers, strict=True))
            if conflict:
                return "mismatch"
            if names == expected_names and observed_numbers == expected_numbers:
                return "verified"
            return "partial"

        if confirmation_state(detail) == "partial" and time.monotonic() < deadline:
            try:
                detail = read_shop(phone.capture())
            except StopIteration:
                pass
        if confirmation_state(detail) != "verified":
            raise RuntimeError("确认页未核实")
        check = detail[0]
        frame = observation(detail, 3, deadline)
        frame["detail"] = dict(slot=i, name=target, cost=check[i+2] or 0)
        decision = step(frame)
        if decision["action"] != "confirm" or decision["slot"] != i:
            raise RuntimeError("确认页未核实")
        after_path = phone.act("tap", x, 920)
        after = read_shop(after_path)
        for _ in range(2):
            after_nums, after_cards, after_labels = after
            same_dialog = (len(after_nums) > i + 2 and after_nums[:2] == nums[:2]
                           and after_nums[i+2] == cost and len(after_cards) == len(cards)
                           and after_cards[i] == "确认购买" and target in after_labels)
            if not same_dialog or time.monotonic() >= deadline:
                break
            # Read through the payment animation. Only the original payment tap is sent.
            try:
                after_path = phone.capture()
                after = read_shop(after_path)
            except StopIteration:
                break
        if step(observation(after, 4, deadline))["action"] != "verified":
            raise RuntimeError("成交待核实，不重复点击")
        print("成交", target)
        return after_path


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
    parser.add_argument("--timing", action="store_true")
    parser.add_argument("--regions", action="store_true", help="仅回放时使用局部文字 OCR")
    args = parser.parse_args()
    if (args.serial == "replay") != bool(args.frames):
        parser.error("replay 必须与 --frames 一起使用")
    if args.regions and not args.frames:
        parser.error("--regions 仅用于离线验证")
    phone = Replay(args.frames) if args.frames else Phone(args.serial, timing=args.timing, show_preview=False)
    with ocr_session() as recognize:
        if args.regions:
            if recognize is None:
                parser.error("--regions 需要 macOS Vision")
            recognize = local_text_ocr(recognize)
        buy(phone, args.targets, args.reserve, timing=args.timing, recognize=recognize)
