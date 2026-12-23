"""A small real X11 app for tests: it owns the clipboard and prints every format it is asked for.

Reads one JSON command a line: {"text": ..., "targets": [...], "title": ...}. Not a test module.
"""
from __future__ import annotations

import ctypes
import json
import os
import select
import sys

x = ctypes.CDLL("libX11.so.6")
P, L, N = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int


class Request(ctypes.Structure):
    _fields_ = [("type", N), ("serial", L), ("send_event", N), ("display", P), ("owner", L), ("requestor", L),
                ("selection", L), ("target", L), ("property", L), ("time", L)]


class Answer(ctypes.Structure):
    _fields_ = [("type", N), ("serial", L), ("send_event", N), ("display", P), ("requestor", L),
                ("selection", L), ("target", L), ("property", L), ("time", L)]


class Event(ctypes.Union):
    _fields_ = [("type", N), ("request", Request), ("answer", Answer), ("pad", ctypes.c_long * 24)]


for name, result, arguments in (
        ("XOpenDisplay", P, [ctypes.c_char_p]), ("XDefaultRootWindow", L, [P]),
        ("XCreateSimpleWindow", L, [P, L, N, N, N, N, N, L, L]), ("XInternAtom", L, [P, ctypes.c_char_p, N]),
        ("XGetAtomName", ctypes.c_char_p, [P, L]), ("XSetSelectionOwner", N, [P, L, L, L]),
        ("XChangeProperty", N, [P, L, L, L, N, N, P, N]), ("XSendEvent", N, [P, L, N, ctypes.c_long, P]),
        ("XPending", N, [P]), ("XNextEvent", N, [P, P]), ("XFlush", N, [P]), ("XConnectionNumber", N, [P]),
        ("XMapWindow", N, [P, L])):
    getattr(x, name).restype, getattr(x, name).argtypes = result, arguments

display = x.XOpenDisplay(None)
root = x.XDefaultRootWindow(display)
window = x.XCreateSimpleWindow(display, root, 0, 0, 100, 100, 0, 0, 0)
x.XMapWindow(display, window)


def atom(name: str) -> int:
    return x.XInternAtom(display, name.encode(), 0)


def numbers(target: int, name: str, kind: str, values: list[int]) -> None:
    data = (L * len(values))(*values)
    x.XChangeProperty(display, target, atom(name), atom(kind), 32, 0, data, len(values))


def text(target: int, name: int, value: str) -> None:
    data = value.encode()
    x.XChangeProperty(display, target, name, atom("UTF8_STRING"), 8, 0, data, len(data))


numbers(window, "_NET_WM_PID", "CARDINAL", [os.getpid()])
numbers(root, "_NET_ACTIVE_WINDOW", "WINDOW", [window])
numbers(root, "_NET_SUPPORTED", "ATOM", [atom("_NET_ACTIVE_WINDOW")])
text(window, atom("_NET_WM_NAME"), "Launch plan")
current: dict = {}
event = Event()
print("ready", flush=True)
while True:
    x.XFlush(display)
    if not x.XPending(display):
        ready = select.select([0, x.XConnectionNumber(display)], [], [], 5)[0]
        if 0 in ready:
            line = sys.stdin.readline()
            if not line:
                break
            current = json.loads(line)
            text(window, atom("_NET_WM_NAME"), current.get("title", "Launch plan"))
            x.XSetSelectionOwner(display, atom("CLIPBOARD"), window, 0)
            x.XFlush(display)
            print("copied", flush=True)
            continue
    while x.XPending(display):
        x.XNextEvent(display, ctypes.byref(event))
        if event.type != 30:  # SelectionRequest
            continue
        asked = event.request
        name = x.XGetAtomName(display, asked.target).decode()
        print("asked " + name, flush=True)
        if current.get("silent"):
            continue
        done = asked.property
        if name == "TARGETS":
            numbers(asked.requestor, x.XGetAtomName(display, asked.property).decode(), "ATOM",
                    [atom(target) for target in current["targets"]])
        elif name in current["targets"]:
            text(asked.requestor, asked.property, current["text"])
        else:
            done = 0
        reply = Event()
        reply.answer = Answer(31, 0, 1, display, asked.requestor, asked.selection, asked.target, done, asked.time)
        x.XSendEvent(display, asked.requestor, 0, 0, ctypes.byref(reply))
