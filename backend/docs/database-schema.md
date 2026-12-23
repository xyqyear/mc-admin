# Database schema

The [startup and migration guide](database-migrations.md) defines the supported
baseline. Frozen SQLite DDL lives in [the v7.2.0 revision](../alembic/versions/2026101800_v720_baseline.py).
The application registers current models through `app.db.metadata`.

## Player history

`player_chat_message.message_id` uses SQLite AUTOINCREMENT. Purging old messages
cannot cause a new message to fall behind an existing chat cursor. The partial
unique index on `player_session(player_db_id, server_db_id)` applies while
`left_at IS NULL`. Repeated joins reuse the open session and departures preserve
the first recorded end time and duration. Startup resolves interrupted sessions
using the persisted heartbeat. See [players](players.md).

## Servers and schedules

A server generation is the retained database ID. Only one active instance may
own a name. Removing a server leaves its historical identity intact. Tasks
capture the generation they operate on and revalidate it before writing.

Restart schedules target the logical server name stored in their parameters.
`cronjob.managed_purpose` distinguishes managed plans from independent jobs.
Multiple historical plans and execution IDs remain valid. See [cron](cron.md).

## Operations and task results

`operation_journal` retains actor, resources, status, writer ownership and
recovery references independently of server or user deletion. Terminal task
results and safe failure messages remain queryable by ID throughout retention.
Authored failure messages are bounded to 4096 UTF-8 bytes. See [operations](operations.md)
and [recovery](operation-recovery.md) before changing retention or restoring data.

## Restorations and snapshot notes

`restoration` stores source and safety snapshot references, scope, server
generations, exclusions, absence evidence and rollback lineage. Version 1
records remain readable. Rollback requires a version 2 scope with recorded
paths and mappings, matching identities and an available safety snapshot.
`snapshot_notes` keys each note by repository and full snapshot ID. See
[snapshot recovery](../../docs/snapshot-recovery.md) for the write boundaries.
