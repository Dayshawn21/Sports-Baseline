"""The guard that keeps the SQL tests off every database but a local one."""
from __future__ import annotations

from sqlalchemy.engine import make_url

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def local_test_url(raw: str) -> str:
    """`raw` on the async driver, or ValueError unless it plainly names this machine."""
    url = make_url(raw)
    if url.host not in LOCAL_HOSTS:
        raise ValueError(f"TEST_DATABASE_URL must be on this machine, not {url.host!r}")
    if url.query:
        # libpq's ?host= and ?service= would override the host checked above.
        raise ValueError("TEST_DATABASE_URL must not carry query parameters")
    return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)
