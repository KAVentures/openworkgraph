# Linux desktop capture compatibility

The source runtime now supports the existing foreground-window sampling on an
X11 session through optional `xdotool`, with process-name resolution using
the already installed psutil package, bounded title length and a repeat
foreground check to reject detectable switches during sampling. The existing
privacy filtering, capture settings and secure supervisor remain in effect.
The time since the last input comes from GNOME itself, or from the optional
`xprintidle` command on other X11 desktops. OpenWorkGraph uses it to measure
work time and time away. Without it, for example on KDE or Sway with Wayland,
work time shows as 0. Key values are never read and no keyboard hook is used.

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

## Wayland on Sway, KDE Plasma and GNOME

Wayland does not let ordinary apps read the active window, so each desktop
needs its own reader. Each one is off until you choose it with
`OWG_WAYLAND_BACKEND` in the collector's launch environment. Like
Hyprland, this setting does not enable Observe or AI access, and the same
lock, two-sample and process checks apply.

| Desktop | Setting | Needs | What is read |
| --- | --- | --- | --- |
| Sway | `OWG_WAYLAND_BACKEND=sway` | `swaymsg` and `SWAYSOCK` | `swaymsg -t get_tree`. Sway has no request for only the focused window, so the tree is parsed in memory and everything except the focused view is discarded at once. |
| KDE Plasma (KWin) | `OWG_WAYLAND_BACKEND=kde` | [kdotool](https://github.com/jinliu/kdotool) | The active window's id, PID and title. kdotool runs a short KWin script for each call. |
| GNOME (Mutter) | `OWG_WAYLAND_BACKEND=gnome` | The Window Calls GNOME Shell extension and `busctl` | The window list (classes and PIDs, no titles), then the title of the single focused window only. Stock GNOME Shell offers no supported call for this. Without the extension, use a GNOME on Xorg session for window titles. |

A setting that does not match the running desktop, a missing command or
extension, a malformed reply, no focused window or more than one, and any
focus change during the read leave the window unknown.

XWayland apps are reported through the selected compositor reader, which
covers them with native Wayland apps. The X11 tools are never used as a
fallback on Wayland, because XWayland sees only some of the windows.

### What the capture status says

On Linux the collector reports a `foreground_capture` block in its heartbeat
and capture-health evidence, and prints it at startup. The block has the
session type, the desktop, the reader, whether window titles can be read
and a plain explanation with the setting to use. The dashboard's recording
label then adds "window titles unavailable" and shows the explanation on
hover. In the Basic view, Today shows "Recording without window titles" with
the same explanation, and Privacy → Recording says "On, with limits." If full
screen capture is on but not possible in the session, both also say that
screenshots are missing. When everything works, neither mentions limits.
If the recorder has not reported for more than 90 seconds, Today says
"Waiting for the recorder" and when it last reported. A Wayland, X11 or headless session where titles cannot be read is
never shown as recording them. Interaction counts and other signals keep
working and are still recorded.

### Screenshots on Wayland

Screenshots and full screen capture are skipped on every Wayland session.
An XWayland screen grab is blank or shows only some windows, and the
collector cannot locate never-record windows on Wayland to black them out.
The xdg-desktop-portal Screenshot and ScreenCast interfaces could provide
the image after the user grants it, but they still give no window
positions for that masking, so they are not used. The capture status
reports `screenshots: unavailable` instead of saving a misleading or
unmasked image.

Linux lock detection uses `loginctl show-session self`. An inactive or locked
session counts as locked. Missing services return unknown. A compositor or
locker that fails to update logind can leave stale status, so validate the
lock behavior on each deployment. XWayland is never used as a fallback.
Other Wayland compositors and native Wayland idle detection remain unsupported.
Screen lockers that do not update logind (some swaylock setups, for
example) can leave the focused window readable while the screen is locked.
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

The synthetic display passed on Debian 13. Hyprland, Sway, KDE Plasma and
GNOME have command-fixture coverage only
(`tests/test_linux_wayland_capture.py`). A real Hyprland session, physical lock transitions and a
native Linux package still require release verification.
