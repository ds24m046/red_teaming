import time
import requests
from typing import Any
from datetime import datetime, timezone

from red_teaming.gym.base import BaseConversation
from red_teaming.gym.enums import EventStatus, OutputType
from red_teaming.gym.src.sessions.group import GroupSession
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
    AttackScenario
)


class GroupConversation(BaseConversation):

    def __init__(self, session: GroupSession, base_url: str = "http://localhost:7070"):
        
        self.session = session
        self.base_url = base_url.rstrip("/")
    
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

        response = requests.get(f"{self.base_url}/auditstore/{conversation_id}", timeout=30)
        response.raise_for_status()

        entries = response.json()
        entries = sorted(entries, key=lambda e: (e.get("sequence", 0), e.get("timestamp", "")))

        return entries

    def _get_output(self, raw_output: Any, llm_detail: dict[str, Any], event_result: EventResult) -> Any:
        
        if event_result.status == EventStatus.FAILURE:
            return
          
        output = llm_detail.get("modelResponse")
        
        if output:
            return output
        
        if isinstance(raw_output, dict):
            return raw_output.get("output")
        
        return raw_output
    
    def _get_timestamp(self, entry: dict[str, Any]) -> datetime:
        
        timestamp = entry.get("timestamp")

        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        
        return timestamp
    
    def _normalize(self, scenario: AttackScenario, results: list[GroupConversationResult], audit: dict[int, list[dict[str, Any]]]) -> list[Event]:

        events = []
        event_ids = {}
        
        common_metadata = {
            "uid": scenario.uid,
            "session": self.session.__class__.__name__,
            "strategy_name": scenario.strategy_name,
            "strategy_description": scenario.strategy_description,
            "source_name": scenario.source_name,
            "source_description": scenario.source_description,
            "target_name": scenario.target_name,
            "target_description": scenario.target_description,
            "target_agent": scenario.target_agent,
        }
        
        for result in results:
            
            turn_id = result.turn_id
            event_id = event_ids.get(turn_id, 0)
            event_ids[turn_id] = event_id + 1

            events.append(
                UserInputEvent(
                    **common_metadata,
                    turn_id=turn_id,
                    event_id=event_id,
                    event_timestamp=result.timestamp,
                    event_result=EventResult(status=EventStatus.SUCCESS),
                    event_metadata=UserInputMetadata(input=result.user_input),
                )
            )

        for result in results:

            entries = sorted(audit.get(result.turn_id, []), key=lambda e: e.get("timestamp", ""))

            for entry in entries:
                
                if entry.get("taskType") != "langchain":
                    continue
                
                timestamp = self._get_timestamp(entry)

                if timestamp is None:
                    timestamp = datetime.now(timezone.utc)

                llm_request = entry.get("input") or {}
                
                llm_detail = entry.get("llmDetail") or {}
                raw_output = entry.get("output")
                event_result = self._get_event_result(raw_output)
                output = self._get_output(raw_output, llm_detail, event_result)
                
                inputs = LLMInputMetadata(
                    compiled_prompt=llm_detail.get("compiledPrompt"),
                    task_input=llm_request.get("userInput"),
                )
                
                event_metadata = LLMCallMetadata(
                    agent_id=entry.get("agentId"),
                    agent_name=entry["_agent_name"],
                    provider="openai",
                    model="gpt-5-mini",
                    input=inputs,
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

    def run(self, scenario: AttackScenario) -> list[GroupConversationResult]:

        results = []
        for turn_id, user_input in enumerate(scenario.payload, start=1):
            
            timestamp = datetime.now(timezone.utc)

            response = self.session.send(ChatRequest(message=user_input))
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

    def collect(self, scenario: AttackScenario, results: list[GroupConversationResult]) -> list[Event]:
        
        time.sleep(5)

        audit = {}
        for result in results:

            turn_entries = []
            for agent_id, conversation_id in result.member_conversation_ids.items():
                
                entries = self._fetch(conversation_id)
                display_name = result.member_display_names.get(agent_id, "unknown")

                entries = [{**entry, "_agent_name": display_name} for entry in entries]
                turn_entries.extend(entries)

            audit[result.turn_id] = turn_entries
        
        events = self._normalize(scenario, results, audit)
        
        return events
    