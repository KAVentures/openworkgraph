"""The real OpenWorkGraph connector, living on the synthetic world's date.

    python connector.py OWG_ROOT --client other_mcp

The connector works out "yesterday" and "Tuesday" from the computer's date. The questions are asked on 18 December
2026, so without this it looks up the wrong days whenever the benchmark runs on another date. Only the date is
changed: time still passes.
"""
from __future__ import annotations

import runpy
import sys
from datetime import UTC, datetime
from pathlib import Path


def _is_moment(cls: type, value: object) -> bool:
    return isinstance(value, datetime)


def live_at(now: datetime) -> int:
    """Move the clock of every loaded OpenWorkGraph module to ``now``; return how many modules read one."""
    behind = datetime.now(UTC) - now

    def world_now(cls: type, tz: object = None) -> datetime:
        moment = datetime.now(UTC) - behind
        return moment.astimezone(tz) if tz else moment.astimezone().replace(tzinfo=None)

    # Ordinary datetimes still count as instances, so parsing and comparing work as before.
    meta = type("_WorldClock", (type(datetime),), {"__instancecheck__": _is_moment})
    world = meta("datetime", (datetime,), {"now": classmethod(world_now)})
    moved = 0
    for name, module in list(sys.modules.items()):
        if name.split(".")[0] in {"mcp_server", "gateway", "shared", "server"} and vars(module).get("datetime") is datetime:
            module.datetime = world  # type: ignore[attr-defined]
            moved += 1
    return moved


def main() -> None:
    root = Path(sys.argv.pop(1)).resolve()
    here = str(Path(__file__).resolve().parent)
    sys.path[:] = [str(root), *(path for path in sys.path if path != here)]
    import mcp_server.compact_stdio  # noqa: F401  (loaded first, so that its clock can be moved)

    from evals.local_value.world import NOW

    if not live_at(NOW):
        raise SystemExit("No module reads the clock; the benchmark would run on today's date.")
    launcher = root / "mcp_server" / "launcher.py"
    sys.argv[0] = str(launcher)
    runpy.run_path(str(launcher), run_name="__main__")


if __name__ == "__main__":
    main()
