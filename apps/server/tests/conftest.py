from __future__ import annotations

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from insight.core.config import Settings
from insight.core.db import (
    create_engine_from_settings,
    run_migrations_with_advisory_lock,
)
from insight.core.deps import get_db_session
from insight.core.security import hash_password
from insight.jobs.queue_state import BatchQueueStatus
from insight.main import create_app
from insight.models.auth import User

DEFAULT_TEST_DB_URL = (
    "postgresql+psycopg://insight:change-me-in-production@127.0.0.1:5432/frontend_insight"
)


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    return Settings(
        database_url=os.environ.get("TEST_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
        or DEFAULT_TEST_DB_URL,
        auth_secret_key="test-suite-secret-key-at-least-32-characters-long",
        cookie_secure=False,
        static_dir=None,
    )


@pytest.fixture(scope="session", autouse=True)
def migrated_database(test_settings: Settings) -> None:
    run_migrations_with_advisory_lock(test_settings, revision="head")


@pytest_asyncio.fixture(scope="session")
async def db_engine(test_settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = create_engine_from_settings(test_settings)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Run every test inside a rolled-back outer transaction with SAVEPOINT commits."""
    async with db_engine.connect() as conn:
        outer_tx = await conn.begin()
        session = AsyncSession(
            bind=conn,
            expire_on_commit=False,
            autoflush=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await outer_tx.rollback()


@pytest_asyncio.fixture
async def app_client(
    test_settings: Settings,
    db_engine: AsyncEngine,
    db_session: AsyncSession,
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(test_settings, engine=db_engine)
    app.state.settings = test_settings
    app.state.engine = db_engine
    app.state.batch_queue = BatchQueueStatus(capacity=test_settings.batch_queue_capacity)

    async def _override_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = _override_session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        client.app = app  # type: ignore[attr-defined]
        yield client


@dataclass
class SeededUser:
    user: User
    password: str


async def seed_user(
    session: AsyncSession,
    *,
    email: str,
    password: str = "StrongPass1234!",
    display_name: str = "Test User",
    global_role: str = "viewer",
    is_active: bool = True,
) -> SeededUser:
    user = User(
        email=email.lower(),
        display_name=display_name,
        password_hash=hash_password(password),
        global_role=global_role,
        is_active=is_active,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return SeededUser(user=user, password=password)


async def login_as(client: httpx.AsyncClient, email: str, password: str) -> dict[str, str]:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
