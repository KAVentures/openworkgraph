# Linux desktop capture compatibility

The source runtime now supports the existing foreground-window sampling on an
X11 session through optional `xdotool`, with process-name resolution using
the already installed psutil package, bounded title length and a repeat
foreground check to reject detectable switches during sampling. The existing
privacy filtering, capture settings and secure supervisor remain in effect.
An optional `xprintidle` command supplies the session's aggregate idle clock;
no individual key values or new keyboard hook is introduced.

On distributions providing these packages, install them through the
distribution's package manager if you deliberately want X11 desktop capture.
Use the normal OWG source runtime and explicitly enable capture as usual.
Missing commands, timeout, malformed data or no supported display leave
the corresponding signal unknown.

## Wayland on Hyprland

On a Hyprland session with systemd-logind and hyprctl, set
`OWG_WAYLAND_BACKEND=hyprland` in the collector's launch environment to
allow foreground sampling during authorized capture. This setting does
not enable Observe or AI access. Only the active window is requested.
The collector requires an active, unlocked logind session before and after
the read, a mapped, visible window and the same address, process and title
across two samples. Process lookup, malformed responses, focus changes or
unknown lock state fail closed. No desktop tree, keystrokes or screenshots
are requested by this backend. The existing app and title exclusions apply.

Linux lock detection uses `loginctl show-session self`. An inactive or locked
session counts as locked. Missing services return unknown. A compositor or
locker that fails to update logind can leave stale status, so validate the
lock behavior on each deployment. XWayland is never used as a fallback.
Other Wayland compositors and native Wayland idle detection remain unsupported.
Long Linux titles drop partial trailing words at the 240-character boundary
so truncated identifiers do not evade whole-token privacy filters.

## Validation

Run `python -m pytest -q tests/test_linux_platform_capture.py` for command
fixtures, including lock changes and malformed results. Run
`bash scripts/smoke_linux_x11.sh` with Xvfb, xauth, xfwm4, dbus-run-session,
xdotool, xprintidle and GTK 3 Python bindings. Set OWG_GTK_PYTHON if the
system GTK interpreter is outside /usr/bin/python3. The test creates a
private virtual display, temporary home and session bus, verifies a synthetic
window's PID, app, title and idle signal, then checks that XWayland is excluded.
It never starts the OWG capture service or reads the ambient desktop.

The synthetic display passed on Debian 13. Hyprland has command-fixture
coverage only. A real Hyprland session, physical lock transitions and a
native Linux package still require release verification.
