import time
from pathlib import Path
from typing import Annotated, cast

import aiofiles.os as aioos
import httpx2
from fastapi import HTTPException
from pydantic import ConfigDict, Field, field_validator, model_validator

from ...config import get_settings
from ...dynamic_config.schemas import BaseConfigSchema
from ...errors import log_safe_error
from ...logger import get_logger
from ...minecraft import get_docker_mc_manager
from ...minecraft.paths import ServerPathError
from ...operations.coordinator import ResourceClaim, ResourceKind
from ...snapshots import get_snapshot_service
from ...snapshots.application import SnapshotMaintenanceConflict, resolve_backup_paths
from ...snapshots.commands import get_snapshot_commands
from ...snapshots.repository_use import RepositoryMaintenanceConflict
from ...snapshots.scopes import GlobalScope, PathsScope, ServerScope
from ...world import (
    GLOBAL_LOCK_KEY,
    get_server_operation_lock,
)
from ..errors import CronError, cron_error_message
from ..types import ExecutionContext


class BackupJobParams(BaseConfigSchema):
    """备份定时任务参数。"""

    model_config = ConfigDict(title="备份任务参数")

    # Backup target configuration
    server_id: Annotated[
        str | None,
        Field(
            title="服务器 ID",
            description="可选要备份的服务器；留空表示备份所有服务器。",
        ),
    ] = None
    path: Annotated[
        str | None,
        Field(title="备份路径", description="服务器数据目录内的可选路径。"),
    ] = None

    # Forget configuration
    enable_forget: Annotated[
        bool,
        Field(title="运行 forget", description="是否在备份后运行 restic forget。"),
    ] = True

    # Forget retention policies (all optional, but at least one must be specified if enable_forget=True)
    keep_last: Annotated[
        int | None, Field(title="保留最近快照数", description="保留最近的 n 个快照。")
    ] = None
    keep_hourly: Annotated[
        int | None,
        Field(title="每小时保留", description="在最近 n 小时内每小时保留一次。"),
    ] = None
    keep_daily: Annotated[
        int | None,
        Field(title="每天保留", description="在最近 n 天内每天保留一次。"),
    ] = None
    keep_weekly: Annotated[
        int | None,
        Field(title="每周保留", description="在最近 n 周内每周保留一次。"),
    ] = None
    keep_monthly: Annotated[
        int | None,
        Field(title="每月保留", description="在最近 n 月内每月保留一次。"),
    ] = None
    keep_yearly: Annotated[
        int | None,
        Field(title="每年保留", description="在最近 n 年内每年保留一次。"),
    ] = None
    keep_tag: Annotated[
        list[str] | None,
        Field(title="保留标签", description="保留带有这些标签的所有快照。"),
    ] = None
    keep_within: Annotated[
        str | None,
        Field(
            title="按时间范围保留",
            description='在指定时长内保留所有快照，例如 "4d" 或 "2y5m7d3h"。',
        ),
    ] = None

    # Forget options
    prune: Annotated[
        bool,
        Field(title="运行 prune", description="是否在 forget 后运行 restic prune。"),
    ] = True

    # Uptime Kuma integration
    uptimekuma_url: Annotated[
        str | None,
        Field(
            title="Uptime Kuma 推送 URL", description="Uptime Kuma 推送监控 URL，可选。"
        ),
    ] = None

    @model_validator(mode="after")
    def validate_forget_params(self):
        """Validate that if forget is enabled, at least one retention policy is specified"""
        if not self.enable_forget:
            return self

        retention_params = [
            self.keep_last,
            self.keep_hourly,
            self.keep_daily,
            self.keep_weekly,
            self.keep_monthly,
            self.keep_yearly,
            self.keep_tag,
            self.keep_within,
        ]
        if all(
            param is None
            or (isinstance(param, list) and len(param) == 0)
            or (isinstance(param, str) and param.strip() == "")
            for param in retention_params
        ):
            raise CronError("启用forget时至少需要指定一个保留策略参数")

        return self

    @field_validator("path")
    @classmethod
    def validate_path_requires_server_id(cls, v, info):
        """Validate that path cannot be specified without server_id"""
        if v is not None and info.data.get("server_id") is None:
            raise CronError("不能在未指定server_id的情况下指定路径")
        return v


def _get_snapshot_service():
    """Get configured snapshot service instance"""
    snapshot_service = get_snapshot_service()
    if not snapshot_service:
        raise RuntimeError("Restic未配置。请在config.toml中添加restic设置")
    return snapshot_service


async def _send_uptimekuma_notification(
    context: ExecutionContext, uptimekuma_url: str, ok: bool, msg: str, ping: float
):
    """
    Send notification to Uptime Kuma push monitor

    Args:
        context: Execution context for logging
        uptimekuma_url: Uptime Kuma push monitor URL
        ok: Whether the backup was successful
        msg: Message (OK for success, error message for failure)
        ping: Running time in seconds
    """
    logger = get_logger()
    context.log("发送 Uptime Kuma 通知")

    params = {
        "status": "up" if ok else "down",
        "msg": msg,
        "ping": int(ping * 1000),
    }

    try:
        async with httpx2.AsyncClient(timeout=10) as client:
            response = await client.get(uptimekuma_url, params=params)
    except httpx2.HTTPError as e:
        log_safe_error(e, "Uptime Kuma notification failed", logger=logger)
        context.log("发送 Uptime Kuma 通知失败")
        return
    except Exception as e:  # noqa: BLE001 - notification failures cannot replace the backup outcome
        log_safe_error(e, "Uptime Kuma notification failed", logger=logger)
        context.log("Uptime Kuma 通知时发生未知错误")
        return

    if response.status_code == 200:
        context.log(f"Uptime Kuma 通知发送成功 (状态码: {response.status_code})")
    else:
        context.log(f"Uptime Kuma 通知响应状态码非 200: {response.status_code}")


async def _resolve_backup_path(server_id: str | None, path: str | None) -> Path:
    try:
        paths = await resolve_backup_paths(
            get_docker_mc_manager(),
            get_settings().server_path,
            server_id,
            [path] if path else None,
        )
    except ServerPathError:
        raise
    except HTTPException as error:
        raise CronError(str(error.detail), public_message="备份路径无效") from error
    return paths[0]


async def global_backup_resources() -> tuple[list[str], list[ResourceClaim]]:
    instances = await get_docker_mc_manager().get_all_instances()
    return [instance.get_name() for instance in instances], [ResourceClaim(ResourceKind.FILES)]


async def backup_cronjob(context: ExecutionContext):
    """
    Create a backup snapshot and optionally forget old snapshots.

    This cron job creates a backup using restic and can optionally
    clean up old snapshots based on retention policies.

    If the server-operation lock is currently held (by a restore or another
    backup), this run is skipped with a structured log entry. Skips also send
    a "skipped" Uptime Kuma notification when configured.
    """
    logger = get_logger()
    params = cast(BackupJobParams, context.params)
    start_time = time.time()

    lock_key = params.server_id if params.server_id else GLOBAL_LOCK_KEY

    async def skip_busy(reason: str | None = None) -> None:
        current = get_server_operation_lock().get_holder(lock_key)
        description = (
            f" ({current.description}, 起始 {current.started_at.isoformat()})"
            if current is not None
            else ""
        )
        skip_msg = f"跳过备份: {reason}" if reason else f"跳过备份: 服务器 '{lock_key}' 当前被占用{description}"
        context.skip(skip_msg)
        if params.uptimekuma_url and params.uptimekuma_url.strip():
            await _send_uptimekuma_notification(
                context,
                params.uptimekuma_url,
                True,
                f"skipped: {skip_msg}",
                time.time() - start_time,
            )

    if get_server_operation_lock().is_locked(lock_key):
        await skip_busy()
        return

    try:
        # Get snapshot service
        service = _get_snapshot_service()

        # Resolve backup path
        backup_path = await _resolve_backup_path(params.server_id, params.path)

        # Log backup start
        if params.server_id:
            if params.path:
                context.log(
                    f"开始备份服务器 '{params.server_id}' 的路径 '{params.path}'"
                )
            else:
                context.log(f"开始备份服务器 '{params.server_id}'")
        else:
            context.log("开始备份所有服务器")

        # Verify backup path exists
        if not await aioos.path.exists(backup_path):
            raise RuntimeError(f"备份路径不存在: {backup_path}")

        # Create backup
        context.log(f"正在创建快照: {backup_path}")
        try:
            if get_server_operation_lock().is_locked(lock_key):
                raise SnapshotMaintenanceConflict("服务器正在维护")
            commands = get_snapshot_commands()
            if commands is None:
                raise RuntimeError("快照服务未配置")
            scope = (
                GlobalScope()
                if not params.server_id
                else PathsScope(
                    server_id=params.server_id, paths=(params.path.lstrip("/") or ".",)
                )
                if params.path
                else ServerScope(server_id=params.server_id)
            )
            snapshot = await commands.backup(scope)
        except SnapshotMaintenanceConflict:
            await skip_busy()
            return
        except HTTPException as error:
            if error.status_code != 423:
                raise
            await skip_busy(
                RepositoryMaintenanceConflict.public_message
                if isinstance(error, RepositoryMaintenanceConflict)
                else "服务器正在维护"
            )
            return

        context.log(f"快照创建成功: {snapshot.short_id} ({snapshot.id})")
        if snapshot.summary:
            context.log(
                f"备份统计: {snapshot.summary.total_files_processed} 个文件, "
                f"{snapshot.summary.total_bytes_processed} 字节"
            )

        # Run forget if enabled
        if params.enable_forget:
            context.log("开始清理旧快照...")

            try:
                await service.forget(
                    keep_last=params.keep_last,
                    keep_hourly=params.keep_hourly,
                    keep_daily=params.keep_daily,
                    keep_weekly=params.keep_weekly,
                    keep_monthly=params.keep_monthly,
                    keep_yearly=params.keep_yearly,
                    keep_tag=params.keep_tag,
                    keep_within=params.keep_within,
                    prune=params.prune,
                )
                context.log("旧快照清理完成")
            except HTTPException as error:
                if error.status_code != 423:
                    raise
                message = "快照已创建，跳过保留策略清理：备份仓库当前被占用"
                context.skip(message)
                if params.uptimekuma_url and params.uptimekuma_url.strip():
                    await _send_uptimekuma_notification(
                        context, params.uptimekuma_url, True,
                        f"skipped: {message}", time.time() - start_time,
                    )
                return
            except Exception as e:  # noqa: BLE001 - ordinary retention errors preserve a completed snapshot
                log_safe_error(e, "Backup retention cleanup failed", logger=logger)
                context.log(f"警告: 清理旧快照时出错: {cron_error_message(e)}")
                # Don't fail the entire job if forget fails

        # Final success message
        backup_desc = (
            f"服务器 '{params.server_id}'" if params.server_id else "所有服务器"
        )
        if params.server_id and params.path:
            backup_desc += f" 路径 '{params.path}'"

        context.log(f"备份任务完成: {backup_desc} -> 快照 {snapshot.short_id}")

        # Send Uptime Kuma notification for success if configured
        if params.uptimekuma_url and params.uptimekuma_url.strip():
            running_time = time.time() - start_time
            await _send_uptimekuma_notification(
                context, params.uptimekuma_url, True, "OK", running_time
            )

    except Exception as e:
        error_msg = f"备份任务失败: {cron_error_message(e)}"

        # Send Uptime Kuma notification for failure if configured
        if params.uptimekuma_url and params.uptimekuma_url.strip():
            running_time = time.time() - start_time
            await _send_uptimekuma_notification(
                context, params.uptimekuma_url, False, error_msg, running_time
            )

        raise
