"""Reads the text in screen pictures beside the recorder, so that recording never waits for it.

Only the newest picture waits: when pictures come faster than they can be read, older ones are left unread.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any, Callable

from shared.work_text_context import cut_at_word

from .text_recognition import recognize

MAX_CHARS = 8_000
REST_SECONDS = 1.0  # between two pictures, so that reading never keeps a processor busy


class ScreenReader:
    def __init__(self, save: Callable[[dict[str, Any]], Any], *, read: Callable[[Any], tuple[str, str]] = recognize) -> None:
        self._save, self._read = save, read
        self._ready, self._waiting, self._last = threading.Condition(), None, b""
        self._thread: threading.Thread | None = None

    def add(self, manifest: dict[str, Any], app: str, title: str) -> None:
        with self._ready:
            self._waiting = (manifest, app, title)
            self._ready.notify()
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="owg-screen-text", daemon=True)
                self._thread.start()

    def _run(self) -> None:
        while True:
            with self._ready:
                self._ready.wait_for(lambda: self._waiting is not None)
                work, self._waiting = self._waiting, None
            try:
                self.handle(*work)
            except Exception:  # a picture that was deleted meanwhile, or a full disk: the next one may work
                pass
            time.sleep(REST_SECONDS)

    def handle(self, manifest: dict[str, Any], app: str, title: str) -> None:
        from PIL import Image
        status, texts = "failed", []
        for item in manifest["images"]:
            with Image.open(item["path"]) as image:
                status, text = self._read(image.convert("RGB"))
            if text:
                texts.append(f"[monitor {item['monitor']}]\n{text}" if manifest["monitor_count"] > 1 else text)
        body = "\n\n".join(texts)
        if not keep_text(manifest, status, body) or not body:
            return
        mark = hashlib.sha256(body.encode("utf-8", "replace")).digest()
        if mark != self._last:
            self._save({"kind": "screen_text", "text": cut_at_word(body, MAX_CHARS), "started_at": manifest["captured_at"],
                        "source_app": app, "source_title": title})
            self._last = mark  # only now: when it could not be sent, the next picture with the same text tries again


def keep_text(manifest: dict[str, Any], status: str, body: str) -> bool:
    """Write the text beside its picture. False when the picture was deleted while it was read."""
    folder, capture = Path(manifest["images"][0]["path"]).parent, manifest["event_id"]
    record, text = folder / f"{capture}.json", folder / f"{capture}.txt"
    if not record.exists():
        return False
    if body:
        text.write_text(body, encoding="utf-8")
    # In place: the event about this window, written later, tells whether text was read.
    manifest.update(ocr_status=status, text_path=str(text) if body else None, text_characters=len(body))
    if not record.exists():
        text.unlink(missing_ok=True)
        return False
    record.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return True
