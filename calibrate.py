"""Build local screen signatures from the first handset recording."""
from vision import REGIONS, CARD, GOLD, feature
from pathlib import Path
from PIL import Image
import json

def sample(stamp, boxes):
    return sample_path(Path("captures") / f"{stamp}.png", boxes)


def sample_path(path, boxes):
    with Image.open(path) as image:
        frame = image.convert("L").resize((800,360))
    return [feature(frame, box) for box in boxes]

if __name__ == "__main__":
    before, dialog, after = 1797225942071971000, 1797225969225538000, 1797225997821812000
    pages = dict(joint=1797225777418037000, solo=1797225789980246000,
                 quick=1797225811036124000, info=1797225830634487000,
                 strategy=1797225880048982000, amiya=1797225902829445000,
                 squad=1797225912103817000, direction=1797226258326206000, shop=before)
    refs = {
        "page": {k:sample(v,REGIONS[k]) for k,v in pages.items()},
        "slot4": {k:sample(v,[CARD]) for k,v in dict(bison=before,confirm=dialog,empty=after).items()},
        "gold": {"6":sample(before,[GOLD]),"4":sample(after,[GOLD]),
                 "7":sample(1797228333923332000,[GOLD])}
    }
    Path("anchors.json").write_text(json.dumps(refs))

    dialogs = {
        "upgrade": sample(1797230054136084000, [(341,330,366,343)])[0],
        "reward": sample(1797229627584081000, [(463,260,482,269), (544,260,563,269)]),
    }
    Path("phone_dialogs.json").write_text(json.dumps(dialogs))

    replay_pages = {}
    for label, stamp, boxes in [
        ("direction", 1797226819292939000, [(735,277,775,338), (5,125,49,154)]),
        ("ready_prompt", 1797227288574693000, [(300,134,500,176), (362,220,438,244)]),
        ("shop_empty", 1797227446123502000, [(646,219,790,241), (338,273,370,283)]),
        ("shop_five", 1797230153909974000, [(646,219,790,241), (249,267,295,340)]),
    ]:
        replay_pages[label] = list(zip(boxes, sample(stamp, boxes)))
    pages_path = Path("phone_pages.json")
    loading = Path("build/live-fast-restart-shop/0002.png")
    if loading.is_file():
        boxes = [(287,142,514,218), (722,333,790,348)]
        replay_pages["loading"] = list(zip(boxes, sample_path(loading, boxes)))
    elif pages_path.is_file():
        saved = json.loads(pages_path.read_text(encoding="utf8"))
        if "loading" in saved:
            replay_pages["loading"] = saved["loading"]
    pages_path.write_text(json.dumps(replay_pages), encoding="utf8")
