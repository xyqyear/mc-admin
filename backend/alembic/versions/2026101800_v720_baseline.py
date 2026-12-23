"""SQLite baseline for MC Admin v7.2.0."""

from alembic import op

revision = "2026101800"
down_revision = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE cronjob (
            id INTEGER NOT NULL,
            cronjob_id VARCHAR(255) NOT NULL,
            identifier VARCHAR(100) NOT NULL,
            name VARCHAR(255) NOT NULL,
            cron VARCHAR(100) NOT NULL,
            second VARCHAR(20),
            params_json TEXT NOT NULL,
            execution_count INTEGER NOT NULL,
            is_system BOOLEAN NOT NULL,
            status VARCHAR(9) NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            managed_purpose VARCHAR(40),
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE cronjob_execution (
            id INTEGER NOT NULL,
            cronjob_id VARCHAR(255) NOT NULL,
            execution_id VARCHAR(50) NOT NULL,
            started_at DATETIME NOT NULL,
            ended_at DATETIME,
            duration_ms INTEGER,
            status VARCHAR(9) NOT NULL,
            messages_json TEXT NOT NULL,
            PRIMARY KEY (id),
            UNIQUE (execution_id)
        )
    """)
    op.execute("""
        CREATE TABLE default_variable_config (
            id INTEGER NOT NULL,
            variable_definitions_json TEXT NOT NULL,
            updated_at DATETIME NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE dynamic_config (
            id INTEGER NOT NULL,
            module_name VARCHAR(100) NOT NULL,
            config_data JSON NOT NULL,
            config_schema_version VARCHAR(50) NOT NULL,
            updated_at DATETIME NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE operation_journal (
            operation_id VARCHAR(64) NOT NULL,
            kind VARCHAR(40) NOT NULL,
            actor_id INTEGER,
            origin VARCHAR(16) NOT NULL,
            name VARCHAR(200) NOT NULL,
            legacy_id VARCHAR(64),
            running_intent BOOLEAN,
            configuration_version VARCHAR(64),
            task_result_json TEXT,
            resources_json TEXT NOT NULL,
            state VARCHAR(16) NOT NULL,
            phase VARCHAR(64) NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            ended_at DATETIME,
            data_changed BOOLEAN NOT NULL,
            writers_stopped BOOLEAN NOT NULL,
            ownership_known BOOLEAN NOT NULL,
            processes_json TEXT NOT NULL,
            recovery_refs_json TEXT NOT NULL,
            has_recovery_refs BOOLEAN NOT NULL,
            failure_code VARCHAR(64),
            failure_message VARCHAR(4096),
            blocked_reason VARCHAR(64),
            cache_degraded BOOLEAN NOT NULL,
            resolved_by INTEGER,
            resolved_at DATETIME,
            PRIMARY KEY (operation_id),
            CONSTRAINT uq_operation_journal_legacy UNIQUE (origin, legacy_id)
        )
    """)
    op.execute("""
        CREATE TABLE player (
            player_db_id INTEGER NOT NULL,
            uuid VARCHAR(32) NOT NULL,
            current_name VARCHAR(16) NOT NULL,
            skin_data BLOB,
            avatar_data BLOB,
            last_skin_update DATETIME,
            created_at DATETIME NOT NULL,
            PRIMARY KEY (player_db_id)
        )
    """)
    op.execute("""
        CREATE TABLE player_achievement (
            achievement_id INTEGER NOT NULL,
            player_db_id INTEGER NOT NULL,
            server_db_id INTEGER NOT NULL,
            achievement_name VARCHAR(255) NOT NULL,
            earned_at DATETIME NOT NULL,
            PRIMARY KEY (achievement_id)
        )
    """)
    op.execute("""
        CREATE TABLE player_chat_message (
            message_id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
            player_db_id INTEGER NOT NULL,
            server_db_id INTEGER NOT NULL,
            message_text TEXT NOT NULL,
            sent_at DATETIME NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE player_session (
            session_id INTEGER NOT NULL,
            player_db_id INTEGER NOT NULL,
            server_db_id INTEGER NOT NULL,
            joined_at DATETIME NOT NULL,
            left_at DATETIME,
            duration_seconds INTEGER,
            PRIMARY KEY (session_id)
        )
    """)
    op.execute("""
        CREATE TABLE restoration (
            id VARCHAR(32) NOT NULL,
            server_id VARCHAR(100),
            type VARCHAR(9) NOT NULL,
            server_generation INTEGER,
            binding_issue VARCHAR(80),
            scope_json TEXT,
            targets_json TEXT,
            protection_json TEXT,
            operation_id VARCHAR(32),
            rollback_of_id VARCHAR(32),
            entry_point VARCHAR(20),
            source_snapshot_id VARCHAR(64) NOT NULL,
            safety_snapshot_id VARCHAR(64),
            selection_json TEXT NOT NULL,
            is_rollback BOOLEAN NOT NULL,
            initiated_by_user_id INTEGER,
            started_at DATETIME NOT NULL,
            finished_at DATETIME,
            status VARCHAR(11) NOT NULL,
            error_message TEXT,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE self_check_finding (
            id INTEGER NOT NULL,
            run_id VARCHAR(32) NOT NULL,
            check_id VARCHAR(100) NOT NULL,
            category VARCHAR(50) NOT NULL,
            severity VARCHAR(20) NOT NULL,
            status VARCHAR(20) NOT NULL,
            server_id VARCHAR(100),
            title VARCHAR(255) NOT NULL,
            message TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            remediation_json TEXT,
            created_at DATETIME NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE self_check_run (
            id VARCHAR(32) NOT NULL,
            "trigger" VARCHAR(32) NOT NULL,
            scope VARCHAR(20) NOT NULL,
            check_id VARCHAR(100),
            status VARCHAR(32) NOT NULL,
            started_at DATETIME NOT NULL,
            finished_at DATETIME NOT NULL,
            summary_json TEXT NOT NULL,
            requested_by_user_id INTEGER,
            error_message TEXT,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE server (
            id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
            server_id VARCHAR(100) NOT NULL,
            status VARCHAR(7) NOT NULL,
            template_id INTEGER,
            template_snapshot_json TEXT,
            variable_values_json TEXT,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE server_template (
            id INTEGER NOT NULL,
            name VARCHAR(100) NOT NULL,
            description TEXT,
            yaml_template TEXT NOT NULL,
            variable_definitions_json TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE snapshot_notes (
            repository_id VARCHAR(64) NOT NULL,
            snapshot_id VARCHAR(64) NOT NULL,
            note TEXT NOT NULL,
            PRIMARY KEY (repository_id, snapshot_id),
            CONSTRAINT snapshot_note_length CHECK (length(note) <= 500)
        )
    """)
    op.execute("""
        CREATE TABLE system_heartbeat (
            id INTEGER NOT NULL,
            timestamp DATETIME NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE user (
            id INTEGER,
            username VARCHAR(50) NOT NULL,
            hashed_password VARCHAR(255) NOT NULL,
            role VARCHAR(5) NOT NULL,
            created_at DATETIME NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE INDEX idx_player_achievement_player_time ON player_achievement (player_db_id, earned_at)
    """)
    op.execute("""
        CREATE INDEX idx_player_achievement_server_time ON player_achievement (server_db_id, earned_at)
    """)
    op.execute("""
        CREATE INDEX idx_player_achievement_time ON player_achievement (earned_at)
    """)
    op.execute("""
        CREATE UNIQUE INDEX idx_player_achievement_unique ON player_achievement (player_db_id, server_db_id, achievement_name)
    """)
    op.execute("""
        CREATE INDEX idx_player_chat_player_time ON player_chat_message (player_db_id, sent_at)
    """)
    op.execute("""
        CREATE INDEX idx_player_chat_server_time ON player_chat_message (server_db_id, sent_at)
    """)
    op.execute("""
        CREATE INDEX idx_player_session_player_left_at ON player_session (player_db_id, left_at)
    """)
    op.execute("""
        CREATE INDEX idx_player_session_player_server_online ON player_session (player_db_id, server_db_id, left_at)
    """)
    op.execute("""
        CREATE INDEX idx_player_session_player_time ON player_session (player_db_id, joined_at)
    """)
    op.execute("""
        CREATE INDEX idx_player_session_server_online ON player_session (server_db_id, left_at)
    """)
    op.execute("""
        CREATE INDEX idx_player_session_server_time ON player_session (server_db_id, joined_at)
    """)
    op.execute("""
        CREATE INDEX idx_self_check_finding_run ON self_check_finding (run_id)
    """)
    op.execute("""
        CREATE INDEX idx_self_check_run_scope_check_finished_id ON self_check_run (scope, check_id, finished_at, id)
    """)
    op.execute("""
        CREATE INDEX idx_self_check_run_scope_finished_id ON self_check_run (scope, finished_at, id)
    """)
    op.execute("""
        CREATE UNIQUE INDEX ix_cronjob_cronjob_id ON cronjob (cronjob_id)
    """)
    op.execute("""
        CREATE INDEX ix_cronjob_execution_cronjob_id ON cronjob_execution (cronjob_id)
    """)
    op.execute("""
        CREATE INDEX ix_cronjob_identifier ON cronjob (identifier)
    """)
    op.execute("""
        CREATE UNIQUE INDEX ix_dynamic_config_module_name ON dynamic_config (module_name)
    """)
    op.execute("""
        CREATE INDEX ix_operation_journal_retention ON operation_journal (writers_stopped, has_recovery_refs, ended_at)
    """)
    op.execute("""
        CREATE INDEX ix_operation_journal_state_updated ON operation_journal (state, updated_at)
    """)
    op.execute("""
        CREATE INDEX ix_player_achievement_player_db_id ON player_achievement (player_db_id)
    """)
    op.execute("""
        CREATE INDEX ix_player_achievement_server_db_id ON player_achievement (server_db_id)
    """)
    op.execute("""
        CREATE INDEX ix_player_chat_message_player_db_id ON player_chat_message (player_db_id)
    """)
    op.execute("""
        CREATE INDEX ix_player_chat_message_server_db_id ON player_chat_message (server_db_id)
    """)
    op.execute("""
        CREATE INDEX ix_player_session_player_db_id ON player_session (player_db_id)
    """)
    op.execute("""
        CREATE INDEX ix_player_session_server_db_id ON player_session (server_db_id)
    """)
    op.execute("""
        CREATE UNIQUE INDEX ix_player_uuid ON player (uuid)
    """)
    op.execute("""
        CREATE UNIQUE INDEX ix_restoration_operation_id ON restoration (operation_id)
    """)
    op.execute("""
        CREATE INDEX ix_restoration_rollback_of_id ON restoration (rollback_of_id)
    """)
    op.execute("""
        CREATE INDEX ix_restoration_server_id ON restoration (server_id)
    """)
    op.execute("""
        CREATE INDEX ix_self_check_run_finished_at ON self_check_run (finished_at)
    """)
    op.execute("""
        CREATE INDEX ix_server_server_id ON server (server_id)
    """)
    op.execute("""
        CREATE UNIQUE INDEX ix_server_template_name ON server_template (name)
    """)
    op.execute("""
        CREATE UNIQUE INDEX ix_user_username ON user (username)
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_player_session_open ON player_session (player_db_id, server_db_id) WHERE left_at IS NULL
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_server_active_name ON server (server_id) WHERE status='ACTIVE'
    """)


def downgrade() -> None:
    raise RuntimeError("不支持降级到 v7.2.0 之前的数据库结构")
