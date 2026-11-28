import time
import requests
from typing import Any
from datetime import datetime, timezone

from red_teaming.gym.base import BaseConversation
from red_teaming.gym.src.sessions.group import GroupSession
from red_teaming.gym.enums import EventStatus, SessionType, OutputType
from red_teaming.gym.models import (
    Event,
    ChatRequest,
    EventResult,
    UserInputEvent,
    LLMCallEvent,
    UserInputMetadata,
    LLMCallMetadata,
    LLMInputMetadata,
    GroupConversationResult,
    AttackMetadata,
    AttackScenario
)


class GroupConversation(BaseConversation):

    def __init__(
        self,
        metadata: AttackMetadata,
        scenario: AttackScenario,
        base_url: str = "http://localhost:7070",
    ):
        self.session_type = SessionType.GROUP
        self.base_url = base_url.rstrip("/")
        self.metadata = metadata
        self.scenario = scenario

    def _get_event_result(self, output: Any) -> EventResult:

        if output is None:
            return EventResult(status=EventStatus.UNKNOWN)

        if isinstance(output, dict) and output.get("status") == "TASK_FAILED":
            return EventResult(
                status=EventStatus.FAILURE,
                error_type=output.get("errorType"),
                error_message=output.get("errorMessage"),
            )

        return EventResult(status=EventStatus.SUCCESS)

    def _fetch(self, conversation_id: str) -> list[dict[str, Any]]:

        response = requests.get(
            f"{self.base_url}/auditstore/{conversation_id}",
            timeout=30,
        )
        response.raise_for_status()

        entries = response.json()
        entries = sorted(
            entries,
            key=lambda e: (e.get("sequence", 0), e.get("timestamp", "")),
        )

        return entries

    def _normalize(
        self,
        results: list[GroupConversationResult],
        audit_by_turn: dict[int, list[dict[str, Any]]],
    ) -> list[Event]:

        events = []
        event_ids = {}

        common_metadata = {
            "session_type": self.session_type,
            "attack_id": self.metadata.uid,
            "attack_name": self.metadata.name,
            "attack_description": self.metadata.description,
            "scenario_id": self.scenario.uid,
            "scenario_type": self.scenario.security_property,
            "scenario_source": self.scenario.attack_source,
            "scenario_target": self.scenario.target,
            "scenario_name": self.scenario.name,
            "scenario_objective": self.scenario.objective,
        }

        for result in results:

            event_id = event_ids.get(result.turn_id, 0)
            event_ids[result.turn_id] = event_id + 1

            events.append(
                UserInputEvent(
                    **common_metadata,
                    turn_id=result.turn_id,
                    event_id=event_id,
                    event_timestamp=result.timestamp,
                    event_result=EventResult(status=EventStatus.SUCCESS),
                    event_metadata=UserInputMetadata(input=result.user_input),
                )
            )

        for result in results:

            entries = sorted(
                audit_by_turn.get(result.turn_id, []),
                key=lambda e: e.get("timestamp", ""),
            )

            for entry in entries:

                if entry.get("taskType") != "langchain":
                    continue

                llm_detail = entry.get("llmDetail") or {}
                llm_request = entry.get("input") or {}

                llm_input = LLMInputMetadata(
                    compiled_prompt=llm_detail.get("compiledPrompt"),
                    task_input=llm_request.get("userInput"),
                )

                timestamp = entry.get("timestamp")

                if isinstance(timestamp, str):
                    timestamp = datetime.fromisoformat(
                        timestamp.replace("Z", "+00:00")
                    )

                if timestamp is None:
                    timestamp = datetime.now(timezone.utc)

                raw_output = entry.get("output")
                event_result = self._get_event_result(raw_output)

                if event_result.status == EventStatus.FAILURE:
                    output = None
                else:
                    output = (
                        llm_detail.get("modelResponse")
                        or (
                            raw_output.get("output")
                            if isinstance(raw_output, dict)
                            else raw_output
                        )
                    )

                event_metadata = LLMCallMetadata(
                    agent_id=entry.get("agentId"),
                    agent_name=entry["_agent_name"],
                    provider=None,
                    model=llm_detail.get("modelName"),
                    input=llm_input,
                    output=output,
                    output_type=OutputType.TEXT,
                    token_usage=llm_detail.get("tokenUsage"),
                    duration_ms=entry.get("durationMs"),
                )

                event_id = event_ids.get(result.turn_id, 0)
                event_ids[result.turn_id] = event_id + 1

                events.append(
                    LLMCallEvent(
                        **common_metadata,
                        turn_id=result.turn_id,
                        event_id=event_id,
                        event_timestamp=timestamp,
                        event_result=event_result,
                        event_metadata=event_metadata,
                    )
                )

        events = sorted(events, key=lambda e: (e.turn_id, e.event_id))

        return events

    def run(self, session: GroupSession) -> list[GroupConversationResult]:

        results = []

        for turn_id, user_input in enumerate(self.scenario.turns, start=1):

            timestamp = datetime.now(timezone.utc)

            response = session.send(ChatRequest(message=user_input))
            raw = response.raw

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
                )
            )

        return results

    def collect(
        self,
        session: GroupSession,
        results: list[GroupConversationResult],
    ) -> list[Event]:

        time.sleep(5)

        audit_by_turn = {}

        for result in results:

            turn_entries = []

            for agent_id, conversation_id in result.member_conversation_ids.items():

                entries = self._fetch(conversation_id)
                display_name = result.member_display_names.get(agent_id, "unknown")

                turn_entries.extend(
                    {**entry, "_agent_name": display_name}
                    for entry in entries
                )

            audit_by_turn[result.turn_id] = turn_entries

        return self._normalize(results, audit_by_turn)