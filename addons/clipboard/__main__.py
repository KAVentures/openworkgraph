"""Start the clipboard add-on: python -m addons.clipboard"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import systems
from .client import Client, ServerGone
from .watch import run

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m addons.clipboard",
        description="Save text you copy to OpenWorkGraph on this computer, while saving is on in Privacy.")
    parser.add_argument("--url", default=os.getenv("WORKFLOW_OBSERVER_API", "http://127.0.0.1:8787"))
    parser.add_argument("--auth-dir", type=Path, help="the data/auth folder of the OpenWorkGraph you use",
                        default=Path(os.getenv("WORKFLOW_OBSERVER_AUTH_DIR", ROOT / "data" / "auth")))
    args = parser.parse_args()
    from collector.instance_lock import CollectorLock
    from collector.platform import active_window
    lock = CollectorLock(args.auth_dir)
    lock.path = args.auth_dir / ".clipboard_addon.lock"
    try:
        client = Client(args.url, args.auth_dir)
        if not lock.acquire():
            print("The clipboard add-on is already running.")
            return 1
        clipboard = systems.open_clipboard()
        print("Clipboard add-on started. Press Ctrl+C to stop.", flush=True)
        reason = run(clipboard, client, active_window, sleep=systems.wait)
    except (ServerGone, systems.Unsupported, ValueError) as exc:
        reason = str(exc)
    except KeyboardInterrupt:
        reason = "You stopped it."
    finally:
        lock.release()
    print(f"Clipboard add-on stopped: {reason}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
