import time
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.security import (
    SecurityError,
    TokenCipher,
    create_access_token,
    create_file_access_token,
    decode_access_token,
    resolve_safe_storage_path,
    sanitize_display_name,
    verify_file_access_token,
    verify_telegram_init_data,
)
from tests.conftest import (
    TEST_BOT_TOKEN,
    TEST_FERNET_KEY,
    TEST_FILE_SECRET,
    TEST_JWT_SECRET,
    build_signed_init_data,
)


def test_verify_telegram_init_data_valid() -> None:
    now = int(time.time())
    init_data = build_signed_init_data(
        {"id": 998877, "first_name": "Ada", "username": "ada_lovelace"},
        auth_date=now,
    )
    verified = verify_telegram_init_data(init_data, TEST_BOT_TOKEN, max_age_seconds=300, now_ts=now)
    assert verified["user"]["id"] == 998877
    assert verified["user"]["username"] == "ada_lovelace"


def test_verify_telegram_init_data_rejects_tampered_hash() -> None:
    now = int(time.time())
    init_data = build_signed_init_data({"id": 998877}, auth_date=now) + "tamper"
    with pytest.raises(SecurityError):
        verify_telegram_init_data(init_data, TEST_BOT_TOKEN, max_age_seconds=300, now_ts=now)


def test_verify_telegram_init_data_rejects_expired() -> None:
    old = int(time.time()) - 600
    init_data = build_signed_init_data({"id": 998877}, auth_date=old)
    with pytest.raises(SecurityError, match="expired"):
        verify_telegram_init_data(init_data, TEST_BOT_TOKEN, max_age_seconds=300)


def test_jwt_roundtrip() -> None:
    uid = str(uuid4())
    token = create_access_token(subject=uid, secret_key=TEST_JWT_SECRET, expires_minutes=15)
    claims = decode_access_token(token, secret_key=TEST_JWT_SECRET)
    assert claims["sub"] == uid


def test_token_cipher_roundtrip() -> None:
    cipher = TokenCipher(TEST_FERNET_KEY)
    secret_json = '{"access_token":"abc","refresh_token":"xyz"}'
    encrypted = cipher.encrypt(secret_json)
    assert encrypted != secret_json
    assert cipher.decrypt(encrypted) == secret_json


def test_file_access_token_valid_and_scoped() -> None:
    aid = uuid4()
    uid = uuid4()
    now = int(time.time())
    token = create_file_access_token(aid, uid, TEST_FILE_SECRET, ttl_seconds=120, now_ts=now)
    claims = verify_file_access_token(token, aid, TEST_FILE_SECRET, now_ts=now + 10)
    assert claims["aid"] == str(aid)
    assert claims["uid"] == str(uid)

    with pytest.raises(SecurityError):
        verify_file_access_token(token, uuid4(), TEST_FILE_SECRET, now_ts=now + 10)

    with pytest.raises(SecurityError, match="expired"):
        verify_file_access_token(token, aid, TEST_FILE_SECRET, now_ts=now + 500)


def test_path_traversal_and_filename_sanitization(tmp_path: Path) -> None:
    safe_path = resolve_safe_storage_path(tmp_path, "user1/file.bin")
    assert safe_path == (tmp_path / "user1" / "file.bin").resolve()

    with pytest.raises(SecurityError):
        resolve_safe_storage_path(tmp_path, "../../etc/passwd")

    with pytest.raises(SecurityError):
        resolve_safe_storage_path(tmp_path, "/etc/passwd")

    assert sanitize_display_name("../../secret\x00.pdf") == "____secret.pdf"
