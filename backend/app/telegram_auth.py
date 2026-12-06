"""Проверка подлинности данных Telegram Mini App (initData).

Алгоритм из документации Telegram: secret = HMAC_SHA256(key="WebAppData", msg=bot_token),
hash = HMAC_SHA256(key=secret, msg=data_check_string), где data_check_string —
все поля, кроме hash, отсортированные по ключу и соединённые через перевод строки.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl


class InitDataError(Exception):
    pass


def validate_init_data(init_data: str, bot_token: str, max_age: int) -> dict:
    if not init_data or not bot_token:
        raise InitDataError("нет данных авторизации")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received = pairs.pop("hash", None)
    if not received:
        raise InitDataError("нет подписи")
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        raise InitDataError("неверная подпись")
    auth_date = int(pairs.get("auth_date", "0") or 0)
    if max_age and time.time() - auth_date > max_age:
        raise InitDataError("данные устарели, откройте приложение заново")
    try:
        user = json.loads(pairs.get("user", "{}"))
    except ValueError as e:
        raise InitDataError("повреждённые данные пользователя") from e
    if not isinstance(user, dict) or "id" not in user:
        raise InitDataError("нет пользователя")
    return user


def sign_init_data(fields: dict, bot_token: str) -> str:
    """Подписать initData (используется в тестах)."""
    from urllib.parse import urlencode

    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    h = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": h})
