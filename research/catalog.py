"""Build a local, read-only research snapshot from pinned upstream files."""
import hashlib
import json
from pathlib import Path
import sqlite3
from urllib.request import urlopen

root = Path(__file__).resolve().parent
manifest = json.loads((root / "sources.json").read_text())
cache = root.parent / "build/research/mirror"
cache.mkdir(parents=True, exist_ok=True)
url = "https://cdn.jsdelivr.net/gh/{repository}@{commit}/".format(**manifest)
data = {}
for name, digest in manifest["files"].items():
    path = cache / name
    raw = path.read_bytes() if path.exists() else urlopen(url + "data/" + name, timeout=90).read()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Source mismatch: {name}")
    data[path.stem] = json.loads(raw)
    if not path.exists():
        path.write_bytes(raw)

db = sqlite3.connect(":memory:")
db.executescript("""
PRAGMA foreign_keys=ON;
CREATE TABLE sources(name PRIMARY KEY, revision, sha256, payload);
CREATE TABLE covenants(name PRIMARY KEY, kind, required INTEGER, effects);
CREATE TABLE operators(name PRIMARY KEY, tier INTEGER, normal, elite, profile);
CREATE TABLE membership(operator REFERENCES operators, covenant REFERENCES covenants,
                        kind, PRIMARY KEY(operator,covenant,kind));
CREATE TABLE equipment(name PRIMARY KEY, tier INTEGER, normal, elite);
CREATE TABLE enemies(id PRIMARY KEY, name, detail);
CREATE TABLE bosses(id PRIMARY KEY, name, detail);
CREATE TABLE maps(id PRIMARY KEY, name, terrain, routes);
CREATE TABLE modes(id PRIMARY KEY, name, buffs, inactive);
CREATE TABLE waves(phase, round INTEGER, groups_json, PRIMARY KEY(phase,round));
CREATE TABLE income(round INTEGER PRIMARY KEY, amount INTEGER, estimated INTEGER);
""")


def pack(value):
    return json.dumps(value, ensure_ascii=False) if value is not None else None


for name, payload in data.items():
    db.execute("INSERT INTO sources VALUES(?,?,?,?)",
               (name, manifest["commit"], manifest["files"][name + ".json"], pack(payload)))
for c in data["covenants"]["covenants"]:
    db.execute("INSERT INTO covenants VALUES(?,?,?,?)",
               (c["name"], c["bondType"], c["activateCount"],
                pack(data["covenant_effects"]["covenants"][c["name"]])))
for op in data["operators"]["operators"]:
    name = op["name"]
    db.execute("INSERT INTO operators VALUES(?,?,?,?,?)",
               (name, op["tier"], pack(op["normal"]), pack(op["elite"]),
                pack(data["operator_profiles"]["operators"][name])))
    for kind in ("core", "additional"):
        for covenant in op[kind + "Covenants"]:
            db.execute("INSERT INTO membership VALUES(?,?,?)", (name, covenant, kind))
for item in data["equipment"]["equipment"]:
    db.execute("INSERT INTO equipment VALUES(?,?,?,?)",
               (item["name"], item["tier"], pack(item["normal"]), pack(item.get("elite"))))
for enemy in data["enemies"]:
    db.execute("INSERT INTO enemies VALUES(?,?,?)", (enemy["id"], enemy["name"], pack(enemy)))
for boss in data["bosses"]["bosses"]:
    db.execute("INSERT INTO bosses VALUES(?,?,?)", (boss["enemyId"], boss["name"], pack(boss)))
for board in data["garrison_maps"]["maps"]:
    db.execute("INSERT INTO maps VALUES(?,?,?,?)",
               (board["id"], board["name"], pack(board), pack(data["garrison_routes"]["maps"][board["id"]])))
spawn = data["garrison_spawns"]
for name, key in spawn["modes"].items():
    db.execute("INSERT INTO modes VALUES(?,?,?,?)",
               (key, name, pack(spawn["buffs"].get(key)), pack(spawn["inactive"].get(key))))
for phase in ("rounds", "endgame"):
    for number, groups in spawn[phase].items():
        db.execute("INSERT INTO waves VALUES(?,?,?)", (phase, int(number), pack(groups)))
income = data["round_income"]
for number, amount in income["default"].items():
    db.execute("INSERT INTO income VALUES(?,?,?)", (int(number), amount, int(number) in income["estimated"]))
db.commit()
if db.execute("PRAGMA integrity_check").fetchone() != ("ok",) or db.execute("PRAGMA foreign_key_check").fetchall():
    raise ValueError("Invalid research database")
for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
    print(table, db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
with sqlite3.connect(cache.parent / "catalog.sqlite") as target:
    db.backup(target)
