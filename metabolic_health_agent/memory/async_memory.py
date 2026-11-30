"""Asynchronous background memory consolidation to prevent UI/turn blocking."""

import asyncio
from typing import Any

from ..observability.logger import get_logger
from .compaction import HistoryCompactor
from .store import HealthMemoryStore, get_memory_store

_logger = get_logger("metabolic_health_agent.async_memory")


class AsyncMemoryManager:
    """Runs memory compaction and SQLite persistence in background asyncio tasks."""

    def __init__(
        self,
        store: HealthMemoryStore | None = None,
        compactor: HistoryCompactor | None = None,
    ) -> None:
        self.store = store or get_memory_store()
        self.compactor = compactor or HistoryCompactor()
        self._pending_tasks: set[asyncio.Task[Any]] = set()

    async def consolidate_session_async(self, session_id: str) -> None:
        """Compact and persist session summary asynchronously without blocking."""
        messages = self.store.get_messages(session_id)
        if not messages:
            return
        result = self.compactor.compact(messages)
        if result.compacted_summary:
            await asyncio.to_thread(
                self.store.save_memory_summary,
                session_id,
                result.compacted_summary,
                result.original_turns - result.retained_turns,
            )
            _logger.info(
                "async_memory_consolidated",
                extra={
                    "extra_meta": {
                        "session_id": session_id,
                        "original_turns": result.original_turns,
                        "retained_turns": result.retained_turns,
                        "tokens_after": result.estimated_tokens_after,
                    }
                },
            )

    def schedule_consolidation(self, session_id: str) -> asyncio.Task[Any] | None:
        """Schedule background memory consolidation on the active event loop."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return None

        task = loop.create_task(self.consolidate_session_async(session_id))
        self._pending_tasks.add(task)
        task.add_done_callback(self._pending_tasks.discard)
        return task
