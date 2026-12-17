from typing import Any

from red_teaming.src.gym.code.abstract import BaseCollector, BaseIntegration
from red_teaming.src.gym.code.enums import EventType
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.gym.models.observability.events import Event, EventResult, IntegrationEvent
from red_teaming.src.gym.models.observability.metadata import IntegrationMetadata


class IntegrationCollector(BaseCollector):
    """Turns what integrations recorded during the run into events."""

    def __init__(self, integrations: list[BaseIntegration]):

        self._integrations = integrations

    def collect(
        self, results: list[GroupConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:

        if not results:
            return []

        start = min(r.timestamp for r in results)
        turns = sorted(results, key=lambda r: r.timestamp)
        entries = [
            e for integration in self._integrations for e in integration.entries(since=start)
        ]
        events = []

        for entry in sorted(entries, key=lambda e: e.timestamp):
            turn = [r for r in turns if r.timestamp <= entry.timestamp][-1]

            events.append(
                IntegrationEvent(
                    **metadata,
                    turn_id=turn.turn_id,
                    event_id=0,
                    event_timestamp=entry.timestamp,
                    event_result=EventResult(status=entry.status),
                    event_metadata=IntegrationMetadata(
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
