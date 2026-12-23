# Database Migrations

Application schema is managed by Alembic. FastAPI startup applies the schema
gate before any subsystem reads or writes the database.

## Startup Flow

`app.main` delegates lifespan ownership to the application runtime. After
acquiring installation writer leases, `Runtime.start()` calls
`app.db.migrations.ensure_database_schema()` before dynamic config, operation
recovery, DNS reconciliation, cron recovery and player tracking.

`ensure_database_schema()` runs synchronous Alembic work off the event loop and
uses the same configured `settings.database_url` as the async SQLAlchemy engine.
SQLite async URLs are converted from `sqlite+aiosqlite:///...` to
`sqlite:///...` for Alembic.

An in-process lock serializes Alembic environment setup across independent
application runtimes because Alembic uses process-global context proxies.
Cancellation waits for an already started migration thread before releasing the
installation writer lease. This does not permit multiple production writers.

## Supported databases

The baseline is MC Admin v7.2.0, Alembic revision `2026101800`.
Startup runs `alembic upgrade head` on both empty and versioned databases.
An empty database uses the frozen SQLite DDL in the baseline. An existing
v7.2.0 database already has that revision and keeps all its rows, indexes and
sequences. No restamping or data conversion is required. The baseline has
no downgrade. Startup rejects earlier or unknown revisions and populated
databases without Alembic metadata.

## Alembic Environment

`app.db.base` defines the shared `Base` and timezone-aware column type.
`app.db.metadata` explicitly registers tables owned by `auth`, `servers`,
`templates`, `players`, `cron`, `dynamic_config`, `self_check`, `snapshots` and
`operations`. Alembic and complete test databases import this registration
entrypoint; a feature importing its own table does not define another metadata
registry. API models live with their owning features and are separate from
database schema registration.

Moving model definitions between modules does not change table names, indexes,
column definitions, retained IDs or migration revision identifiers. OpenAPI's
existing collision-qualified component names are preserved by `app.api_schema`
so Python module organization does not rename those public references.

`alembic/env.py` accepts a shared SQLAlchemy connection from
`Config.attributes["connection"]`. Programmatic startup migrations use this
path so commands run on the connection opened by `app.db.migrations`.

CLI Alembic commands still work without a shared connection; `env.py` creates
and disposes its own synchronous engine in that case.

## Revision policy

Keep the released baseline fixed. Add subsequent changes as Alembic revisions
with the previous head as parent. Use `YYYYMMDDNN` IDs with a two-digit daily
sequence starting at 00. Test upgrades from the preceding revision with
representative rows and verify the resulting business constraints, retained
history and refusal or recovery after failure.

## Operational Notes

The normal application start path runs migrations automatically. `uv run
alembic upgrade head` remains useful for manual maintenance and diagnostics,
but it is not required before launching the app.

Only discardable development data may be deleted and recreated. Preserve deployed
databases and rehearse on stopped or SQLite-backed-up disposable copies. A database
whose recorded revision is outside the active graph needs an explicitly verified
migration path; changing its stamp alone does not upgrade its schema or data.

API compatibility is separate from schema compatibility. Application rollback is
supported only to a build verified against the retained schema, server generations
and operation recovery semantics. Stop admission and drain writers before changing
binaries. An arbitrary older version can misinterpret retained names or ignore
recovery blocks even when it can connect to the database. Database snapshot
restoration is a separate controlled recovery and must not overwrite subsequent
user activity automatically.

## Verification

`tests/test_startup_migrations.py` exercises real startup, persisted chat
cursors and refusal without altering unsupported databases. The deployed
startup, player and schedule cases verify the [stored invariants](database-schema.md)
through public APIs after restart.
