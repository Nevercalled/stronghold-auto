from contextlib import contextmanager
import json
from queue import Empty, Queue
import sys
import subprocess
import tempfile
from pathlib import Path
from threading import Thread
import time
from PIL import Image, ImageOps


ROOT = Path(__file__).resolve().parent
# Logical coordinates in the 800×360 viewport. Keep the original pixels for OCR.
SHOP_TEXT_REGIONS = ((53, 3, 525, 37), (0, 84, 146, 112),
                     (633, 209, 800, 249), (300, 310, 800, 360))
TEXT_PADDING = 12


@contextmanager
def ocr_session():
    """Reuse the native Vision process for one purchase on macOS."""
    if sys.platform != "darwin":
        yield None
        return
    with subprocess.Popen([ROOT / "build/ocr", "--stream"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, encoding="utf8") as process:
        responses = Queue()

        def read_output():
            try:
                for line in process.stdout:
                    responses.put(line)
            finally:
                responses.put(None)

        reader = Thread(target=read_output, daemon=True)
        reader.start()

        def recognize(path, sheet):
            process.stdin.write(json.dumps([str(path), str(sheet)]) + "\n")
            process.stdin.flush()
            deadline = time.monotonic() + 15
            lines = []
            while True:
                try:
                    line = responses.get(timeout=max(deadline - time.monotonic(), 0))
                except Empty as error:
                    raise RuntimeError("商店 OCR 超时") from error
                if line is None:
                    raise RuntimeError("商店 OCR 进程退出，请检查或重新构建 build/ocr")
                if line.rstrip() == "END":
                    return "".join(lines)
                lines.append(line)

        try:
            yield recognize
        finally:
            if process.poll() is None:
                process.terminate()
            reader.join(timeout=2)


def local_text_ocr(recognize):
    """Read shop text regions and map their results to the original screenshot."""
    def scan_regions(path, sheet):
        padding = TEXT_PADDING
        width = max((x1 - x0) * 3 for x0, _, x1, _ in SHOP_TEXT_REGIONS) + 2 * padding
        height = sum((y1 - y0) * 3 + padding for _, y0, _, y1 in SHOP_TEXT_REGIONS) + padding
        montage = Image.new("RGB", (width, height), "white")
        regions = []
        top = padding
        with Image.open(path) as image:
            for x0, y0, x1, y1 in SHOP_TEXT_REGIONS:
                crop = image.crop((3*x0, 3*y0, 3*x1, 3*y1)).convert("RGB")
                montage.paste(crop, (padding, top))
                regions.append((3*x0, 3*y0, top, crop.width, crop.height))
                top += crop.height + padding
        # The price sheet temporary directory is already scoped to this frame.
        cropped = sheet.with_name("shop-text.png")
        montage.save(cropped, compress_level=1)
        output = []
        for line in recognize(cropped, sheet).splitlines():
            source, x, y, word = line.split(" ", 3)
            if source == "1":
                output.append(line)
                continue
            if source != "0":
                continue
            px, py = float(x)*width - padding, float(y)*height
            for x0, y0, top, w, h in regions:
                if 0 <= px < w and top <= py < top + h:
                    output.append(f"0 {(x0 + px)/2400} {(y0 + py - top)/1080} {word}")
                    break
        return "\n".join(output)

    return scan_regions


def scan(path, *, recognize=None, layout=None):
    with Image.open(path) as image:
        if image.size != (2400,1080):
            raise ValueError("需要 2400×1080 截图")
        # The upgrade panel moves one card left on reaching level II.
        panel = image.crop((756,855,873,942)).resize((12,10))
        five = sum(g > r+10 and b > r for r,g,b in panel.convert("RGB").get_flattened_data()) > 70
        joint = layout == "phone-joint-five"
        count = 5 if five or joint else 4
        right_price = 700 if joint else 684
        centers = [(758,264),(322,16)] + [(right_price-81*i,264) for i in reversed(range(count))]
        centers.append((287 if joint else 272 if five else 353,264))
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
        if recognize is not None:
            lines = recognize(path, sheet)
        else:
            command = ([sys.executable, ROOT / "src/win_ocr.py"] if sys.platform == "win32"
                       else [ROOT / "build/ocr"])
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
