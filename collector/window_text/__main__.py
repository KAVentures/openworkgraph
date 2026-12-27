"""python -m collector.window_text: started by the app while "Save text in desktop apps" is on in Privacy."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from collector.clipboard.client import Client, ServerGone
from collector.clipboard.supervise import UNSUPPORTED, write_status
from collector.clipboard.systems import Unsupported, wait

from . import systems
from .watch import MESSAGES, never_record, run

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m collector.window_text",
        description="Save the text shown in the desktop apps you chose, on this computer, while that is on in Privacy.")
    parser.add_argument("--url", default=os.getenv("WORKFLOW_OBSERVER_API", "http://127.0.0.1:8787"))
    parser.add_argument("--auth-dir", type=Path, help="the data/auth folder of the OpenWorkGraph you use",
                        default=Path(os.getenv("WORKFLOW_OBSERVER_AUTH_DIR", ROOT / "data" / "auth")))
    parser.add_argument("--status-file", type=Path, help="where to say how it goes, instead of a line for each read")
    args = parser.parse_args()

    def status(state: str, detail: str = "") -> None:
        if args.status_file:
            write_status(args.status_file, state, detail)

    def report(line: str) -> None:
        if not args.status_file:
            print(line, flush=True)
        elif MESSAGES["no_access"] in line:
            status("no_access", "Nothing can be read yet. Allow Accessibility for OpenWorkGraph in System Settings.")
        elif MESSAGES["no_text"] in line:
            status("no_text", "The last window you used in a chosen app does not tell other programs what it says.")
        else:
            status("running")

    from collector.instance_lock import CollectorLock
    from collector.platform import active_window, system_idle_seconds
    lock = CollectorLock(args.auth_dir)
    lock.path = args.auth_dir / ".window_text.lock"
    code = 0
    try:
        client = Client(args.url, args.auth_dir)
        if not lock.acquire():
            print("Desktop apps are already being read.")
            return 1
        tree = systems.open_tree()
        print("The desktop text reader has started.", flush=True)
        reason = run(lambda: systems.collect(tree), client, active_window, idle=system_idle_seconds, private=never_record, report=report, sleep=wait)
    except Unsupported as exc:
        reason, code = str(exc), UNSUPPORTED
        status("unsupported", reason)
    except (ServerGone, ValueError) as exc:
        reason, code = str(exc), 1 if args.status_file else 0
    except KeyboardInterrupt:
        reason = "You stopped it."
    finally:
        lock.release()
    print(f"The desktop text reader has stopped: {reason}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
