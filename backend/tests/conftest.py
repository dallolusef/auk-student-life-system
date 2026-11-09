"""Keep each test on its own SQLite file and a fresh engine."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from app import database


@pytest.fixture()
def database_url(tmp_path, monkeypatch: pytest.MonkeyPatch) -> str:
    db_file = tmp_path / "phase_a.db"
    url = "sqlite:///" + db_file.resolve().as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    return url


@pytest.fixture(autouse=True)
def _reset_engine() -> Iterator[None]:
    yield
    if database.engine is not None:
        database.engine.dispose()
    database.engine = None
    database.SessionLocal = None
