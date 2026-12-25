"""Count the stored answers per situation. Makes no model calls."""
import json
from collections import Counter, defaultdict
from pathlib import Path


def grade() -> dict[str, dict[str, dict[str, int]]]:
    counts: dict = defaultdict(lambda: defaultdict(Counter))
    for case in json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8")):
        for model, answer in case["answers"].items():
            counts[case["situation"]][model][answer["result"]] += 1
    return {situation: {model: dict(found) for model, found in models.items()} for situation, models in counts.items()}


if __name__ == "__main__":
    print(json.dumps(grade(), indent=2))
