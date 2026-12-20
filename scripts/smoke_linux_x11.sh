#!/usr/bin/env bash
# Synthetic X11 acceptance only. Never reuse the ambient desktop or session bus.
set -euo pipefail
cd "$(dirname "$0")/.."
for dependency in Xvfb xvfb-run xauth xfwm4 dbus-run-session xdotool xprintidle; do
    command -v "$dependency" >/dev/null || { echo "Missing $dependency" >&2; exit 1; }
done
scratch=$(mktemp -d)
cleanup() {
    # xfconfd may flush settings briefly after the isolated bus exits.
    for delay in 0.1 0.2 0.5; do
        sleep "$delay"
        rm -rf -- "$scratch" 2>/dev/null && return 0
    done
    echo "Temporary X11 profile cleanup failed" >&2
    return 1
}
trap cleanup EXIT
export HOME="$scratch" XDG_RUNTIME_DIR="$scratch" XDG_SESSION_TYPE=x11
unset DISPLAY WAYLAND_DISPLAY SESSION_MANAGER DBUS_SESSION_BUS_ADDRESS XDG_CONFIG_HOME XDG_CACHE_HOME
xvfb-run -a -s '-screen 0 1024x768x24 -nolisten tcp' dbus-run-session -- bash -eu -c '
    xfwm4 --compositor=off >"$HOME/wm.log" 2>&1 &
    wm=$!
    trap "kill $wm 2>/dev/null || true; wait $wm || true" EXIT
    python -
' <<'PY'
import os
import subprocess
import time
import psutil
from collector import platform

gtk = """
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
window = Gtk.Window(title="OWG synthetic foreground")
window.show_all()
Gtk.main()
"""
with subprocess.Popen([os.environ.get("OWG_GTK_PYTHON", "/usr/bin/python3"), "-c", gtk]) as child:
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError("GTK fixture exited")
            if platform.active_window().title == "OWG synthetic foreground":
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("No matching synthetic foreground")
        pid = subprocess.check_output(["xdotool", "getactivewindow", "getwindowpid"], text=True)
        assert int(pid) == child.pid
        assert platform.active_window().app == psutil.Process(child.pid).name()
        idle = platform.system_idle_seconds()
        assert idle is not None and idle >= 0
        os.environ["WAYLAND_DISPLAY"] = "wayland-fixture"
        assert platform.active_window() == platform.ActiveWindow("Unknown", "")
        assert platform.system_idle_seconds() is None
        print("PASS synthetic X11 foreground, process, idle and XWayland exclusion")
    finally:
        child.terminate()
PY
