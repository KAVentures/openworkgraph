"""python -m collector.clipboard: started by the app while "Save text I copy" is on in Privacy."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import systems
from .client import Client, ServerGone
from .supervise import UNSUPPORTED, write_status
from .watch import MESSAGES, run

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m collector.clipboard",
        description="Save text you copy to OpenWorkGraph on this computer, while that is on in Privacy.")
    parser.add_argument("--url", default=os.getenv("WORKFLOW_OBSERVER_API", "http://127.0.0.1:8787"))
    parser.add_argument("--auth-dir", type=Path, help="the data/auth folder of the OpenWorkGraph you use",
                        default=Path(os.getenv("WORKFLOW_OBSERVER_AUTH_DIR", ROOT / "data" / "auth")))
    parser.add_argument("--status-file", type=Path, help="where to say how it goes, instead of a line for each copy")
    args = parser.parse_args()

    def status(state: str, detail: str = "") -> None:
        if args.status_file:
            write_status(args.status_file, state, detail)

    def report(line: str) -> None:
        if not args.status_file:
            print(line, flush=True)
        elif MESSAGES["window_unknown"] in line:
            hint = " Allow Accessibility for OpenWorkGraph in System Settings." if sys.platform == "darwin" else ""
            status("no_window", f"The last copy was skipped because its app or window title is unknown.{hint}")
        else:
            status("running")

    from collector.instance_lock import CollectorLock
    from collector.platform import active_window
    lock = CollectorLock(args.auth_dir)
    lock.path = args.auth_dir / ".clipboard.lock"
    code = 0
    try:
        client = Client(args.url, args.auth_dir)
        if not lock.acquire():
            print("The clipboard is already being watched.")
            return 1
        clipboard = systems.open_clipboard()
        print("The clipboard reader has started.", flush=True)
        reason = run(clipboard, client, active_window, report=report, sleep=systems.wait)
    except systems.Unsupported as exc:
        reason, code = str(exc), UNSUPPORTED
        status("unsupported", reason)
    except (ServerGone, ValueError) as exc:
        reason, code = str(exc), 1 if args.status_file else 0
    except KeyboardInterrupt:
        reason = "You stopped it."
    finally:
        lock.release()
    print(f"The clipboard reader has stopped: {reason}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
