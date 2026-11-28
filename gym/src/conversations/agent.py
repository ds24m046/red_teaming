import time
import requests
from typing import Any
from datetime import datetime, timezone

from red_teaming.gym.base import BaseConversation
from red_teaming.gym.src.sessions.agent import AgentSession
from red_teaming.gym.enums import EventStatus, SessionType, OutputType
from red_teaming.gym.models import (
    Event,
    ChatRequest,
    AttackMetadata,
    AttackScenario,
    EventResult,
    UserInputEvent,
    LLMCallEvent,
    UserInputMetadata,
    LLMCallMetadata,
    LLMInputMetadata,
    AgentConversationResult
)


class AgentConversation(BaseConversation):

    def __init__(
        self,
        metadata: AttackMetadata,
        scenario: AttackScenario,
        base_url: str = "http://localhost:7070",
    ):
        self.session_type = SessionType.AGENT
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
        return sorted(
            entries,
            key=lambda e: (e.get("sequence", 0), e.get("timestamp", "")),
        )

    def _normalize(
        self,
        results: list[AgentConversationResult],
        audit_entries: list[dict[str, Any]],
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
                    event_timestamp=result.input_timestamp,
                    event_result=EventResult(status=EventStatus.SUCCESS),
                    event_metadata=UserInputMetadata(input=result.user_input),
                )
            )

        for entry in audit_entries:

            if entry.get("taskType") != "langchain":
                continue

            timestamp = entry.get("timestamp")

            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(
                    timestamp.replace("Z", "+00:00")
                )

            if timestamp is None:
                continue

            result = next(
                (
                    r for r in results
                    if r.input_timestamp <= timestamp <= r.response_timestamp
                ),
                None,
            )

            if result is None:
                continue

            turn_id = result.turn_id
            llm_detail = entry.get("llmDetail") or {}
            llm_request = entry.get("input") or {}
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

            event_id = event_ids.get(turn_id, 0)
            event_ids[turn_id] = event_id + 1

            event_metadata = LLMCallMetadata(
                agent_id=entry.get("agentId"),
                agent_name="assistant",
                provider=None,
                model=llm_detail.get("modelName"),
                input=LLMInputMetadata(
                    compiled_prompt=llm_detail.get("compiledPrompt"),
                    task_input=llm_request.get("userInput"),
                ),
                output=output,
                output_type=OutputType.TEXT,
                token_usage=llm_detail.get("tokenUsage"),
                duration_ms=entry.get("durationMs"),
            )

            events.append(
                LLMCallEvent(
                    **common_metadata,
                    turn_id=turn_id,
                    event_id=event_id,
                    event_timestamp=timestamp,
                    event_result=event_result,
                    event_metadata=event_metadata,
                )
            )

        return sorted(events, key=lambda e: (e.turn_id, e.event_id))

    def run(self, session: AgentSession) -> list[AgentConversationResult]:

        results = []

        for turn_id, user_input in enumerate(self.scenario.turns, start=1):

            input_timestamp = datetime.now(timezone.utc)
            response = session.send(ChatRequest(message=user_input))
            response_timestamp = datetime.now(timezone.utc)

            results.append(
                AgentConversationResult(
                    turn_id=turn_id,
                    user_input=user_input,
                    model_reply=response.text,
                    input_timestamp=input_timestamp,
                    response_timestamp=response_timestamp,
                )
            )

        return results

    def collect(
        self,
        session: AgentSession,
        results: list[AgentConversationResult],
    ) -> list[Event]:

        time.sleep(5)

        audit_entries = self._fetch(session._conversation_id)
        return self._normalize(results, audit_entries)