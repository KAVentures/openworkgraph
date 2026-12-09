"""Pure strict JSON regressions for the local proposal boundary."""
import json

import pytest

from shared.local_proposal_json import decode_strict_json_object


@pytest.mark.parametrize("raw", [
    '{"enabled":false,"enabled":true}',
    '{"nested":{"event_ref":"a","event_ref":"b"}}',
    '{"nested":[{"a":1,"\\u0061":2}]}',
    '{"value":NaN}', '{"value":Infinity}', '{"value":-Infinity}',
    '{"value":1e999}', '{"value":-1e999}',
    '{"value":"\\ud800"}', '{"\\udfff":0}',
    '[]', 'null', 'true', '42', '"text"', '{}{}', '',
    b'{"value":"\xff"}', b'\xff\xfe{\x00}\x00',
])
def test_ambiguous_or_malformed_json_is_rejected(raw):
    with pytest.raises(ValueError):
        decode_strict_json_object(raw)


@pytest.mark.parametrize("convert", [str, lambda s: s.encode("utf-8"), lambda s: bytearray(s.encode("utf-8"))])
def test_valid_unicode_and_json_types_roundtrip(convert):
    payload = {"enabled": True, "text": "å雪😀", "items": [None, False, 2, 1.25]}
    raw = json.dumps(payload, ensure_ascii=False)
    assert decode_strict_json_object(convert(raw)) == payload


def test_valid_surrogate_pair_decodes_to_unicode():
    assert decode_strict_json_object('{"value":"\\ud83d\\ude00"}') == {"value": "😀"}


def test_exact_node_limit_counts_root_and_values():
    raw = '{"a":[1,2],"b":true}'
    assert decode_strict_json_object(raw, max_nodes=5) == {"a": [1, 2], "b": True}
    with pytest.raises(ValueError, match="complexity budget"):
        decode_strict_json_object(raw, max_nodes=4)


def test_exact_depth_limit_includes_root_and_leaf():
    raw = '{"a":[{"b":0}]}'
    assert decode_strict_json_object(raw, max_depth=4) == {"a": [{"b": 0}]}
    with pytest.raises(ValueError, match="complexity budget"):
        decode_strict_json_object(raw, max_depth=3)


def test_excessively_wide_or_deep_object_is_refused():
    with pytest.raises(ValueError, match="complexity budget"):
        decode_strict_json_object(json.dumps({"a": [0] * 100}), max_nodes=50)
    with pytest.raises(ValueError, match="complexity budget"):
        decode_strict_json_object('{"a":' + '[' * 65 + '0' + ']' * 65 + '}')
