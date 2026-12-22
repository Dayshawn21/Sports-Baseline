"""The SQL tests write to their database, so its URL must never reach a shared one."""
import pytest

from tests.helpers.postgres_url import local_test_url


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "[::1]"])
def test_a_local_database_is_accepted_on_the_async_driver(host: str) -> None:
    assert local_test_url(f"postgresql://me:pw@{host}:5433/scratch") == (
        f"postgresql+psycopg://me:pw@{host}:5433/scratch")


@pytest.mark.parametrize("url", [
    "postgresql://me:pw@db.example.com/scratch",
    "postgresql://me:pw@localhost.example.com/scratch",
    "postgresql:///scratch",
    "postgresql://localhost/scratch?host=db.example.com",
    "postgresql://localhost/scratch?service=production",
])
def test_any_other_target_is_refused(url: str) -> None:
    with pytest.raises(ValueError, match="TEST_DATABASE_URL must"):
        local_test_url(url)
