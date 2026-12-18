"""Serve the local workbench and observe the selected Android game in read-only mode."""
import argparse
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from urllib.parse import parse_qs, unquote, urlsplit

from device import adb_path
from device_preview import inspect_png
from live_advice import live_advice
from shop_screen import local_text_ocr, ocr_session, scan
from web_preview import OUTPUT, ROOT, reference_catalog


def foreground_package(activities):
    for marker in ("topResumedActivity", "mResumedActivity", "ResumedActivity"):
        for line in activities.splitlines():
            if re.search(rf"\b{marker}\s*[:=]", line):
                match = re.search(r"\bu\d+ ([\w.]+)/", line)
                if match:
                    return match[1]
    return None


def read_live_shop(path, recognize, observation, operators):
    purchase = observation["purchase"]
    numbers, names, _ = scan(path, recognize=recognize, layout=purchase.get("layout"))
    known_gold = purchase.get("gold")
    if isinstance(known_gold, str) and known_gold.isdecimal():
        known_gold = int(known_gold)
    gold = numbers[0]
    if type(known_gold) is int and gold is not None and gold != known_gold:
        gold = None
    elif gold is None and type(known_gold) is int:
        gold = known_gold
    slots = []
    for name, price in zip(names, numbers[2:2 + len(names)], strict=True):
        name = name if name in operators else (name or "").strip(" .。·，,）(（):：")
        slots.append({"name": name, "cost": price} if name in operators
                     and type(price) is int and price > 0 else None)
    purchase.update(gold=gold, slots=slots)


@contextmanager
def phone_shop_reader(operators):
    if sys.platform == "darwin" and not (ROOT / "build/ocr").is_file():
        yield None
        return
    with TemporaryDirectory(prefix="stronghold-live-") as temp, ocr_session() as recognize:
        path = Path(temp) / "frame.png"
        scanner = local_text_ocr(recognize) if recognize else None

        def read(image, observation):
            path.write_bytes(image)
            try:
                read_live_shop(path, scanner, observation, operators)
            finally:
                path.unlink(missing_ok=True)

        yield read


def recognize_frame(image, shop_reader=None, inspect=inspect_png):
    observation = inspect(image)
    if shop_reader and tuple(observation["size"]) == (2400, 1080) and observation["page"] == "shop":
        try:
            shop_reader(image, observation)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            observation["shop_status"] = "unavailable"
    return observation


def records_from_files(paths, shop_reader=None):
    previous = None
    if len({path.resolve() for path in paths}) != len(paths):
        raise ValueError("请按采集顺序传入不同的截图文件")
    for index, path in enumerate(paths, 1):
        current = recognize_frame(path.read_bytes(), shop_reader)
        current.update(file=path.name, frame=index, advice=live_advice(current, previous))
        yield current
        previous = current


def save_record(folder, record, image):
    name = f"{record['frame']:06d}.png"
    path = folder / name
    with path.open("xb") as output:
        output.write(image)
    with (folder / "observations.jsonl").open("a", encoding="utf8") as log:
        print(json.dumps(dict(record, file=name), ensure_ascii=False), file=log)


def observe(device, package, frame, *, run=subprocess.run, inspect=inspect_png, shop_reader=None):
    started = time.monotonic()
    activity = run([*device, "shell", "dumpsys", "activity", "activities"],
                   capture_output=True, check=True, timeout=5)
    if foreground_package(activity.stdout.decode(errors="replace")) != package:
        return {"status": "waiting"}
    captured = time.monotonic()
    image = run([*device, "exec-out", "screencap", "-p"],
                capture_output=True, check=True, timeout=8).stdout
    captured_ms = round((time.monotonic() - captured) * 1000)
    observation = recognize_frame(image, shop_reader, inspect)
    # Discard a frame if an app switch happened during capture or recognition.
    activity = run([*device, "shell", "dumpsys", "activity", "activities"],
                   capture_output=True, check=True, timeout=5)
    if foreground_package(activity.stdout.decode(errors="replace")) != package:
        return {"status": "waiting"}
    return {"status": "active", "image": image, "record": {**observation, "frame": frame,
            "capture_ms": captured_ms, "total_ms": round((time.monotonic() - started) * 1000)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--serial")
    source.add_argument("--png", type=Path, nargs="+", help="replay saved screenshots in capture order")
    parser.add_argument("--record-dir", type=Path, help="save screenshots and JSONL to a new local folder")
    parser.add_argument("--package", default="com.hypergryph.arknights")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    operators = frozenset(reference_catalog()["operators"])
    if args.png:
        if args.record_dir:
            parser.error("--record-dir requires --serial")
        try:
            with phone_shop_reader(operators) as reader:
                for record in records_from_files(args.png, reader):
                    print(json.dumps(record, ensure_ascii=False))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            parser.exit(1, f"{error}\n")
        return
    if not args.serial or args.serial.startswith("-") or not re.fullmatch(r"[\w.]+", args.package):
        parser.error("请提供有效的设备序列号和游戏包名")
    if not OUTPUT.is_file():
        parser.error("请先运行 web_preview.py 构建工作台")
    try:
        device = [adb_path(), "-s", args.serial]
    except ValueError as error:
        parser.error(str(error))
    latest = {"status": "starting"}
    updated = time.monotonic()
    stop = Event()
    previews = {}
    recording_error = False

    def collect():
        nonlocal latest, updated, previews, recording_error
        frame = 0
        previous = None
        record_dir = args.record_dir

        while not stop.is_set():
            try:
                with phone_shop_reader(operators) as shop_reader:
                    while not stop.is_set():
                        snapshot = observe(device, args.package, frame + 1, shop_reader=shop_reader)
                        current = snapshot.get("record")
                        if current is not None:
                            frame += 1
                            current["advice"] = live_advice(current, previous)
                            previews = {**{key: value for key, value in previews.items() if key >= frame - 2},
                                        frame: snapshot["image"]}
                            if record_dir:
                                try:
                                    save_record(record_dir, current, snapshot["image"])
                                except OSError as error:
                                    print(f"停止留档，采集仍在运行：{error}", file=sys.stderr)
                                    recording_error = True
                                    record_dir = None
                        else:
                            previews = {}
                        previous = current
                        latest, updated = snapshot, time.monotonic()
                        stop.wait(0.25 if current is not None else 1)
                        if current and current.get("shop_status") == "unavailable":
                            break
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                previous = None
                previews = {}
                latest, updated = {"status": "unavailable"}, time.monotonic()
                stop.wait(1)

    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            if path == "/":
                self.send_response(302)
                self.send_header("Location", "/previews/assistant-web.html#match")
                self.end_headers()
            elif path == "/api/live":
                snapshot = latest if time.monotonic() - updated < 6 else {"status": "starting"}
                payload = {key: value for key, value in snapshot.items() if key != "image"}
                payload["recording"] = "error" if recording_error else "on" if args.record_dir else "off"
                body = json.dumps(payload, ensure_ascii=False).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif path == "/api/live/preview.png":
                snapshot = latest
                wanted = parse_qs(urlsplit(self.path).query).get("frame", [""])[0]
                current = snapshot.get("record")
                image = (previews.get(int(wanted)) if current and wanted.isascii() and wanted.isdecimal()
                         else snapshot.get("image") if not wanted else None)
                if not image or time.monotonic() - updated >= 6:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(image)))
                self.end_headers()
                self.wfile.write(image)
            else:
                super().do_GET()

        def translate_path(self, request_path):
            path = unquote(urlsplit(request_path).path)
            if path == "/previews/assistant-web.html":
                return str(OUTPUT)
            for prefix, directory in (
                ("/previews/reference-assets/", OUTPUT.parent / "reference-assets"),
                ("/live-deploy-kaigaku/", ROOT / "build/live-deploy-kaigaku"),
                ("/captures/", ROOT / "captures"),
            ):
                name = path.removeprefix(prefix)
                if path.startswith(prefix) and re.fullmatch(r"[\w.-]+\.(?:png|jpe?g|webp)", name, re.I):
                    return str(directory / name)
            return str(OUTPUT.parent / ".missing")

        def log_message(self, format, *values):
            if not urlsplit(self.path).path.startswith("/api/live"):
                super().log_message(format, *values)

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        if args.record_dir:
            try:
                args.record_dir.mkdir()
            except OSError as error:
                parser.error(f"需要新的留档目录：{error}")
        print(f"http://127.0.0.1:{server.server_port}/previews/assistant-web.html#match", flush=True)
        Thread(target=collect, daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()


if __name__ == "__main__":
    main()
