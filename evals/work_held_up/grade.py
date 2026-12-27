"""Count the stored answers per kind of case. Makes no model calls."""
import json
from collections import Counter, defaultdict
from pathlib import Path


def grade(name: str) -> dict[str, dict[str, dict[str, int]]]:
    """``cases`` by what really happened, or ``wikipedia`` by the reason people gave each edit."""
    counts: dict = defaultdict(lambda: defaultdict(Counter))
    for case in json.loads((Path(__file__).parent / f"{name}.json").read_text(encoding="utf-8")):
        for model, answer in case["answers"].items():
            counts[case.get("truth") or case["label"]][model][answer] += 1
    return {kind: {model: dict(found) for model, found in models.items()} for kind, models in counts.items()}


if __name__ == "__main__":
    print(json.dumps({name: grade(name) for name in ("cases", "wikipedia")}, indent=2))
