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

Wayland/XWayland, headless sessions and non-Linux Unix systems are not
presented as supported X11 capture. A Wayland compositor needs a separate
consent-aware implementation. Linux lock-state detection and native input
monitoring remain unsupported here. Browser and agent evidence are separate
from desktop capture. These unit tests mock OS commands; actual X11 desktop
acceptance, a native Linux installer and Wayland coverage remain separate
work.
