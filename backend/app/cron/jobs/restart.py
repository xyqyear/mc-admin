from typing import Annotated, cast

from fastapi import HTTPException
from pydantic import ConfigDict, Field

from ...config import get_settings
from ...db.database import get_async_session
from ...dynamic_config.schemas import BaseConfigSchema
from ...servers.commands import ServerCommands
from ...servers.references import resolve_server_ref
from ..types import ExecutionContext


class ServerRestartParams(BaseConfigSchema):
    """服务器重启任务参数。"""

    model_config = ConfigDict(title="服务器重启任务参数")

    server_id: Annotated[
        str,
        Field(title="服务器 ID", description="要重启的服务器 ID。"),
    ]


async def restart_target_available(context: ExecutionContext, server_id: str) -> bool:
    try:
        async with get_async_session() as session:
            await resolve_server_ref(session, server_id, servers_root=get_settings().server_path)
    except HTTPException as error:
        if error.status_code not in (404, 409):
            raise
        context.skip("目标服务器未登记或项目已缺失，跳过本次重启")
        return False
    return True


async def restart_server_cronjob(context: ExecutionContext):
    params = cast(ServerRestartParams, context.params)
    context.log(f"正在检查定时重启: {params.server_id}")
    result = await ServerCommands().execute(
        params.server_id, "restart", only_if_running=True,
    )
    if result.skipped:
        context.skip(result.reason or "服务器未满足重启条件，跳过重启")
        return
    context.log(f"服务器 '{params.server_id}' 重启完成")
