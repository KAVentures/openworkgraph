"""The text a window shows, through the accessibility interface of macOS and Windows.

A read is short on purpose: a program answers these questions on the thread that draws its window, so long reads would
make it stutter. Password fields are never asked for their text.
"""
from __future__ import annotations

import os
import sys
import time
from typing import Any, Callable, Protocol

from collector.clipboard.systems import Unsupported

MAX_SECONDS = 1.0
MAX_PARTS = 1_500
MAX_CHARS = 8_000


class Tree(Protocol):
    def root(self) -> Any:
        """The window in front, or None."""

    def refused(self, part: Any) -> bool:
        """Password fields, hidden parts, menus and buttons: neither they nor anything in them is read."""

    def text(self, part: Any) -> str: ...

    def parts(self, part: Any) -> list[Any]: ...


def collect(tree: Tree, *, clock: Callable[[], float] = time.monotonic) -> tuple[str, bool]:
    """(text, complete). Stops at the first limit reached. A part that cannot be checked is left out."""
    start, root = clock(), tree.root()
    waiting, lines, size, seen = [root] if root is not None else [], [], 0, 0
    while waiting:
        if seen >= MAX_PARTS or clock() - start > MAX_SECONDS:
            return "\n".join(lines), False
        part, seen = waiting.pop(), seen + 1
        try:
            if tree.refused(part):
                continue
            line = " ".join(tree.text(part).split(" ")).strip()
            inside = tree.parts(part)
        except Exception:
            continue
        if line and (not lines or line != lines[-1]):
            if size + len(line) + 1 > MAX_CHARS:
                lines.append(line[:max(0, MAX_CHARS - size - 1)])
                return "\n".join(lines).strip(), False
            lines.append(line)
            size += len(line) + 1
        waiting.extend(reversed(inside))
    return "\n".join(lines), True


def open_tree() -> Tree:
    if sys.platform == "darwin":
        return MacTree()
    if os.name == "nt":
        return WindowsTree()
    raise Unsupported("Reading text in desktop apps works on Mac and Windows only.")


class MacTree:
    SKIP = {"AXMenuBar", "AXMenu", "AXMenuItem", "AXToolbar", "AXScrollBar", "AXButton", "AXPopUpButton", "AXMenuButton",
            "AXImage", "AXSplitter"}
    FIELDS = {"AXTextField", "AXTextArea", "AXComboBox"}

    def __init__(self, ax=None, workspace=None) -> None:
        if ax is None:
            import ApplicationServices as ax  # type: ignore
        if workspace is None:
            from AppKit import NSWorkspace  # type: ignore
            workspace = NSWorkspace.sharedWorkspace()
        self._ax, self._workspace = ax, workspace

    def _get(self, part: Any, name: str) -> Any:
        status, value = self._ax.AXUIElementCopyAttributeValue(part, name, None)
        return value if status == 0 else None

    def root(self) -> Any:
        if not self._ax.AXIsProcessTrusted():
            raise PermissionError
        app = self._ax.AXUIElementCreateApplication(int(self._workspace.frontmostApplication().processIdentifier()))
        self._ax.AXUIElementSetMessagingTimeout(app, 0.5)
        return self._get(app, "AXFocusedWindow")

    def refused(self, part: Any) -> bool:
        role = self._get(part, "AXRole")
        kinds = {str(role), str(self._get(part, "AXSubrole"))}
        return not role or "AXSecureTextField" in kinds or bool(kinds & self.SKIP) or bool(self._get(part, "AXHidden"))

    def text(self, part: Any) -> str:
        role = str(self._get(part, "AXRole"))
        if role in self.FIELDS:
            return _labelled(self._get(part, "AXTitle") or self._get(part, "AXDescription"), self._shown(part))
        if role in {"AXStaticText", "AXHeading"}:
            return str(self._get(part, "AXValue") or self._get(part, "AXTitle") or "")
        return str(self._get(part, "AXTitle") or "") if role == "AXLink" else ""

    def _shown(self, part: Any) -> str:
        """Only the visible part of a long text, when the app can say which part that is."""
        where = self._get(part, "AXVisibleCharacterRange")
        if where is not None:
            status, value = self._ax.AXUIElementCopyParameterizedAttributeValue(part, "AXStringForRange", where, None)
            if status == 0 and value is not None:
                return str(value)
        value = self._get(part, "AXValue")
        return value[:MAX_CHARS] if isinstance(value, str) else ""

    def parts(self, part: Any) -> list[Any]:
        for name in ("AXVisibleRows", "AXVisibleChildren", "AXChildren"):
            if found := self._get(part, name):
                return list(found)[:MAX_PARTS]
        return []


class WindowsTree:
    SKIP = {"MenuBarControl", "MenuControl", "MenuItemControl", "ToolBarControl", "ScrollBarControl", "TitleBarControl",
            "ButtonControl", "SplitButtonControl", "ImageControl", "SeparatorControl", "ThumbControl", "ToolTipControl"}
    NAMED = {"TextControl", "HyperlinkControl", "ListItemControl", "DataItemControl", "TreeItemControl",
             "HeaderItemControl", "CheckBoxControl", "RadioButtonControl"}
    FIELDS = {"EditControl", "ComboBoxControl"}

    def __init__(self, auto=None) -> None:
        if auto is None:
            import uiautomation as auto  # type: ignore
        self._auto = auto

    def root(self) -> Any:
        return self._auto.GetForegroundControl()

    def refused(self, part: Any) -> bool:
        return bool(part.IsPassword or part.IsOffscreen) or part.ControlTypeName in self.SKIP

    def text(self, part: Any) -> str:
        kind = part.ControlTypeName
        if kind == "DocumentControl":
            return self._shown(part)
        if kind in self.FIELDS:
            shown = self._shown(part)
            if not shown and (value := part.GetPattern(self._auto.PatternId.ValuePattern)):
                shown = str(value.Value or "")[:MAX_CHARS]
            return _labelled(part.Name, shown)
        return str(part.Name or "") if kind in self.NAMED else ""

    def _shown(self, part: Any) -> str:
        pattern = part.GetPattern(self._auto.PatternId.TextPattern)
        return "\n".join(str(piece.GetText(MAX_CHARS)) for piece in pattern.GetVisibleRanges()) if pattern else ""

    def parts(self, part: Any) -> list[Any]:
        # A field or document has given its text already. Reading its parts would repeat it.
        if part.ControlTypeName in self.FIELDS or part.ControlTypeName == "DocumentControl" and self._shown(part).strip():
            return []
        found, child = [], part.GetFirstChildControl()
        while child is not None and len(found) < MAX_PARTS:
            found.append(child)
            child = child.GetNextSiblingControl()
        return found


def _labelled(label: Any, value: str) -> str:
    label, value = str(label or "").strip(), value.strip()
    return f"{label}: {value}" if label and value and label != value else value
