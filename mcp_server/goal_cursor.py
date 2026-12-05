"""Confidential, context-bound continuation for local goal pages."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _context(goal: str, scope: str, client: str) -> bytes:
    return json.dumps([1, goal, scope, client], ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def _key(secret: str) -> bytes:
    return hmac.new(secret.encode('utf-8'), b'owg-local-goal-cursor-v1', hashlib.sha256).digest()


def seal(cursor: str, *, secret: str, goal: str, scope: str, client: str) -> str:
    if not isinstance(cursor, str) or not 1 <= len(cursor) <= 8192:
        raise ValueError('invalid goal continuation')
    nonce = os.urandom(12)
    data = b'\x01' + nonce + AESGCM(_key(secret)).encrypt(nonce, cursor.encode('ascii'), _context(goal, scope, client))
    token = base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')
    # The MCP observed-data boundary truncates long strings. Refuse rather
    # than return a continuation that the client cannot use.
    if len(token) > 1000:
        raise ValueError('goal continuation exceeds the client size budget')
    return token


def open_cursor(token: str, *, secret: str, goal: str, scope: str, client: str) -> str:
    try:
        if not isinstance(token, str) or not 1 <= len(token) <= 16384:
            raise ValueError
        data = base64.b64decode(token + '=' * (-len(token) % 4), altchars=b'-_', validate=True)
        if len(data) < 30 or data[0] != 1 or base64.urlsafe_b64encode(data).decode('ascii').rstrip('=') != token:
            raise ValueError
        return AESGCM(_key(secret)).decrypt(data[1:13], data[13:], _context(goal, scope, client)).decode('ascii')
    except (ValueError, TypeError, UnicodeError, InvalidTag):
        raise ValueError('invalid or changed goal continuation; restart pagination') from None


def source_state(cursor: str) -> dict:
    try:
        raw = base64.b64decode(cursor + '=' * (-len(cursor) % 4), altchars=b'-_', validate=True)
        state = json.loads(raw)
        if not isinstance(state, dict):
            raise ValueError
        return state
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise ValueError('invalid goal continuation; restart pagination') from None
