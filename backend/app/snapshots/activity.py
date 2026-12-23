from contextlib import ExitStack

from fastapi import HTTPException

from ..operation_admission import get_server_write_admission
from .scopes import GlobalScope, ResolvedScope


class SnapshotActivity:
    def __init__(self, message: str) -> None:
        self._message = message
        self._active: dict[str, ResolvedScope] = {}

    def require_deletable(self, server_id: str) -> None:
        for task_id, resolved in self._active.items():
            if isinstance(resolved.scope, GlobalScope) or any(
                ref.server_id == server_id for ref in resolved.servers
            ):
                raise HTTPException(
                    status_code=423,
                    detail={
                        "code": "snapshot_task_active",
                        "task_id": task_id,
                        "message": self._message,
                    },
                )

    def retain(self, stack: ExitStack, task_id: str, resolved: ResolvedScope) -> None:
        admission = get_server_write_admission()
        stack.enter_context(
            admission.write_global()
            if isinstance(resolved.scope, GlobalScope)
            else admission.write([ref.server_id for ref in resolved.servers])
        )
        self._active[task_id] = resolved
        stack.callback(self._active.pop, task_id, None)
