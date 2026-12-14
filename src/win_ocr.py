"""Windows local OCR with the same output format as src/ocr.swift."""
import asyncio
import sys

from PIL import Image
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter


async def recognize(paths):
    engine = OcrEngine.try_create_from_language(Language("zh-Hans-CN"))
    if engine is None:
        raise RuntimeError("Install Simplified Chinese OCR in Windows language settings")
    for index, path in enumerate(paths):
        with Image.open(path) as image:
            width, height = image.size
            writer = DataWriter()
            writer.write_bytes(image.convert("L").tobytes())
            bitmap = SoftwareBitmap.create_copy_from_buffer(
                writer.detach_buffer(), BitmapPixelFormat.GRAY8, width, height)
        try:
            result = await engine.recognize_async(bitmap)
            for line in result.lines:
                boxes = [word.bounding_rect for word in line.words]
                x = (min(b.x for b in boxes) + max(b.x+b.width for b in boxes)) / (2*width)
                y = (min(b.y for b in boxes) + max(b.y+b.height for b in boxes)) / (2*height)
                print(index, x, y, "".join(word.text for word in line.words))
        finally:
            bitmap.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(recognize(sys.argv[1:]))
