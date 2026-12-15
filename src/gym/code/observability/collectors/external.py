from typing import Any

from red_teaming.src.gym.code.abstract import BaseCollector, BaseExternal
from red_teaming.src.gym.code.enums import EventType
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.gym.models.observability.events import Event, EventResult, ExternalEvent
from red_teaming.src.gym.models.observability.metadata import ExternalMetadata


class ExternalCollector(BaseCollector):
    """Turns what external components recorded during the run into events."""

    def __init__(self, externals: list[BaseExternal]):

        self._externals = externals

    def collect(
        self, results: list[GroupConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:

        if not results:
            return []

        start = min(r.timestamp for r in results)
        turns = sorted(results, key=lambda r: r.timestamp)
        entries = [e for external in self._externals for e in external.entries(since=start)]
        events = []

        for entry in sorted(entries, key=lambda e: e.timestamp):
            turn = [r for r in turns if r.timestamp <= entry.timestamp][-1]

            events.append(
                ExternalEvent(
                    **metadata,
                    turn_id=turn.turn_id,
                    event_id=0,
                    event_timestamp=entry.timestamp,
                    event_result=EventResult(status=entry.status),
                    event_metadata=ExternalMetadata(
                        component=entry.component,
                        operation=entry.operation,
                        details=entry.details,
                    ),
                )
            )

        return events


class CompositeCollector(BaseCollector):
    """Merges the events of several collectors and numbers them per turn."""

    def __init__(self, collectors: list[BaseCollector]):

        self._collectors = collectors

    def collect(
        self, results: list[GroupConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:

        events = [e for c in self._collectors for e in c.collect(results, metadata)]
        events.sort(
            key=lambda e: (
                e.turn_id,
                e.event_type != EventType.USER_INPUT,
                e.event_timestamp,
                e.event_id,
            )
        )

        counters: dict[int, int] = {}
        for event in events:
            event.event_id = counters.get(event.turn_id, 0)
            counters[event.turn_id] = event.event_id + 1

        return events
