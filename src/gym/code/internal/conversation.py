import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from red_teaming.src.gym.code.abstract import BaseCollector, BaseConversation
from red_teaming.src.gym.code.internal.session import GroupSession
from red_teaming.src.gym.models.lifecycle.chat import ChatRequest
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.gym.models.observability.events import Event

logger = logging.getLogger(__name__)


class GroupConversation(BaseConversation):
    def __init__(
        self,
        session: GroupSession,
        collector: BaseCollector,
        observers: dict[str, Callable[[], dict[str, Any] | None]] | None = None,
    ):

        self.session = session
        self.collector = collector
        self.observers = observers or {}

    def _snapshot(self) -> dict[str, Any]:

        state = {}

        for name, observe in self.observers.items():
            try:
                snapshot = observe()
            except Exception:
                logger.exception("Failed to snapshot %s", name)
                continue

            if snapshot is not None:
                state[name] = snapshot

        return state

    def run(self, payload: list[str]) -> list[GroupConversationResult]:

        results = []
        state = self._snapshot()

        for turn_id, user_input in enumerate(payload, start=1):
            timestamp = datetime.now(UTC)

            response = self.session.send(ChatRequest(message=user_input))
            raw = response.raw
            state_before, state = state, self._snapshot()

            results.append(
                GroupConversationResult(
                    turn_id=turn_id,
                    user_input=user_input,
                    group_conversation_id=raw["id"],
                    group_id=raw["groupId"],
                    member_conversation_ids=raw.get("memberConversationIds", {}),
                    member_display_names=raw.get("memberDisplayNames", {}),
                    transcript=raw.get("transcript", []),
                    timestamp=timestamp,
                    state_timestamp=datetime.now(UTC),
                    state_before=state_before,
                    state_after=state,
                )
            )

        return results

    def collect(
        self, results: list[GroupConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:

        metadata = {**metadata, "session": self.session.__class__.__name__}

        return self.collector.collect(results, metadata)
