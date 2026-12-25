"""The reasons that were only said or copied are not given away by the recording."""
from evals.reasons.said import KEY, MEETING, QUESTIONS, SAID, build


def test_the_text_is_in_the_items_and_never_in_the_recording():
    world, items = build()
    assert set(QUESTIONS) == set(KEY) and len(items) == len(SAID)
    titles = " ".join(event["window_title"] for event in world.events).casefold()
    for word in ("recall", "nordcourier", "purchasing", "travel cost", "31.12.2026", "legal"):
        assert any(word in item["text"].casefold() for item in items) and word not in titles
    assert sum(item["kind"] == "transcript" for item in items) == sum(title == MEETING for _when, title, _text in SAID) > 0
    assert len({event["event_id"] for event in world.events}) == len(world.events)
