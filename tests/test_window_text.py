"""Text in desktop apps: only chosen apps, never password fields, short reads, off by default.

Windows is tested with a real window. macOS is tested with a stand-in for its accessibility interface.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from collector.clipboard.client import ServerGone
from collector.clipboard.supervise import WindowTextSupervisor
from collector.window_text import systems, watch
from tests.test_captured_content import item, on, refused, store  # noqa: F401  (store is a fixture)

BOOKS = SimpleNamespace(app="Books", title="Invoice 118")
NOTES = SimpleNamespace(app="Notes", title="Diary")


def rules(*apps, enabled=True, recording=True):
    return {"window_text": {"enabled": enabled, "apps": list(apps)}, "recording": recording}


class Client:
    def __init__(self, *policies):
        self.policies, self.saved = list(policies), []

    def policy(self):
        if self.policies[0] is None:
            raise ServerGone("gone")
        return self.policies.pop(0) if len(self.policies) > 1 else self.policies[0]

    def save(self, payload):
        self.saved.append(payload)
        return "saved"


def watched(client, windows, reads, seconds=6.0):
    """Run with one window per half second, the last one for the rest of the time."""
    now, lines, count = [0.0], [], [0]

    def sleep(length):
        now[0] += length
        if now[0] > seconds:
            client.policies = [None]

    def read():
        count[0] += 1
        found = reads.pop(0) if len(reads) > 1 else reads[0]
        if isinstance(found, Exception):
            raise found
        return found

    with pytest.raises(ServerGone):
        watch.run(read, client, lambda: windows.pop(0) if len(windows) > 1 else windows[0], report=lines.append,
                  sleep=sleep, clock=lambda: now[0])
    return count[0], lines


def test_a_chosen_app_is_read_once_it_stays_in_front():
    client = Client(rules("books"))
    count, _ = watched(client, [BOOKS], [("Total: 1,200", True)])
    assert count == 1
    saved = client.saved[0]
    assert (saved["kind"], saved["text"], saved["source_app"], saved["source_title"]) == (
        "window_text", "Total: 1,200", "Books", "Invoice 118")


@pytest.mark.parametrize("policy, windows", [
    (rules("Books"), [NOTES]), (rules(), [BOOKS]), (rules("Books", recording=False), [BOOKS]),
    (rules("Books"), [BOOKS, NOTES, BOOKS, NOTES]),
    (rules("Books"), [SimpleNamespace(app="Books", title="")]), (rules("Books"), [SimpleNamespace(app="Unknown", title="x")])])
def test_nothing_else_is_ever_read(policy, windows):
    client = Client(policy)
    assert watched(client, windows, [("secret", True)])[0] == 0 and client.saved == []


def test_the_choice_is_asked_again_right_before_reading():
    client = Client(rules("Books"), rules("Books"), rules())
    assert watched(client, [BOOKS], [("secret", True)], seconds=2.4)[0] == 0


def test_the_same_text_is_saved_once_and_slow_apps_are_left_alone():
    client = Client(rules("Books"))
    count, lines = watched(client, [BOOKS], [("one", True), ("one", True), ("two", False)], seconds=400)
    assert [saved["text"] for saved in client.saved] == ["one", "two"]
    assert count == 3  # at 2, 62 and 122 seconds. The last read hit a limit, so the next waits five minutes
    assert any("same text" in line for line in lines) and not any("one" in line or "two" in line for line in lines)


def test_an_app_is_read_again_soon_after_typing_stops():
    # Typing at 10 to 20 seconds, then a pause: one read at 2 s and one soon after 20 s, not at 62 s.
    now, times = [0.0], []
    client = Client(rules("Books"))

    def sleep(length):
        now[0] += length
        if now[0] > 50:
            client.policies = [None]

    def read():
        times.append(now[0])
        return f"text {len(times)}", True

    with pytest.raises(ServerGone):
        watch.run(read, client, lambda: BOOKS, sleep=sleep, clock=lambda: now[0], report=lambda _line: None,
                  idle=lambda: 0.1 if 10 <= now[0] <= 20 else now[0] - 20 if now[0] > 20 else now[0])
    assert len(times) == 2 and 21 < times[1] < 23


def test_every_app_leaves_out_browsers_and_what_is_never_recorded():
    browser = SimpleNamespace(app="Google Chrome", title="A page")
    every = {"window_text": {"enabled": True, "apps": [], "every_app": True}, "recording": True}
    assert watched(Client(every), [NOTES], [("a", True)])[0] == 1
    assert watched(Client(every), [browser], [("a", True)])[0] == 0
    private = Client(every)
    now = [0.0]

    def sleep(length):
        now[0] += length
        if now[0] > 6:
            private.policies = [None]

    with pytest.raises(ServerGone):
        watch.run(lambda: pytest.fail("was read"), private, lambda: NOTES, sleep=sleep, clock=lambda: now[0],
                  private=lambda app, title: title == "Diary")


def test_text_is_dropped_when_the_window_changed_during_the_read():
    client = Client(rules("Books", "Notes"))
    # Five looks at Books, the read, then the check finds Notes.
    _, lines = watched(client, [BOOKS] * 5 + [NOTES], [("whose text is this", True)], seconds=2.2)
    assert client.saved == [] and any("switched windows" in line for line in lines)


@pytest.mark.parametrize("problem, message", [
    (PermissionError(), "Accessibility"), (OSError(), "does not tell"), (("  ", True), "does not tell")])
def test_an_app_that_cannot_be_read_is_reported(problem, message):
    client = Client(rules("Books"))
    _, lines = watched(client, [BOOKS], [problem])
    assert client.saved == [] and any(message in line for line in lines)


def test_it_stops_when_the_switch_is_off():
    assert "off" in watch.run(lambda: ("", True), Client(rules("Books", enabled=False)), lambda: BOOKS, sleep=lambda _: None)


# --- one read --------------------------------------------------------------------------------------------------

class Part:
    def __init__(self, text="", *parts, refused=False):
        self.said, self.inside, self.no = text, list(parts), refused


class Tree:
    def __init__(self, root):
        self._root, self.asked = root, []

    def root(self):
        return self._root

    def refused(self, part):
        if part.no == "broken":
            raise RuntimeError
        return part.no

    def text(self, part):
        self.asked.append(part.said)
        return part.said

    def parts(self, part):
        return part.inside


def test_a_read_keeps_the_order_and_never_asks_a_refused_part():
    tree = Tree(Part("", Part("Customer: Ada"), Part("hunter2", Part("inside"), refused=True), Part("x", refused="broken"),
                     Part("", Part("Total"), Part("Total"), Part("1,200"))))
    assert systems.collect(tree) == ("Customer: Ada\nTotal\n1,200", True)
    assert not {"hunter2", "inside", "x"} & set(tree.asked)
    assert systems.collect(Tree(None)) == ("", True)


def test_a_read_is_short():
    many = Tree(Part("", *(Part(f"row {number}") for number in range(5_000))))
    text, complete = systems.collect(many)
    assert not complete and len(many.asked) <= systems.MAX_PARTS and len(text) <= systems.MAX_CHARS
    text, complete = systems.collect(Tree(Part("", *(Part(str(number) + "y" * 3_000) for number in range(9)))))
    assert not complete and len(text) <= systems.MAX_CHARS
    ticks = iter(range(100))
    slow = Tree(Part("", *(Part(f"row {number}") for number in range(50))))
    assert systems.collect(slow, clock=lambda: next(ticks) * 0.3)[1] is False and len(slow.asked) < 6


class FakeMac:
    """Parts are dictionaries of attributes."""
    trusted = True

    def AXIsProcessTrusted(self):
        return self.trusted

    def AXUIElementCreateApplication(self, pid):
        return {"AXFocusedWindow": self.window}

    def AXUIElementSetMessagingTimeout(self, part, seconds):
        self.timeout = seconds

    def AXUIElementCopyAttributeValue(self, part, name, _):
        assert not (name == "AXValue" and part.get("AXSubrole") == "AXSecureTextField"), "a password was asked for"
        return (0, part[name]) if name in part else (-25212, None)

    def AXUIElementCopyParameterizedAttributeValue(self, part, name, where, _):
        return 0, part["AXValue"][where[0]:where[0] + where[1]]


def test_mac_windows_with_a_stand_in():
    ax = FakeMac()
    ax.window = {"AXRole": "AXWindow", "AXTitle": "Invoice", "AXChildren": [
        {"AXRole": "AXToolbar", "AXChildren": [{"AXRole": "AXStaticText", "AXValue": "Undo"}]},
        {"AXRole": "AXStaticText", "AXValue": "Unpaid"},
        {"AXRole": "AXTextField", "AXTitle": "Customer", "AXValue": "Ada AB"},
        {"AXRole": "AXTextField", "AXSubrole": "AXSecureTextField", "AXValue": "hunter2"},
        {"AXRole": "AXTextArea", "AXValue": "seen, not seen", "AXVisibleCharacterRange": (0, 4)},
        {"AXRole": "AXTable", "AXChildren": [{"AXRole": "AXStaticText", "AXValue": "row 900"}], "AXVisibleRows": [
            {"AXRole": "AXRow", "AXChildren": [{"AXRole": "AXStaticText", "AXValue": "row 1"}]}]},
        {"AXValue": "no role"}]}
    front = SimpleNamespace(frontmostApplication=lambda: SimpleNamespace(processIdentifier=lambda: 7))
    assert systems.collect(systems.MacTree(ax, front)) == ("Unpaid\nCustomer: Ada AB\nseen\nrow 1", True)
    assert ax.timeout <= 1
    ax.trusted = False
    with pytest.raises(PermissionError):
        systems.collect(systems.MacTree(ax, front))


def test_other_systems_are_refused_plainly():
    if sys.platform in {"darwin", "win32"}:
        pytest.skip("supported here")
    with pytest.raises(systems.Unsupported, match="Mac and Windows"):
        systems.open_tree()


FORM = r"""
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{Text='OWG reading test'; Width=500; Height=300}
$label = New-Object Windows.Forms.Label -Property @{Text='Order 4711 is unpaid'; Top=10; Width=300}
$field = New-Object Windows.Forms.TextBox -Property @{Text='Ada AB'; AccessibleName='Customer'; Top=50; Width=300}
$secret = New-Object Windows.Forms.TextBox -Property @{Text='hunter2-secret'; UseSystemPasswordChar=$true; Top=90; Width=300}
$button = New-Object Windows.Forms.Button -Property @{Text='Send reminder'; Top=130; Width=300}
$form.Controls.AddRange(@($label, $field, $secret, $button))
$form.Add_Shown({ [Console]::Out.WriteLine($form.Handle.ToInt64()); [Console]::Out.Flush() })
[Windows.Forms.Application]::Run($form)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
def test_a_real_window_is_read_without_its_password():
    import uiautomation as auto
    program = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", FORM], text=True, stdout=subprocess.PIPE)
    try:
        handle = int(program.stdout.readline())
        tree, text, end = systems.WindowsTree(), "", time.monotonic() + 30
        # A test machine may not let a program put its own window in front, so the window is named here.
        tree.root = lambda: auto.ControlFromHandle(handle)
        while "Ada AB" not in text and time.monotonic() < end:
            text, _ = systems.collect(tree)
            time.sleep(0.2)
    finally:
        program.kill()
        program.wait()
    assert "Order 4711 is unpaid" in text and "Customer: Ada AB" in text
    assert "hunter2" not in text and "Send reminder" not in text


# --- the store and the switch ------------------------------------------------------------------------------------

def test_only_chosen_apps_are_accepted_and_browsers_cannot_be_chosen(store):  # noqa: F811
    seen = item("window_text", source_app="Books", text="Order 4711 is unpaid")
    assert refused(store, seen) == "disabled"
    assert on(store, "window_text")["window_text"]["apps"] == []
    assert refused(store, seen) == "app_not_chosen"
    for wrong in (["Google Chrome"], ["Books", "books"], [""], "Books", [1]):
        with pytest.raises(ValueError):
            store.set_policy({"window_text": {"apps": wrong}})
    with pytest.raises(ValueError):
        store.set_policy({"clipboard": {"apps": ["Books"]}})
    store.set_policy({"window_text": {"apps": ["Books", "1Password"]}})
    store.ingest(seen)
    assert store.list_items()[0]["text"] == "Order 4711 is unpaid"
    for payload, reason in ((item("window_text"), "app_not_chosen"), (item("window_text", source_app="1Password"), "never_record")):
        with pytest.raises(store.Declined) as caught:
            store.ingest(payload)
        assert caught.value.reason == reason
    with pytest.raises(store.Declined):
        store.list_for_ai(kind="window_text")
    off = store.set_policy({"window_text": {"enabled": False}})
    assert off["window_text"]["apps"] == [] and store.counts()["window_text"] == 0  # off forgets the apps too


def test_the_process_follows_its_own_switch(tmp_path):
    started = []

    def popen(command, **_):
        started.append(command[2])
        return SimpleNamespace(poll=lambda: None, terminate=lambda: started.append("stopped"), wait=lambda timeout: 0)

    now = [0.0]
    supervisor = WindowTextSupervisor(tmp_path, root=tmp_path, env={}, clock=lambda: now[0], popen=popen)
    policy = tmp_path / "captured_content_policy.json"
    for text in ('{"clipboard": {"enabled": true, "acknowledged": true}}', '{"window_text": {"enabled": true, "acknowledged": true}}',
                 '{"window_text": {"enabled": false}}'):
        policy.write_text(text)
        now[0] += 5
        supervisor.tick()
    assert started == ["collector.window_text", "stopped"]


@pytest.mark.skipif(sys.platform in {"darwin", "win32"}, reason="would read this computer")
def test_the_real_process_says_why_it_cannot_run_here(tmp_path):
    (tmp_path / ".api_token").write_text("x" * 40)
    done = subprocess.run([sys.executable, "-m", "collector.window_text", "--auth-dir", str(tmp_path), "--status-file",
                           str(tmp_path / "status.json")], env=os.environ.copy(), capture_output=True, text=True, timeout=60)
    assert done.returncode == 3 and "Mac and Windows only" in (tmp_path / "status.json").read_text()
