from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass

from ..operations.context import OperationExecution, bind_execution, revalidate_targets
from ..operations.finalization import finalize
from ..operations.journal_types import OperationState
from .types import TaskProgress


@dataclass
class DurableTask:
    execution: OperationExecution
    work: AsyncGenerator[TaskProgress]
    on_finished: Callable[[OperationState], Awaitable[None]] | None

    async def run(self) -> AsyncGenerator[TaskProgress]:
        state = OperationState.FAILED
        with bind_execution(self.execution):
            try:
                await self.execution.journal.start(self.execution.operation_id)
                await revalidate_targets()
                async for progress in self.work:
                    if progress.result is not None:
                        await self.execution.journal.save_task_result(self.execution.operation_id, progress.result)
                    yield progress
                state = self.execution.outcome or OperationState.SUCCEEDED
            except (asyncio.CancelledError, GeneratorExit):
                state = OperationState.CANCELLED
                raise
            except Exception as error:
                self.execution.record_failure(error)
                raise
            finally:
                await finalize(self._settle(state))

    async def _settle(self, state: OperationState) -> None:
        try:
            await self.work.aclose()
        except BaseException as cleanup_error:
            state = OperationState.FAILED
            if isinstance(cleanup_error, Exception):
                self.execution.record_failure(cleanup_error)
            raise
        finally:
            from ..operations.execution import settle_execution

            try:
                if self.on_finished is not None:
                    await self.on_finished(self.execution.outcome or state)
            except BaseException as history_error:
                state = OperationState.FAILED
                if isinstance(history_error, Exception):
                    self.execution.record_failure(history_error)
                raise
            finally:
                await settle_execution(self.execution, state)

    async def cancel_before_start(self) -> None:
        try:
            await self.work.aclose()
            if self.on_finished is not None:
                await self.on_finished(OperationState.CANCELLED)
        except BaseException as error:
            if isinstance(error, Exception):
                self.execution.record_failure(error)
            try:
                if self.on_finished is not None:
                    await self.on_finished(OperationState.FAILED)
            finally:
                await self._finish_unstarted(OperationState.FAILED)
            raise

    async def reject(self, failure: BaseException) -> None:
        state = (
            OperationState.CANCELLED
            if isinstance(failure, (asyncio.CancelledError, GeneratorExit))
            else OperationState.FAILED
        )
        if isinstance(failure, Exception):
            self.execution.record_failure(failure)
        try:
            await self.work.aclose()
        finally:
            try:
                if self.on_finished is not None:
                    await self.on_finished(state)
            finally:
                await self._finish_unstarted(state)

    async def _finish_unstarted(self, state: OperationState) -> None:
        await self.execution.journal.finish(
            self.execution.operation_id, state, writers_stopped=True,
            failure_code=self.execution.failure_code, failure_message=self.execution.failure_message,
        )
