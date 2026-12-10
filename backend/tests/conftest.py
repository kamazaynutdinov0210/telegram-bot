import hashlib
import hmac
import json
import os
import time
import urllib.parse
from collections.abc import AsyncGenerator

# Test isolation: never let a developer's .env (or the localhost default in
# app.core.config) make tests talk to a real Redis. The global bot dispatcher
# singleton is built from get_settings() at import time, before fixtures run,
# so REDIS_URL must be neutralised in the environment up front. Tests that
# exercise the Redis rate-limit backend pass REDIS_URL explicitly.
os.environ.setdefault("REDIS_URL", "")

import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app

TEST_BOT_TOKEN = "123456789:ABCdefGHIjklMNOpqrSTUvwxYZ"
TEST_JWT_SECRET = "test-jwt-secret-key-for-unit-tests-only-12345"
TEST_FILE_SECRET = "test-file-secret-key-for-unit-tests-only-12345"
TEST_FERNET_KEY = Fernet.generate_key().decode("utf-8")


def build_signed_init_data(
    user_payload: dict,
    bot_token: str = TEST_BOT_TOKEN,
    auth_date: int | None = None,
) -> str:
    ts = auth_date if auth_date is not None else int(time.time())
    params = {
        "auth_date": str(ts),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(user_payload, separators=(",", ":")),
    }
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret_key = hmac.new(
        key=b"WebAppData",
        msg=bot_token.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    signature = hmac.new(
        key=secret_key,
        msg=data_check_string.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()
    params["hash"] = signature
    return urllib.parse.urlencode(params)


@pytest.fixture
def test_settings(tmp_path) -> Settings:
    return Settings(
        APP_ENV="test",
        JWT_SECRET_KEY=TEST_JWT_SECRET,
        FILE_TOKEN_SECRET=TEST_FILE_SECRET,
        OAUTH_ENCRYPTION_KEY=TEST_FERNET_KEY,
        TELEGRAM_BOT_TOKEN=TEST_BOT_TOKEN,
        TELEGRAM_INIT_DATA_MAX_AGE_SECONDS=300,
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        DATABASE_SYNC_URL="sqlite:///:memory:",
        FILE_STORAGE_ROOT=str(tmp_path / "uploads"),
        RATE_LIMIT_ENABLED=False,
    )


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def client(
    db_session: AsyncSession,
    test_settings: Settings,
) -> AsyncGenerator[AsyncClient, None]:
    app = create_app(test_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        yield ac
