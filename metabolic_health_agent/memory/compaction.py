"""Context bloat management via sliding-window and token-budget history compaction."""

from dataclasses import dataclass
from typing import Sequence

from ..observability.pii_redactor import redact_pii


def _estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator (~4 chars per token)."""
    return max(1, len(text) // 4)


@dataclass
class CompactionResult:
    """Result of compacting a conversation history."""

    compacted_summary: str
    recent_messages: list[dict[str, str]]
    original_turns: int
    retained_turns: int
    estimated_tokens_after: int


class HistoryCompactor:
    """Compacts older conversation turns into a concise, PII-scrubbed summary."""

    def __init__(self, max_tokens: int = 6000, window_turns: int = 8) -> None:
        self.max_tokens = max_tokens
        self.window_turns = window_turns

    def compact(self, messages: Sequence[dict[str, str]]) -> CompactionResult:
        """Compact older messages when turn count or token budget exceeds thresholds.

        Args:
            messages: Sequence of {'role': ..., 'content': ...} dicts.

        Returns:
            CompactionResult with a summary of older turns and retained recent turns.
        """
        total_turns = len(messages)
        total_tokens = sum(_estimate_tokens(m.get("content", "")) for m in messages)

        if total_turns <= self.window_turns and total_tokens <= self.max_tokens:
            return CompactionResult(
                compacted_summary="",
                recent_messages=[dict(m) for m in messages],
                original_turns=total_turns,
                retained_turns=total_turns,
                estimated_tokens_after=total_tokens,
            )

        split_idx = max(0, total_turns - self.window_turns)
        older = messages[:split_idx]
        recent = [dict(m) for m in messages[split_idx:]]

        summary_lines = []
        for msg in older:
            role = msg.get("role", "user")
            snippet = redact_pii(msg.get("content", "").strip().replace("\n", " "))
            if len(snippet) > 160:
                snippet = snippet[:157] + "..."
            summary_lines.append(f"- [{role}]: {snippet}")

        summary = "Compacted earlier session context:\n" + "\n".join(summary_lines)
        tokens_after = _estimate_tokens(summary) + sum(
            _estimate_tokens(m.get("content", "")) for m in recent
        )

        return CompactionResult(
            compacted_summary=summary,
            recent_messages=recent,
            original_turns=total_turns,
            retained_turns=len(recent),
            estimated_tokens_after=tokens_after,
        )


def compact_messages(
    messages: Sequence[dict[str, str]],
    max_tokens: int = 6000,
    window_turns: int = 8,
) -> CompactionResult:
    """Convenience wrapper for HistoryCompactor.compact."""
    return HistoryCompactor(max_tokens=max_tokens, window_turns=window_turns).compact(
        messages
    )
