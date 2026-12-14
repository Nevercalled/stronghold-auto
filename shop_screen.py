import sys
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageOps


def scan(path):
    with Image.open(path) as image:
        if image.size != (2400,1080):
            raise ValueError("需要 2400×1080 截图")
        # The upgrade panel moves one card left on reaching level II.
        panel = image.crop((756,855,873,942)).resize((12,10))
        five = sum(g > r+10 and b > r for r,g,b in panel.convert("RGB").get_flattened_data()) > 70
        count = 5 if five else 4
        centers = [(758,264),(322,16)] + [(684-81*i,264) for i in reversed(range(count))]
        centers.append((272 if five else 353,264))
        digits = Image.new("L",(600,100*len(centers)),255)
        for i,(x,y) in enumerate(centers):
            w = 13 if i == 0 else 7
            crop = image.crop(((x-w)*3,(y-5)*3,(x+w)*3,(y+6)*3)).convert("L")
            if i != 1:
                crop = ImageOps.invert(crop)
            digits.paste(ImageOps.autocontrast(crop).resize((w*14,77)),(80,i*100+10))
    with tempfile.TemporaryDirectory() as temp:
        sheet = Path(temp)/"digits.png"
        digits.save(sheet)
        root = Path(__file__).resolve().parent
        command = ([sys.executable, root / "src/win_ocr.py"] if sys.platform == "win32"
                   else [root / "build/ocr"])
        lines = subprocess.check_output([*command, path, sheet], encoding="utf-8", timeout=15)
    numbers = [None]*len(centers)
    names = [None]*count
    labels = []
    for line in lines.splitlines():
        source,x,y,text = line.split(" ",3)
        x,y = float(x),float(y)
        if source == "1":
            if text in ("O","o","0") or (text.isascii() and text.isdigit() and len(text) <= 2):
                numbers[int(y*len(centers))] = int(text.upper().replace("O","0"))
            continue
        labels.append(text)
        slot = int((x*800-385+81*(count-4))//81)
        if 0 <= slot < count and 332 < y*360 < 344:
            names[slot] = text
    return numbers,names,labels


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(scan(path))
