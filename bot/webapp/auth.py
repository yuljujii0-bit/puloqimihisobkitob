"""Telegram Mini App initData imzosini tekshirish.

https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
Imzo bot tokeni bilan tekshiriladi, shuning uchun soxta foydalanuvchi ID yuborib bo‘lmaydi.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

MAX_AGE_SECONDS = 24 * 3600


def validate_init_data(init_data: str, bot_token: str, *, max_age: int = MAX_AGE_SECONDS,
                       now: float | None = None) -> dict | None:
    """To‘g‘ri bo‘lsa Telegram foydalanuvchisi (dict) ni, aks holda None qaytaradi."""
    if not init_data or not bot_token:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        return None
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        return None
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        return None
    try:
        auth_date = int(pairs.get("auth_date", "0"))
        user = json.loads(pairs.get("user", "null"))
    except (ValueError, TypeError):
        return None
    if not isinstance(user, dict) or "id" not in user:
        return None
    if (now or time.time()) - auth_date > max_age:
        return None
    return user


def sign_init_data(fields: dict, bot_token: str) -> str:
    """Testlar uchun: Telegram kabi imzolangan initData yasaydi."""
    from urllib.parse import urlencode
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    signed = dict(fields, hash=hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest())
    return urlencode(signed)
