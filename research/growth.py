"""Offline comparison of selected end-of-rest traits, without battle or shopping."""
import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

root = Path(__file__).resolve().parent
db = sqlite3.connect((root.parent / "build/research/catalog.sqlite").as_uri() + "?mode=ro", uri=True)
required = dict(db.execute("SELECT name, required FROM covenants"))
members = defaultdict(list)
for name, covenant in db.execute("SELECT operator, covenant FROM membership ORDER BY covenant"):
    members[name].append(covenant)

with (root / "traits.csv").open("w", encoding="utf-8-sig") as f:
    out = csv.writer(f)
    out.writerow(["干员","等阶","原生归属","状态","上游分类","文本内时点标签","显式层数上限","涉及整备区","涉及临时层数"])
    for name, tier, normal, elite in db.execute("SELECT name,tier,normal,elite FROM operators ORDER BY name"):
        for state, raw in (("普通", normal), ("精锐", elite)):
            for trait in json.loads(raw)["traits"] or [{}]:
                s = trait.get("traitDescription", "")
                tags = re.findall(r"<([^>]+)>", s)
                caps = re.findall(r"至多叠加(\d+)层", s)
                out.writerow([name,tier,"/".join(members[name]),state,trait.get("traitType","未列出"),
                              "/".join(tags),"/".join(caps),"整备区" in s,"临时层数" in s])


def compare(label, lineup, goals, variable, values, gains):
    counts = Counter(c for op in lineup for c in members[op])
    for goal in goals:
        if counts[goal] < required[goal]:
            raise ValueError(f"{goal} inactive in {lineup}")
    for state, scale in (("普通", 1), ("精锐", 2)):
        for value in values:
            increments = [scale * n for n in gains(value)]
            floor = min(increments)
            out.writerow([label, "/".join(lineup), "/".join(goals), state, variable, value,
                          *increments, floor, (999 + floor - 1) // floor if floor else "不可达"])


with (root / "growth.csv").open("w", encoding="utf-8-sig") as f:
    out = csv.writer(f)
    out.writerow(["组","在场干员","目标顺序","状态","变量","取值","增量1","增量2","增量3","最低增量","从零到共同999所需等效次数"])
    for sale in (4, 8, 16):
        compare("A", ["深靛","棘刺","引星棘刺","溯光星源"], ["伊比利亚","奥术","迅捷"],
                f"场上售出总价{sale}时本回合消耗资金", range(0, 28, 3),
                lambda spend: (19 + sale, sale + 2 * (spend // 3), 16))
    compare("B", ["风絮","夕","拜松","流明","卡达"], ["炎","聚合","奥术"],
            "本回合获得人数", range(14),
            lambda n: (2 * min(n, 8) + 2 * min(n, 12), 2 * min(n, 8), 2 * min(n, 12) + 1))
    compare("C", ["帕拉斯","隐德来希","摆渡人","迷迭香"], ["灵巧","不屈","助力"],
            "帕拉斯身前为隐德来希", [0, 1], lambda front: (21, 12 + 9 * front, 19))

# Single extra trigger from 强制休整. Shared 灵巧 is counted once per trigger.
with (root / "extra_trigger.csv").open("w", encoding="utf-8-sig") as f:
    out = csv.writer(f)
    out.writerow(["强化对象","灵巧","不屈","助力","最低增量","8次后最低层","达到999需等效次数"])
    for target, bonus in [("无",(0,0,0)), ("帕拉斯",(18,18,18)),
                          ("隐德来希",(24,24,0)), ("迷迭香",(0,0,20))]:
        gains = [base + extra for base, extra in zip((42,42,38), bonus)]
        low = min(gains)
        out.writerow([target,*gains,low,low*8,(999+low-1)//low])

# Enumerate allocations instead of assuming the same target every turn.
with (root / "rotation.csv").open("w", encoding="utf-8-sig") as f:
    out = csv.writer(f)
    out.writerow(["窗口数","帕拉斯次数","隐德来希次数","迷迭香次数","灵巧","不屈","助力","共同层数"])
    for n in range(1, 16):
        candidates = []
        for p in range(n+1):
            for h in range(n-p+1):
                m = n-p-h
                x = 42*n + 18*p + 24*h
                y = 38*n + 18*p + 20*m
                candidates.append((min(x,y), x+x+y, p,h,m,x,y))
        low, _, p,h,m,x,y = max(candidates)
        out.writerow([n,p,h,m,x,x,y,low])
