import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError

from app.db import migrations
from app.db.metadata import Base


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "app.sqlite3"
    monkeypatch.setattr(migrations.get_settings(), "database_url", f"sqlite+aiosqlite:///{path}")
    return path


async def test_create_and_restart_preserves_history_and_chat_cursor(database: Path) -> None:
    await migrations.ensure_database_schema()
    head = ScriptDirectory.from_config(migrations._alembic_config()).get_current_head()
    with closing(sqlite3.connect(database)) as db, db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (head,)
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        assert set(Base.metadata.tables) <= {row[0] for row in tables}
        db.execute(
            "INSERT INTO player_chat_message "
            "(message_id, player_db_id, server_db_id, message_text, sent_at) "
            "VALUES (37, 1, 1, 'retained chat', CURRENT_TIMESTAMP)"
        )

    await migrations.ensure_database_schema()
    with closing(sqlite3.connect(database)) as db, db:
        assert db.execute("SELECT message_id, message_text FROM player_chat_message").fetchall() == [
            (37, "retained chat")
        ]
        db.execute("DELETE FROM player_chat_message")
        cursor = db.execute(
            "INSERT INTO player_chat_message (player_db_id, server_db_id, message_text, sent_at) "
            "VALUES (1, 1, 'next', CURRENT_TIMESTAMP)"
        )
        assert cursor.lastrowid is not None and cursor.lastrowid > 37


@pytest.mark.parametrize("revision", [None, "2026100700"])
async def test_unsupported_database_is_left_intact(database: Path, revision: str | None) -> None:
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("CREATE TABLE server AS SELECT 'existing' AS name")
        if revision:
            db.execute("CREATE TABLE alembic_version (version_num TEXT PRIMARY KEY)")
            db.execute("INSERT INTO alembic_version VALUES (?)", (revision,))
        original = list(db.iterdump())

    with pytest.raises(CommandError if revision else RuntimeError):
        await migrations.ensure_database_schema()

    with closing(sqlite3.connect(database)) as db:
        assert list(db.iterdump()) == original
