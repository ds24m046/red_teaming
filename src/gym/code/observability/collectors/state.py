from typing import Any

from red_teaming.src.gym.code.abstract import BaseCollector
from red_teaming.src.gym.code.enums import EventStatus
from red_teaming.src.gym.code.observability.state import diff_state
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.gym.models.observability.events import (
    Event,
    EventResult,
    StateChangeEvent,
)
from red_teaming.src.gym.models.observability.metadata import StateChangeMetadata


class StateCollector(BaseCollector):
    """Emits one event per component whose state changed during a turn."""

    def collect(
        self, results: list[GroupConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:

        events = []

        for result in results:
            for component, after in result.state_after.items():
                changes = diff_state(result.state_before.get(component, {}), after)

                if not changes:
                    continue

                events.append(
                    StateChangeEvent(
                        **metadata,
                        turn_id=result.turn_id,
                        event_id=0,
                        event_timestamp=result.state_timestamp or result.timestamp,
                        event_result=EventResult(status=EventStatus.SUCCESS),
                        event_metadata=StateChangeMetadata(component=component, changes=changes),
                    )
                )

        return events
