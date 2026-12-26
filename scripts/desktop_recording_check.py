"""Record known work with the real recorder on a Mac or Windows PC and report what was caught.

Made for a throwaway test machine: it opens documents, moves the mouse, clicks and types, and it writes to this
checkout's own data folder. Do not run it on a computer you use.

    python scripts/desktop_recording_check.py --yes-this-is-a-throwaway-machine --out report.json

The recorder and server are the ones the app starts. Each document is opened in Notepad or TextEdit, and the system is
asked separately whether it really came to the front, so a visit that never happened is not counted as missed.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
MAC = sys.platform == "darwin"
APP = "TextEdit" if MAC else "Notepad"
DATA = ROOT / "data" / "live"
SECRET_WORD = "Zebrafinch"  # typed, so it must only be in text the person chose to save


def front() -> tuple[str, str]:
    """Ask the system itself, not OpenWorkGraph's own code."""
    if MAC:
        script = ('tell application "System Events" to tell (first process whose frontmost is true) to '
                  'return name & "|" & (name of front window)')
        try:
            done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            return "", ""
        app, _, title = done.stdout.strip().partition("|")
        return app, title
    import win32gui
    return APP, win32gui.GetWindowText(win32gui.GetForegroundWindow())


def bring_forward(path: Path) -> float | None:
    """Open or raise the document. Returns when it was first seen in front."""
    if MAC:
        subprocess.run(["open", "-a", APP, str(path)], check=False, timeout=30)
    else:
        import win32api
        import win32con
        import win32gui
        found: list[int] = []
        win32gui.EnumWindows(lambda h, _: found.append(h) if path.stem in win32gui.GetWindowText(h) else None, None)
        if not found:
            subprocess.Popen(["notepad.exe", str(path)])
        else:
            win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)  # Windows lets a program raise a window only after input
            win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
            try:
                win32gui.SetForegroundWindow(found[0])
            except Exception as exc:
                print("could not raise the window:", exc)
    end = time.time() + 12
    while time.time() < end:
        if path.stem in front()[1]:
            return time.time()
        time.sleep(0.1)
    print("never came to the front:", path.stem, "| in front:", front())
    return None


def window_box() -> tuple[int, int, int, int]:
    if MAC:
        script = ('tell application "System Events" to tell process "TextEdit" to '
                  'return (position of front window) & (size of front window)')
        done = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10)
        x, y, w, h = (int(v) for v in done.stdout.split(","))
        return x, y, w, h
    import win32gui
    left, top, right, bottom = win32gui.GetWindowRect(win32gui.GetForegroundWindow())
    return left, top, right - left, bottom - top


def processes() -> list:
    import psutil
    ours = []
    for process in psutil.process_iter(["cmdline"]):
        line = " ".join(process.info["cmdline"] or [])
        if any(name in line for name in ("server.enterprise_runner", "collector.secure", "collector.window_text")):
            ours.append((next(p for p in line.split() if p.startswith(("server.", "collector."))), process))
    return ours


def used(seconds: float) -> dict[str, dict[str, float]]:
    before = {p.pid: sum(p.cpu_times()[:2]) for _, p in processes()}
    started = time.time()
    time.sleep(seconds)
    out: dict[str, dict[str, float]] = {}
    for name, process in processes():
        if process.pid in before:
            cpu = 100 * (sum(process.cpu_times()[:2]) - before[process.pid]) / (time.time() - started)
            row = out.setdefault(name, {"cpu_percent_of_one_core": 0.0, "memory_mb": 0.0})
            row["cpu_percent_of_one_core"] += round(cpu, 1)
            row["memory_mb"] += round(process.memory_info().rss / 1e6)
    return out


def events() -> list[dict]:
    found = []
    for path in DATA.glob("*.db"):
        try:
            with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as db:
                db.row_factory = sqlite3.Row
                found += [dict(row) for row in db.execute("SELECT * FROM events")]
        except sqlite3.Error:
            continue
    return found


def stamp(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes-this-is-a-throwaway-machine", action="store_true", required=True)
    parser.add_argument("--out", type=Path, default=Path("report.json"))
    args = parser.parse_args()
    work = args.out.resolve().parent / "documents"
    work.mkdir(parents=True, exist_ok=True)
    names = ["Order Ada 4711", "Quote Birch 52", "Invoice Cedar 903", "Report Delta 6", "Memo Elm 77", "Plan Fir 12"]
    docs = [work / f"{name}.txt" for name in names]
    for doc in docs:
        doc.write_text(f"{doc.stem}\nThe customer asked for delivery on Friday.\n", encoding="utf-8")

    from collector.permissions import sensor_permissions
    report: dict = {"system": sys.platform, "permissions": sensor_permissions()}
    os.environ.update(WORKFLOW_OBSERVER_DATA=str(DATA), WORKFLOW_OBSERVER_AUTH_DIR=str(ROOT / "data" / "auth"))
    log = open(args.out.with_suffix(".log"), "w", encoding="utf-8")
    app = subprocess.Popen([sys.executable, "-u", "apps/desktop/start.py", "--mode", "observe", "--no-open-dashboard"],
                           cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUTF8": "1"})
    from pynput import keyboard, mouse
    pointer, keys = mouse.Controller(), keyboard.Controller()
    try:
        end = time.time() + 90
        while not any(name.startswith("collector.secure_worker") for name, _ in processes()) and time.time() < end:
            time.sleep(1)
        time.sleep(12)

        # 1. Visits of 6, 3 and 1 second.
        visits = []
        for seconds in (6, 3, 1):
            for doc in docs:
                began = bring_forward(doc)
                if began:
                    time.sleep(seconds)
                    visits.append({"document": doc.stem, "began": began, "seconds": seconds, "ended": time.time()})
        # 2. Clicks and typing in one document.
        report["work"] = {}
        if bring_forward(docs[0]):
            time.sleep(3)
            x, y, w, h = window_box()
            clicked = []
            for step in range(8):
                pointer.position = (x + w // 2, y + h // 2 + 6 * step)
                time.sleep(0.3)
                pointer.click(mouse.Button.left)
                clicked.append(time.time())
                time.sleep(0.8)
            keys.type(f" {SECRET_WORD} is ready")
            time.sleep(4)
            report["work"] = {"clicks_made": len(clicked), "from": clicked[0], "to": time.time()}
        report["use_while_idle"] = used(15)

        # 3. Text in the chosen app, then full screen capture, each switched on the way Privacy does it.
        from server import captured_content, screen_capture_settings
        captured_content.set_policy({"window_text": {"enabled": True, "acknowledged": True,
                                                     "apps": [APP, "Notepad.exe", "notepad.exe"][: 1 if MAC else 2]}})
        time.sleep(8)
        for doc in docs[:3]:
            bring_forward(doc)
            time.sleep(8)
        try:
            saved = captured_content.list_items()
            report["app_text"] = {
                "documents_read": sorted({name for name in names[:3] for item in saved if name in str(item["text"])}),
                "typed_word_in_it": any(SECRET_WORD in str(item["text"]) for item in saved), "items": len(saved)}
        except Exception as exc:
            report["app_text"] = {"error": f"{type(exc).__name__}: {exc}"}
        screen_capture_settings.update({"mode": "full", "acknowledge": screen_capture_settings.ACK_VERSION})
        time.sleep(4)
        folder_before = {p: p.stat().st_size for p in DATA.rglob("*.jpg")}
        for doc in docs[:3]:
            bring_forward(doc)
            time.sleep(6)
        report["use_with_screen_capture"] = used(20)
        pictures = [p for p in DATA.rglob("*.jpg") if p not in folder_before]
        report["screen_capture"] = {"pictures": len(pictures),
                                    "average_kb": round(sum(p.stat().st_size for p in pictures) / 1000 / max(1, len(pictures)))}
        if pictures:
            from PIL import Image
            colours = Image.open(pictures[-1]).convert("L").getextrema()
            report["screen_capture"]["not_blank"] = colours[1] - colours[0] > 40
            (args.out.parent / "example.jpg").write_bytes(pictures[-1].read_bytes())
        screen_capture_settings.update({"mode": "off"})
        bring_forward(docs[5])
        time.sleep(6)
    finally:
        app.terminate()
        try:
            app.wait(timeout=20)
        except subprocess.TimeoutExpired:
            app.kill()
        for _, process in processes():
            process.kill()
        log.close()

    rows = events()
    spans = [r for r in rows if r.get("event_type") == "focus_span"]
    report["events"] = {}
    for row in rows:
        report["events"][row["event_type"]] = report["events"].get(row["event_type"], 0) + 1
    report["apps_seen"] = sorted({str(r["app"]) for r in rows})[:20]
    report["visits"] = {}
    for seconds in (6, 3, 1):
        mine = [v for v in visits if v["seconds"] == seconds]
        caught, late = 0, []
        for visit in mine:
            near = []
            for span in spans:
                if visit["document"] not in str(span.get("window_title")):
                    continue
                start = datetime.fromisoformat(str(span["observed_at"]).replace("Z", "+00:00")).timestamp()
                if visit["began"] - 3 <= start <= visit["ended"] + 1:
                    near.append(start)
            if near:
                caught += 1
                late.append(round(min(near) - visit["began"], 1))
        report["visits"][f"{seconds}_seconds"] = {"made": len(mine), "caught": caught, "seconds_late": late}
    span = report["work"]
    if span:
        inside = [r for r in rows if stamp(span["from"] - 1) <= str(r["observed_at"]).replace("Z", "+00:00") <= stamp(span["to"])]
        report["work"]["clicks_caught"] = sum(r["event_type"] == "screen_click" for r in inside)
        report["work"]["clicks_with_a_target"] = sum(
            '"target": {' in str(r.get("metadata") or r.get("metadata_json")) for r in inside if r["event_type"] == "screen_click")
    dump = json.dumps(rows, default=str)
    report["typed_word_in_activity"] = SECRET_WORD in dump
    report["example_span"] = {k: v for k, v in (spans[len(spans) // 2] if spans else {}).items() if v not in (None, "")}
    args.out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
