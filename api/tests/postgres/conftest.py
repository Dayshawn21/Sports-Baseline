"""Runs repository SQL against a real Postgres named by TEST_DATABASE_URL.

Never the app's DATABASE_URL: locally that is the shared production database.
"""
from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import settings
from tests.helpers.postgres_url import local_test_url

MIGRATIONS = Path(__file__).parents[2] / "app" / "db" / "migrations"


@pytest.fixture(scope="session")
def migrated_url() -> Iterator[str]:
    raw = os.environ.get("TEST_DATABASE_URL")
    if not raw:
        if os.environ.get("GITHUB_ACTIONS"):
            pytest.fail("TEST_DATABASE_URL is not set, so CI would skip every SQL test")
        pytest.skip("TEST_DATABASE_URL is not set")
    url = local_test_url(raw)
    with pytest.MonkeyPatch.context() as patch:
        # migrations/env.py takes its URL from settings, whatever the Config says.
        patch.setattr(settings, "database_url", url)
        config = Config()
        config.set_main_option("script_location", str(MIGRATIONS))
        command.upgrade(config, "head")
    yield url


@pytest.fixture
def anyio_backend() -> tuple[str, dict[str, object]]:
    # Async psycopg cannot run on Windows' default Proactor loop.
    return "asyncio", {"loop_factory": asyncio.SelectorEventLoop}


@pytest.fixture
async def db(migrated_url: str, anyio_backend: object) -> AsyncIterator[AsyncSession]:
    """A session whose writes are always rolled back, so every test starts empty."""
    engine = create_async_engine(migrated_url, connect_args={"prepare_threshold": None})
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            session = AsyncSession(connection, expire_on_commit=False, join_transaction_mode="create_savepoint")
            try:
                yield session
            finally:
                await session.close()
                await transaction.rollback()
    finally:
        await engine.dispose()
