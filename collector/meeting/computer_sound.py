"""What the computer plays, on macOS and Windows: in a call, the other people. In memory only, like the microphone.

macOS uses ScreenCaptureKit, which gives sound only to apps allowed under Screen & System Audio Recording. No picture is
asked for or received. Windows uses WASAPI loopback, which needs no permission.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from array import array

from .audio import RATE, SAMPLE_BYTES, Buffer, DeviceLost

LAG_SECONDS = 0.5
START_SECONDS = 10.0
RETRY_SECONDS = 5.0  # switching to a headset can take a moment
MAC_PERMISSION = ("macOS does not allow OpenWorkGraph to hear the computer's sound yet. Allow it in System Settings, Privacy & "
                  "Security, Screen & System Audio Recording, then open this window again.")


class _Steady:
    """While nothing plays, the system may send nothing at all. Silence is added then, so that the times stay right."""

    label = "computer sound"

    def __init__(self) -> None:
        self.buffer = Buffer()
        self._given, self._from, self._pace = 0, 0.0, threading.Lock()

    def _begin(self) -> None:
        self._given, self._from = 0, time.monotonic()

    def _add(self, sound: bytes) -> None:
        with self._pace:
            self.buffer.add(sound)
            self._given += len(sound)

    def _fill(self) -> None:
        with self._pace:
            due = int((time.monotonic() - self._from - LAG_SECONDS) * RATE) * SAMPLE_BYTES - self._given
            if due > 0:
                self.buffer.add(bytes(due))
                self._given += due


# --- Windows --------------------------------------------------------------------------------------------------

CONSOLE, COMMUNICATIONS = 0, 2  # the default output, and the default output for calls, often a headset
_ENUMERATOR = "BCDE0395-E52F-467C-8E3D-C4579291692E", "A95664D2-9614-4F35-A746-DE8DB63617E6"
_CLIENT, _CAPTURE = "1CB9AD4C-DBFA-4C32-B178-C2F568A703B2", "C8ADBD64-E71E-48A0-A4DE-185C395CD317"
_LOOPBACK, _CONVERT, _QUALITY, _SILENT = 0x00020000, 0x80000000, 0x08000000, 2


class _Format(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", ctypes.c_uint16), ("channels", ctypes.c_uint16), ("rate", ctypes.c_uint32),
                ("bytes_per_second", ctypes.c_uint32), ("block", ctypes.c_uint16), ("bits", ctypes.c_uint16),
                ("extra", ctypes.c_uint16)]


class _Com:
    """One COM object: call(index in its table of functions, arguments)."""

    def __init__(self, pointer: ctypes.c_void_p) -> None:
        self._pointer = pointer

    def call(self, index: int, *arguments) -> None:
        table = ctypes.cast(self._pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        kinds = [type(argument) if isinstance(argument, ctypes._SimpleCData) else ctypes.c_void_p for argument in arguments]
        function = ctypes.WINFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, *kinds)(table[index])
        if (code := function(self._pointer, *arguments)) < 0:
            raise OSError(f"0x{code & 0xFFFFFFFF:08X}")

    def get(self, index: int, *arguments) -> _Com:
        found = ctypes.c_void_p()
        self.call(index, *arguments, ctypes.byref(found))
        return _Com(found)

    def release(self) -> None:
        pointer, self._pointer = self._pointer, None
        if pointer:
            table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            ctypes.WINFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)(table[2])(pointer)


def _guid(text: str):
    import uuid
    return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)


def _output(role: int) -> tuple[str, _Com]:
    """(its lasting name, the device) of the default output for ``role``. Raises OSError when there is none."""
    ole = ctypes.WinDLL("ole32")
    pointer = ctypes.c_void_p()
    code = ole.CoCreateInstance(_guid(_ENUMERATOR[0]), None, ctypes.c_uint32(23), _guid(_ENUMERATOR[1]), ctypes.byref(pointer))
    if code < 0:
        raise OSError(f"0x{code & 0xFFFFFFFF:08X}")
    devices = _Com(pointer)
    try:
        device = devices.get(4, ctypes.c_int32(0), ctypes.c_int32(role))
    finally:
        devices.release()
    name = ctypes.c_wchar_p()
    try:
        device.call(5, ctypes.byref(name))
        return str(name.value), device
    except OSError:
        device.release()
        raise
    finally:
        ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
        ole.CoTaskMemFree(ctypes.cast(name, ctypes.c_void_p))


def _in_com(work):
    """Run ``work`` on a thread of its own, so that no other part of the window has to know about COM."""
    result: list = []

    def run() -> None:
        ctypes.WinDLL("ole32").CoInitializeEx(None, ctypes.c_uint32(0))
        try:
            result.append(work())
        except OSError:
            pass
        finally:
            ctypes.WinDLL("ole32").CoUninitialize()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(START_SECONDS)
    return result[0] if result else None


def _output_name(role: int) -> str:
    name, device = _output(role)
    device.release()
    return name


class WindowsSound(_Steady):
    """The default output for one role. Follows the person to another output, such as a headset they plug in."""

    def __init__(self, role: int = CONSOLE) -> None:
        super().__init__()
        self._role, self._stop, self._thread, self._heard_at = role, threading.Event(), None, 0.0

    @staticmethod
    def find() -> list[WindowsSound]:
        usual, calls = (_in_com(lambda role=role: _output_name(role)) for role in (CONSOLE, COMMUNICATIONS))
        return [WindowsSound(role) for role, name in ((CONSOLE, usual), (COMMUNICATIONS, calls if calls != usual else None)) if name]

    def open(self) -> None:
        self._stop, ready = threading.Event(), threading.Event()
        self._begin()
        self._thread = threading.Thread(target=self._run, args=(self._stop, ready), daemon=True)
        self._thread.start()
        if not ready.wait(START_SECONDS):
            self.close()
            raise DeviceLost

    def _run(self, stop: threading.Event, ready: threading.Event) -> None:
        ole = ctypes.WinDLL("ole32")
        ole.CoInitializeEx(None, ctypes.c_uint32(0))
        self._heard_at = time.monotonic()
        try:
            while not stop.is_set():
                try:
                    self._listen(stop, ready)
                except OSError:
                    if not ready.is_set() or time.monotonic() - self._heard_at > RETRY_SECONDS:
                        return  # working() is then False
                    stop.wait(0.3)
        finally:
            ole.CoUninitialize()

    def _listen(self, stop: threading.Event, ready: threading.Event) -> None:
        """Until told to stop, or until another output became the default."""
        held: list[_Com] = []
        try:
            name, device = _output(self._role)
            held.append(device)
            client = device.get(3, _guid(_CLIENT), ctypes.c_uint32(23), None)
            held.append(client)
            shape = _Format(1, 1, RATE, RATE * SAMPLE_BYTES, SAMPLE_BYTES, 16, 0)
            client.call(3, ctypes.c_int32(0), ctypes.c_uint32(_LOOPBACK | _CONVERT | _QUALITY), ctypes.c_int64(10_000_000),
                        ctypes.c_int64(0), ctypes.byref(shape), None)
            capture = client.get(14, _guid(_CAPTURE))
            held.append(capture)
            client.call(10)
            ready.set()
            look = time.monotonic() + 1
            while not stop.wait(0.05):
                self._drain(capture, stop)
                self._heard_at = time.monotonic()
                if time.monotonic() >= look:
                    look = time.monotonic() + 1
                    if _output_name(self._role) != name:
                        return
        finally:
            if len(held) > 1:
                try:
                    held[1].call(11)
                except OSError:
                    pass
            for one in reversed(held):
                one.release()

    def _drain(self, capture: _Com, stop: threading.Event) -> None:
        data, frames, flags = ctypes.c_void_p(), ctypes.c_uint32(), ctypes.c_uint32()
        while not stop.is_set():
            capture.call(5, ctypes.byref(frames))
            if not frames.value:
                return
            capture.call(3, ctypes.byref(data), ctypes.byref(frames), ctypes.byref(flags), None, None)
            size = frames.value * SAMPLE_BYTES
            sound = bytes(size) if flags.value & _SILENT or not data.value else ctypes.string_at(data.value, size)
            capture.call(4, frames)
            self._add(sound)

    def working(self) -> bool:
        if self._thread is None or not self._thread.is_alive():
            return False
        self._fill()
        return True

    def close(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(2)


# --- macOS ----------------------------------------------------------------------------------------------------

_listener_class = None


def _listener():
    """The Objective-C object that receives the sound. Its class can be made only once in a program."""
    global _listener_class
    if _listener_class is None:
        import objc
        import ScreenCaptureKit  # noqa: F401  (its protocols must be known before the class is made)
        from Foundation import NSObject

        class OpenWorkGraphListener(NSObject, protocols=[objc.protocolNamed("SCStreamOutput"), objc.protocolNamed("SCStreamDelegate")]):
            def stream_didOutputSampleBuffer_ofType_(self, _stream, sample, _kind):
                owner = self.owner  # it can be taken away while sound arrives
                if owner is not None:
                    owner.receive(sample)

            def stream_didStopWithError_(self, _stream, _error):
                owner = self.owner
                if owner is not None:
                    owner.ended = True

        _listener_class = OpenWorkGraphListener
    return _listener_class.alloc().init()


def _wait(start) -> list:
    """Call something that answers later, and wait for the answer."""
    done, answer = threading.Event(), []

    def finished(*values) -> None:
        answer.extend(values)
        done.set()

    start(finished)
    if not done.wait(START_SECONDS):
        raise DeviceLost
    return answer


class MacSound(_Steady):
    def __init__(self) -> None:
        super().__init__()
        self._stream = self._listener = None
        self.ended = False

    @staticmethod
    def find() -> list[MacSound]:
        try:
            import CoreMedia  # noqa: F401
            import ScreenCaptureKit  # noqa: F401
        except ImportError:
            return []
        return [MacSound()]

    def open(self) -> None:
        import CoreMedia
        import Quartz
        import ScreenCaptureKit as kit

        if not Quartz.CGPreflightScreenCaptureAccess():
            Quartz.CGRequestScreenCaptureAccess()  # macOS asks, or shows the setting. It counts from the next start.
            raise DeviceLost(MAC_PERMISSION)
        self.ended = False
        content, error = _wait(lambda done: kit.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(False, False, done))
        if error is not None or content is None or not content.displays():
            raise DeviceLost
        wanted = kit.SCStreamConfiguration.alloc().init()
        wanted.setCapturesAudio_(True)
        wanted.setExcludesCurrentProcessAudio_(True)
        wanted.setSampleRate_(RATE)
        wanted.setChannelCount_(1)
        # A picture cannot be turned off, so ask for almost none. Nobody is registered to receive it.
        wanted.setWidth_(2)
        wanted.setHeight_(2)
        wanted.setMinimumFrameInterval_(CoreMedia.CMTimeMake(60, 1))
        everything = kit.SCContentFilter.alloc().initWithDisplay_excludingWindows_(content.displays()[0], [])
        listener = _listener()
        listener.owner = self
        stream = kit.SCStream.alloc().initWithFilter_configuration_delegate_(everything, wanted, listener)
        added, _error = stream.addStreamOutput_type_sampleHandlerQueue_error_(listener, kit.SCStreamOutputTypeAudio, None, None)
        self._listener, self._stream = listener, stream
        self._begin()
        try:
            if not added or _wait(stream.startCaptureWithCompletionHandler_)[0] is not None:
                raise DeviceLost
        except DeviceLost:
            self.close()
            raise

    def receive(self, sample) -> None:
        try:  # around everything: macOS ends the whole program when an error leaves this method
            import CoreMedia

            block = CoreMedia.CMSampleBufferGetDataBuffer(sample)
            if block is None:
                return
            status, sound = CoreMedia.CMBlockBufferCopyDataBytes(block, 0, CoreMedia.CMBlockBufferGetDataLength(block), None)
            if status == 0:
                loud = array("f", bytes(sound))
                self._add(array("h", (int(max(-1.0, min(1.0, value)) * 32767) for value in loud)).tobytes())
        except Exception:
            self.ended = True  # never go on as if it still hears something

    def working(self) -> bool:
        if self._stream is None or self.ended:
            return False
        self._fill()
        return True

    def close(self) -> None:
        stream, self._stream = self._stream, None
        listener, self._listener = self._listener, None
        if listener is not None:
            listener.owner = None  # sound that still arrives is dropped
        if stream is not None:
            try:
                _wait(stream.stopCaptureWithCompletionHandler_)
            except DeviceLost:
                pass


def find() -> list:
    """The sources for this computer's own sound. Empty where that does not work."""
    if sys.platform == "darwin":
        return MacSound.find()
    if sys.platform == "win32":
        return WindowsSound.find()
    from .audio import ComputerSound
    monitor = ComputerSound.find()
    return [ComputerSound(monitor)] if monitor else []
