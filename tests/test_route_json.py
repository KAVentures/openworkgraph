"""Shared bounded HTTP parser, independent of feature routers."""
import asyncio

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from server.route_json import read_json_body


def request(chunks, content_type=b"application/json"):
    messages = iter(chunks)
    received = []
    async def receive():
        chunk, more = next(messages)
        received.append(chunk)
        return {"type": "http.request", "body": chunk, "more_body": more}
    scope = {"type": "http", "method": "POST", "path": "/synthetic",
             "headers": [(b"content-type", content_type)]}
    return Request(scope, receive), received


def test_exact_limit_and_streamed_chunks():
    req, received = request([(b'{"x":', True), (b'1}', False)])
    assert asyncio.run(read_json_body(req, "review", strict=True, limit=7)) == {"x": 1}
    assert len(received) == 2


def test_over_limit_stops_before_reading_remaining_chunks():
    req, received = request([(b"1234", True), (b"5678", True), (b"9", False)])
    with pytest.raises(HTTPException) as exc:
        asyncio.run(read_json_body(req, "review", limit=6))
    assert exc.value.status_code == 413
    assert exc.value.detail == "review is too large"
    assert received == [b"1234", b"5678"]


@pytest.mark.parametrize("body", [b'{"x":1,"x":2}', b'{"a":{"x":1,"x":2}}',
                                 b'{"x":NaN}', b'{"x":Infinity}', b'{', b'\xff'])
def test_strict_parser_refuses_invalid_or_ambiguous_json(body):
    req, _ = request([(body, False)])
    with pytest.raises(HTTPException) as exc:
        asyncio.run(read_json_body(req, "review", strict=True))
    assert exc.value.status_code == 422
    assert exc.value.detail == "review is not valid JSON"


def test_legacy_nonstrict_mode_and_media_type_contract():
    req, _ = request([(b'{"x":1,"x":2}', False)])
    assert asyncio.run(read_json_body(req, "legacy")) == {"x": 2}
    req, received = request([(b'{}', False)], b"text/plain")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(read_json_body(req, "legacy"))
    assert exc.value.status_code == 415
    assert not received


def test_prebuffered_request_body_remains_supported():
    async def run():
        req, _ = request([(b'{"a":1}', False)])
        await req.body()
        assert await read_json_body(req, "review", strict=True) == {"a": 1}
    asyncio.run(run())
