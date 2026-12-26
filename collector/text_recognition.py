"""Reads the text in a picture on this computer: with macOS or Windows itself, or with Tesseract where it is installed."""
from __future__ import annotations

import importlib.util
import io
import shutil
import sys
from typing import Any


def engine() -> str:
    """What would read a picture here: "macos", "windows", "tesseract" or, when nothing can, an empty text."""
    if sys.platform == "darwin" and importlib.util.find_spec("Vision"):
        return "macos"
    if sys.platform == "win32" and _spec("winrt.windows.media.ocr"):
        return "windows"
    return "tesseract" if importlib.util.find_spec("pytesseract") and shutil.which("tesseract") else ""


def _spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def recognize(image: Any) -> tuple[str, str]:
    """Return (status, text). A missing or failing reader is reported, never faked."""
    read = {"macos": _macos, "windows": _windows, "tesseract": _tesseract}.get(engine())
    if read is None:
        return "unavailable", ""
    try:
        return "recognized", read(image).strip()
    except Exception:
        return "failed", ""


def _tesseract(image: Any) -> str:
    import pytesseract  # type: ignore[import-not-found]
    return str(pytesseract.image_to_string(image) or "")


def _macos(image: Any) -> str:
    import objc  # type: ignore[import-not-found]
    import Vision  # type: ignore[import-not-found]
    from Foundation import NSData  # type: ignore[import-not-found]
    file = io.BytesIO()
    image.save(file, format="PNG", compress_level=1)
    with objc.autorelease_pool():
        request = Vision.VNRecognizeTextRequest.alloc().init()
        if request.respondsToSelector_("setAutomaticallyDetectsLanguage:"):  # macOS 13
            request.setAutomaticallyDetectsLanguage_(True)
        data = NSData.dataWithBytes_length_(file.getvalue(), len(file.getvalue()))
        done, error = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, None).performRequests_error_([request], None)
        if not done:
            raise RuntimeError(str(error))
        return "\n".join(str(found.topCandidates_(1)[0].string()) for found in request.results() or [])


def _windows(image: Any) -> str:
    import asyncio

    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap  # type: ignore[import-not-found]
    from winrt.windows.media.ocr import OcrEngine  # type: ignore[import-not-found]
    from winrt.windows.storage.streams import DataWriter  # type: ignore[import-not-found]
    reader = OcrEngine.try_create_from_user_profile_languages()
    if reader is None:
        raise RuntimeError("no language pack for reading text")
    largest = int(OcrEngine.max_image_dimension)
    if max(image.size) > largest:
        image = image.copy()
        image.thumbnail((largest, largest))
    writer = DataWriter()
    writer.write_bytes(image.convert("RGBA").tobytes("raw", "BGRA"))
    bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, *image.size)

    async def read() -> str:
        found = await reader.recognize_async(bitmap)
        return "\n".join(line.text for line in found.lines)

    return asyncio.run(read())
