"""Application-owned resources and lifecycle composition."""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Coroutine,
    Iterator,
)
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar

from .runtime_resources import bind_runtime

if TYPE_CHECKING:
    from .archive.uploads import ArchiveUploadSession
    from .auth.login_code import LoginCodeManager
    from .auth.service import IdentityService
    from .background_tasks.manager import BackgroundTaskManager
    from .chunk_prune.service import ChunkPruneService
    from .config import Settings
    from .cron.manager import CronManager
    from .cron.registry import CronRegistry
    from .cron.restart_scheduler import RestartScheduler
    from .db.database import Database
    from .dns.manager import SimpleDNSManager
    from .dynamic_config import ConfigProxy
    from .dynamic_config.manager import ConfigManager
    from .files.types import UploadSession
    from .log_monitor.monitor import LogMonitor
    from .mcmap.manager import MCMapManager
    from .minecraft.docker.commands import DockerCommands
    from .minecraft.docker.reader import DockerReader
    from .minecraft.manager import DockerMCManager
    from .monitoring.service import RuntimeMonitor
    from .operations.journal import OperationJournal
    from .operations.recovery import RecoveryService
    from .players.heartbeat import HeartbeatManager
    from .players.player_syncer import PlayerSyncer
    from .players.service import PlayerService
    from .players.skin_fetcher import SkinFetcher
    from .runtime_logging import OwnedLogger
    from .self_check.checks.base import SelfCheckDependencies
    from .self_check.service import SelfCheckService
    from .snapshots.commands import SnapshotCommands
    from .snapshots.previews import SnapshotPreviews
    from .snapshots.service import SnapshotService

T = TypeVar("T")


async def _migrate() -> None:
    from .db.migrations import ensure_database_schema

    await ensure_database_schema()


@dataclass(frozen=True)
class RuntimeHooks:
    migrate: Callable[[], Awaitable[None]] = _migrate
    recover: Callable[[Runtime], Awaitable[None]] | None = None


class Runtime:
    def __init__(
        self, settings: Settings | None = None, *,
        hooks: RuntimeHooks | None = None,
    ) -> None:
        if settings is None:
            from .config import Settings

            settings = Settings()  # type: ignore
        from .events.bus import EventBus
        from .operation_admission import ServerWriteAdmission
        from .operations.coordinator import OperationCoordinator
        from .world.locks import ServerOperationLock

        self.settings = settings
        self.server_write_admission = ServerWriteAdmission()
        self.operation_coordinator = OperationCoordinator(self.server_write_admission)
        self.server_operation_lock = ServerOperationLock(self.operation_coordinator)
        self.event_bus = EventBus()
        self.archive_upload_sessions: dict[str, ArchiveUploadSession] = {}
        self.file_upload_sessions: dict[str, UploadSession] = {}
        self.archive_upload_lock = asyncio.Lock()
        self.server_sync_lock = asyncio.Lock()
        self.operation_recovery: RecoveryService | None = None
        self.world_restore_stages: set[str] = set()
        self.hooks = hooks or RuntimeHooks()
        self.journal: OperationJournal | None = None
        self._scratch: Path | None = None
        self._scratch_cleanup_safe = True
        self._temporary_cleanup_safe = True
        self._background: set[asyncio.Task] = set()
        self.requests: set[asyncio.Task] = set()
        self._cleanup = AsyncExitStack()
        self._close_task: asyncio.Task[None] | None = None
        self.started = False
        self.closing = False
        self.closed = False

    @contextmanager
    def bind(self) -> Iterator[None]:
        with bind_runtime(self):
            yield

    @cached_property
    def database(self) -> Database:
        from .db.database import Database

        return Database(self.settings.database_url)

    @cached_property
    def config_manager(self) -> ConfigManager:
        from .dynamic_config.manager import create_config_manager

        with self.bind():
            return create_config_manager(
                session_factory=self.database.session_factory
            )

    @cached_property
    def dynamic_configuration(self) -> ConfigProxy:
        from .dynamic_config import ConfigProxy

        return ConfigProxy(self.config_manager)

    @cached_property
    def app_logger(self) -> OwnedLogger:
        from .logger import create_logger

        with self.bind():
            return create_logger()

    @cached_property
    def audit_logger(self) -> OwnedLogger | None:
        from .audit import create_audit_logger

        with self.bind():
            return create_audit_logger()

    @cached_property
    def docker_mc_manager(self) -> DockerMCManager:
        from .minecraft.manager import DockerMCManager

        with self.bind():
            return DockerMCManager(self.settings.server_path)

    @cached_property
    def docker_reader(self) -> DockerReader:
        from .minecraft.docker.reader import DockerReader

        return DockerReader()

    @cached_property
    def docker_commands(self) -> DockerCommands:
        from .minecraft.docker.commands import DockerCommands

        return DockerCommands()

    @cached_property
    def monitor(self) -> RuntimeMonitor:
        from .monitoring.service import RuntimeMonitor

        return RuntimeMonitor(self.database.session_factory, self.docker_mc_manager, self.docker_reader)

    @cached_property
    def snapshot_service(self) -> SnapshotService | None:
        from .snapshots.notes import SnapshotNotes
        from .snapshots.restic import ResticClient
        from .snapshots.service import SnapshotService

        restic = self.settings.restic
        if restic is None:
            return None
        return SnapshotService(
            ResticClient(
                repository_path=restic.repository_path,
                password=restic.password,
                binary_path=self.settings.restic_binary_path,
            ),
            self.docker_mc_manager,
            SnapshotNotes(self.database.session_factory),
        )

    @cached_property
    def task_manager(self) -> BackgroundTaskManager:
        from .background_tasks.manager import BackgroundTaskManager

        with self.bind():
            return BackgroundTaskManager(self.journal)

    @cached_property
    def snapshot_commands(self) -> SnapshotCommands | None:
        from .snapshots.commands import SnapshotCommands

        with self.bind():
            snapshots = self.snapshot_service
            if snapshots is None:
                return None
            return SnapshotCommands(
                snapshots,
                self.docker_mc_manager,
                self.server_operation_lock,
                self.task_manager,
                self.database.session_factory,
                self.settings.server_path,
                self.snapshot_previews,
            )

    @cached_property
    def snapshot_previews(self) -> SnapshotPreviews | None:
        from .snapshots.previews import SnapshotPreviews

        with self.bind():
            snapshots = self.snapshot_service
            if snapshots is None:
                return None
            return SnapshotPreviews(
                snapshots,
                self.docker_mc_manager,
                self.server_operation_lock,
                self.task_manager,
                self.database.session_factory,
                self.settings.server_path,
            )

    @cached_property
    def chunk_prune_service(self) -> ChunkPruneService:
        from .chunk_prune.service import ChunkPruneService

        with self.bind():
            return ChunkPruneService(
                docker=self.docker_mc_manager,
                operation_lock=self.server_operation_lock,
            )

    @cached_property
    def mcmap_manager(self) -> MCMapManager:
        from .mcmap.manager import MCMapManager

        with self.bind():
            return MCMapManager()

    @cached_property
    def cron_registry(self) -> CronRegistry:
        from .cron.registry import create_cron_registry

        with self.bind():
            return create_cron_registry()

    @cached_property
    def cron_manager(self) -> CronManager:
        from .cron.manager import CronManager

        with self.bind():
            return CronManager()

    @cached_property
    def restart_scheduler(self) -> RestartScheduler:
        from .cron.restart_scheduler import RestartScheduler

        return RestartScheduler(self.cron_manager)

    @cached_property
    def dns_manager(self) -> SimpleDNSManager:
        from .dns.manager import SimpleDNSManager

        with self.bind():
            configuration = self.dynamic_configuration
            return SimpleDNSManager(
                configuration=lambda: configuration.dns,
                docker_manager=self.docker_mc_manager,
            )

    @cached_property
    def login_code_manager(self) -> LoginCodeManager:
        from .auth.login_code import LoginCodeManager

        with self.bind():
            return LoginCodeManager()

    @cached_property
    def skin_fetcher(self) -> SkinFetcher:
        from .players.skin_fetcher import SkinFetcher

        with self.bind():
            return SkinFetcher()

    @cached_property
    def player_service(self) -> PlayerService:
        from .players.identity_resolver import resolve_player_by_name
        from .players.name_filters import is_ignored_player_name
        from .players.service import PlayerService

        with self.bind():
            async def resolve_name(server_id: str, player_name: str):
                with self.bind():
                    return await resolve_player_by_name(server_id, player_name)

            def ignored_name(player_name: str) -> bool:
                with self.bind():
                    return is_ignored_player_name(player_name)

            return PlayerService(
                session_factory=self.database.session_factory,
                publish=self.event_bus.publish,
                spawn=lambda coroutine: self.spawn(
                    coroutine, name="player-skin-update"
                ),
                skin_client=self.skin_fetcher,
                resolve_name=resolve_name,
                ignored_name=ignored_name,
            )

    @cached_property
    def heartbeat_manager(self) -> HeartbeatManager:
        from .players.heartbeat import HeartbeatManager

        with self.bind():
            return HeartbeatManager(self.player_service)

    @cached_property
    def player_syncer(self) -> PlayerSyncer:
        from .players.player_syncer import PlayerSyncer

        with self.bind():
            return PlayerSyncer(self.player_service)

    @cached_property
    def log_monitor(self) -> LogMonitor:
        from .log_monitor.monitor import LogMonitor

        with self.bind():
            return LogMonitor(self.player_service)

    @cached_property
    def identity_service(self) -> IdentityService:
        from .auth.service import IdentityService

        with self.bind():
            return IdentityService(
                settings=self.settings,
                session_factory=self.database.session_factory,
            )

    @cached_property
    def self_check_dependencies(self) -> SelfCheckDependencies:
        from .self_check.checks.base import SelfCheckDependencies

        with self.bind():
            return SelfCheckDependencies(
                settings=self.settings,
                configuration=self.dynamic_configuration,
                minecraft=self.docker_mc_manager,
                snapshots=self.snapshot_service,
                connectivity=self.dns_manager,
                logs=self.log_monitor,
                locks=self.server_operation_lock,
            )

    @cached_property
    def self_check_service(self) -> SelfCheckService:
        from .self_check.service import SelfCheckService

        with self.bind():
            return SelfCheckService(
                session_factory=self.database.session_factory,
                dependencies=self.self_check_dependencies,
            )

    @property
    def scratch_dir(self) -> Path:
        if self._scratch is None:
            self._scratch = Path(tempfile.mkdtemp(prefix="mc-admin-runtime-"))
        return self._scratch

    def spawn(self, coroutine: Coroutine[Any, Any, T], *, name: str) -> asyncio.Task[T]:
        from .operations.context import bind_execution

        if self.closing or self.closed:
            coroutine.close()
            raise RuntimeError("应用正在关闭，不能启动后台工作")
        with self.bind(), bind_execution(None):
            task = asyncio.create_task(coroutine, name=name)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return task

    async def _stop_tasks(self, tasks: set[asyncio.Task]) -> None:
        current = asyncio.current_task()
        pending = [task for task in tasks if task is not current and not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

    async def _recover(self) -> None:
        if self.hooks.recover is not None:
            await self.hooks.recover(self)
            return
        from .operations.execution import recover_runtime

        await recover_runtime(self)

    async def start(self) -> None:
        from .operations.context import bind_execution

        if self.started:
            return
        if self.closed:
            raise RuntimeError("已关闭的运行时不能重新启动，请创建新的运行时")
        with self.bind(), bind_execution(None):
            from .db.database import get_async_session
            from .operations.single_writer import SingleWriterGuard
            from .players import start_player_system

            self.server_write_admission.close()
            try:
                await self._cleanup.enter_async_context(SingleWriterGuard(
                    self.settings.database_url, self.settings.server_path,
                ))
                _ = self.database
                await self.hooks.migrate()
                await self.config_manager.initialize_all_configs()
                await self._recover()
                self.monitor.start()

                previews = self.snapshot_previews
                await self.chunk_prune_service.start()
                if previews is not None:
                    await previews.prepare()

                try:
                    await self.dns_manager.initialize()
                    async with get_async_session() as db:
                        await self.dns_manager.update(db)
                except Exception as exc:  # noqa: BLE001 - optional connectivity cannot prevent local administration
                    from .errors import log_safe_error

                    log_safe_error(exc, "Optional connectivity reconciliation failed")
                await start_player_system()
                await self.cron_manager.initialize()
                if previews is not None:
                    previews.start_janitor()
                self.server_write_admission.open()
                self.started = True
            except BaseException:
                await self.close()
                raise

    async def _close_operation_changes(self) -> None:
        if self.journal is not None:
            self.journal.changes.close()

    async def _close_mcmap_manager(self) -> None:
        resource = vars(self).get("mcmap_manager")
        if resource is None:
            return
        try:
            await resource.close()
        except BaseException:
            self._scratch_cleanup_safe = False
            raise

    async def _close_snapshot_previews(self) -> None:
        resource = vars(self).get("snapshot_previews")
        if resource is None:
            return
        try:
            await resource.close(preserve_artifacts=not self._temporary_cleanup_safe)
        except BaseException:
            self._scratch_cleanup_safe = False
            raise

    async def _close_chunk_prune_service(self) -> None:
        resource = vars(self).get("chunk_prune_service")
        if resource is None:
            return
        await resource.close(preserve_artifacts=not self._temporary_cleanup_safe)

    async def _close_task_manager(self) -> None:
        resource = vars(self).get("task_manager")
        if resource is None:
            return
        try:
            await resource.shutdown()
        except BaseException:
            self._temporary_cleanup_safe = self._scratch_cleanup_safe = False
            raise

    async def _close_uploads(self) -> None:
        if not self._temporary_cleanup_safe:
            return
        if self.archive_upload_sessions:
            from .archive.uploads import close_archive_uploads

            await close_archive_uploads()
        self.file_upload_sessions.clear()

    async def _close_scratch(self) -> None:
        if self._scratch is not None and self._scratch_cleanup_safe:
            await asyncio.to_thread(shutil.rmtree, self._scratch)
            self._scratch = None

    async def _verify_writers_stopped(self) -> None:
        if self.journal is None:
            return
        try:
            records = await self.journal.unsettled()
        except Exception as error:
            self._temporary_cleanup_safe = self._scratch_cleanup_safe = False
            raise RuntimeError("无法验证操作日志中的写入终态；已保留临时产物，请检查操作历史") from error
        unconfirmed = [
            record for record in records
            if not record.writers_stopped or not record.ownership_known or record.processes
        ]
        if unconfirmed:
            self._temporary_cleanup_safe = self._scratch_cleanup_safe = False
            identifiers = ", ".join(record.operation_id for record in unconfirmed[:10])
            raise RuntimeError(
                f"{len(unconfirmed)} 个操作的写入尚未确认结束；已保留临时产物，请检查操作历史：{identifiers}"
            )

    async def close(self) -> None:
        if self.closed:
            return
        from .operations.context import bind_execution
        from .operations.finalization import finalize

        if self._close_task is None:
            self.closing = True
            with self.bind(), bind_execution(None):
                self._close_task = asyncio.create_task(self._close(), name="runtime-close")
        await finalize(self._close_task)

    async def _release_services(self) -> None:
        async with AsyncExitStack() as shutdown:
            shutdown.push_async_callback(self._close_scratch)
            if "app_logger" in vars(self):
                shutdown.callback(self.app_logger.close)
            if "audit_logger" in vars(self) and self.audit_logger is not None:
                shutdown.callback(self.audit_logger.close)
            if "database" in vars(self):
                shutdown.push_async_callback(self.database.close)
            if "docker_reader" in vars(self):
                shutdown.push_async_callback(self.docker_reader.close)
            if "docker_commands" in vars(self):
                shutdown.push_async_callback(self.docker_commands.close)
            shutdown.push_async_callback(self._close_operation_changes)
            shutdown.callback(self.event_bus.close)
            if "login_code_manager" in vars(self):
                shutdown.push_async_callback(self.login_code_manager.close)
            if "dns_manager" in vars(self):
                shutdown.push_async_callback(self.dns_manager.close)

    async def _close(self) -> None:
        self.closing = True
        with self.bind():
            self.server_write_admission.close()
            try:
                async with AsyncExitStack() as shutdown:
                    shutdown.push_async_callback(self._cleanup.aclose)
                    shutdown.push_async_callback(self._release_services)
                    shutdown.push_async_callback(self._close_mcmap_manager)
                    shutdown.push_async_callback(self._close_snapshot_previews)
                    shutdown.push_async_callback(self._close_chunk_prune_service)
                    shutdown.push_async_callback(self._close_uploads)
                    shutdown.push_async_callback(self._verify_writers_stopped)
                    shutdown.push_async_callback(self._close_task_manager)
                    shutdown.push_async_callback(self._stop_tasks, self._background)
                    if "monitor" in vars(self):
                        shutdown.push_async_callback(self.monitor.close)
                    shutdown.push_async_callback(self._stop_tasks, self.requests)
                    if "heartbeat_manager" in vars(self):
                        shutdown.push_async_callback(self.heartbeat_manager.stop)
                    if "log_monitor" in vars(self):
                        shutdown.push_async_callback(self.log_monitor.stop_all)
                    if "player_syncer" in vars(self):
                        shutdown.push_async_callback(self.player_syncer.stop)
                    if "cron_manager" in vars(self):
                        shutdown.push_async_callback(self.cron_manager.shutdown)
            finally:
                self.closed = True

    @asynccontextmanager
    async def lifespan(self) -> AsyncGenerator[None]:
        with self.bind():
            await self.start()
            try:
                yield
            finally:
                await self.close()
