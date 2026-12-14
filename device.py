"""ADB capture and input probe for desktop development."""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import time
import zlib


def adb_path():
    if path := shutil.which("adb"):
        return path
    home = Path.home()
    for sdk in (os.getenv("ANDROID_HOME"), os.getenv("ANDROID_SDK_ROOT"),
                home / "Library/Android/sdk", home / "AppData/Local/Android/Sdk"):
        if sdk:
            path = Path(sdk) / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb")
            if path.is_file():
                return str(path)
    raise ValueError("请将 adb 加入 PATH 或设置 ANDROID_HOME")


def png_size(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        raise ValueError("截图不是 PNG")
    pos = 8
    pixels = False
    while pos + 12 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        if end + 4 > len(data) or zlib.crc32(data[pos+4:end]) != int.from_bytes(data[end:end+4], "big"):
            raise ValueError("截图数据损坏")
        pixels |= kind == b"IDAT" and size > 0
        if kind == b"IEND" and pixels and size == 0:
            return struct.unpack_from(">II", data, 16)
        pos = end + 4
    raise ValueError("截图不完整")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-s", "--serial")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("devices")
    commands.add_parser("capture")
    commands.add_parser("tap").add_argument("xy", type=int, nargs=2)
    swipe = commands.add_parser("swipe")
    swipe.add_argument("xy", type=int, nargs=4)
    swipe.add_argument("--ms", type=int, default=350)
    args = parser.parse_args()
    try:
        adb = adb_path()
        if args.command == "devices":
            subprocess.run([adb, "devices", "-l"], check=True, timeout=15)
            return
        if not args.serial:
            parser.error("请用 -s 指定设备序列号")
        device = [adb, "-s", args.serial]
        start = time.monotonic()
        if args.command == "capture":
            data = subprocess.check_output(device + ["exec-out", "screencap", "-p"], timeout=15)
            width, height = png_size(data)
            folder = Path("captures")
            folder.mkdir(exist_ok=True)
            path = folder / f"{time.time_ns()}.png"
            path.write_bytes(data)
            print(f"{path} {width}x{height} {(time.monotonic()-start)*1000:.0f} ms")
        else:
            if min(args.xy) < 0 or (args.command == "swipe" and args.ms <= 0):
                parser.error("坐标不能为负，拖动时长必须为正")
            cmd = device + ["shell", "input", args.command, *map(str, args.xy)]
            if args.command == "swipe":
                cmd.append(str(args.ms))
            subprocess.run(cmd, check=True, timeout=15)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
