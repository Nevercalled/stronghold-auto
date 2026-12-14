"""Build local screen signatures from the first handset recording."""
from vision import REGIONS, CARD, GOLD, feature
from pathlib import Path
from PIL import Image
import json

def sample(stamp, boxes):
    with Image.open(f"captures/{stamp}.png") as image:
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
        "gold": {"6":sample(before,[GOLD]),"4":sample(after,[GOLD])}
    }
    Path("anchors.json").write_text(json.dumps(refs))
