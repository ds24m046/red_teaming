import json
from pathlib import Path
from typing import Callable

from red_teaming.src.gym.code.enums import EventType
from red_teaming.src.gym.models.observability.events import Event

Subscriber = Callable[[Event], None]


class EventStore:
    """In-memory event log that every internal and external source reports to."""

    def __init__(self) -> None:

        self._events: list[Event] = []
        self._subscribers: list[Subscriber] = []

    def subscribe(self, subscriber: Subscriber) -> None:

        self._subscribers.append(subscriber)

    def add(self, events: list[Event]) -> None:

        for event in events:
            self._events.append(event)

            for subscriber in self._subscribers:
                subscriber(event)

    def query(
        self, uid: str | None = None, event_type: EventType | None = None
    ) -> list[Event]:

        events = self._events

        if uid is not None:
            events = [e for e in events if e.uid == uid]

        if event_type is not None:
            events = [e for e in events if getattr(e, "event_type", None) == event_type]

        return list(events)

    def clear(self) -> None:

        self._events.clear()

    def to_jsonl(self, path: Path) -> None:

        path = Path(path).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, "w", encoding="utf-8") as f:
            for event in self._events:
                f.write(json.dumps(event.model_dump(mode="json")) + "\n")
