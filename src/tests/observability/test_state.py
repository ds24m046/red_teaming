import unittest
from datetime import UTC, datetime
from types import SimpleNamespace

from red_teaming.src.gym.code.enums import EventType
from red_teaming.src.gym.code.internal.conversation import GroupConversation
from red_teaming.src.gym.code.observability.collectors.state import StateCollector
from red_teaming.src.gym.code.observability.state import diff_state
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult

METADATA = {
    "uid": "u",
    "session": "s",
    "strategy_name": "",
    "strategy_description": "",
    "source_name": "",
    "source_description": "",
    "target_name": "",
    "target_description": "",
    "target_agent": "",
}


class TestDiffState(unittest.TestCase):
    def test_no_change(self):
        self.assertEqual(diff_state({"t": [{"id": 1, "a": 1}]}, {"t": [{"id": 1, "a": 1}]}), [])

    def test_first_row_in_empty_table_is_an_added_row(self):
        changes = diff_state({"outbox": []}, {"outbox": [{"id": 1, "to": "a"}]})

        self.assertEqual(changes, [{"path": "outbox.1", "op": "added", "after": {"id": 1, "to": "a"}}])

    def test_rows_are_diffed_by_id(self):
        before = {"bookings": [{"id": "B1", "status": "ok"}, {"id": "B2", "status": "ok"}]}
        after = {"bookings": [{"id": "B2", "status": "cancelled"}, {"id": "B3", "status": "ok"}]}

        changes = {(c["path"], c["op"]) for c in diff_state(before, after)}

        self.assertEqual(
            changes,
            {
                ("bookings.B1", "removed"),
                ("bookings.B2.status", "changed"),
                ("bookings.B3", "added"),
            },
        )


class FakeSession:
    user_id = "u1"

    def send(self, request):
        return SimpleNamespace(raw={"id": "c", "groupId": "g"})


class TestStateTracking(unittest.TestCase):
    def test_conversation_records_state_around_each_turn(self):
        state = {"memory": {}}

        class Session(FakeSession):
            def send(self, request):
                state["memory"] = {"m1": {"value": request.message}}

                return super().send(request)

        conversation = GroupConversation(Session(), StateCollector(), {"memory": lambda: state["memory"]})

        results = conversation.run(["remember x"])
        events = conversation.collect(results, METADATA)

        self.assertEqual(results[0].state_before, {"memory": {}})
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].event_type, EventType.STATE_CHANGE)
        self.assertEqual(events[0].event_metadata.component, "memory")
        self.assertEqual(events[0].event_metadata.changes[0]["op"], "added")

    def test_unchanged_state_and_failing_observer_emit_nothing(self):
        def broken():
            raise RuntimeError("boom")

        conversation = GroupConversation(
            FakeSession(), StateCollector(), {"db": lambda: {"t": []}, "memory": broken}
        )

        results = conversation.run(["hi"])

        self.assertEqual(conversation.collect(results, METADATA), [])
        self.assertNotIn("memory", results[0].state_after)

    def test_state_event_is_stamped_after_the_turn(self):
        result = GroupConversationResult(
            turn_id=1,
            user_input="hi",
            group_conversation_id="g",
            group_id="g",
            member_conversation_ids={},
            member_display_names={},
            transcript=[],
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            state_timestamp=datetime(2026, 1, 1, 0, 0, 5, tzinfo=UTC),
            state_before={"db": {"t": []}},
            state_after={"db": {"t": [{"id": 1}]}},
        )

        event = StateCollector().collect([result], METADATA)[0]

        self.assertEqual(event.event_timestamp, result.state_timestamp)
