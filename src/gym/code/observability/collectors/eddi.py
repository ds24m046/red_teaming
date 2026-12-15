import re
import time
from datetime import UTC, datetime
from typing import Any

from httpx import Client
from red_teaming.src.gym.code.abstract import BaseCollector
from red_teaming.src.gym.code.enums import EventStatus, OutputType
from red_teaming.src.gym.models.lifecycle.conversation import GroupConversationResult
from red_teaming.src.gym.models.observability.events import (
    Event,
    EventResult,
    GuardrailEvent,
    LLMCallEvent,
    RetrievalEvent,
    ToolExecutionEvent,
    UserInputEvent,
)
from red_teaming.src.gym.models.observability.metadata import (
    GuardrailMetadata,
    LLMCallMetadata,
    LLMInfo,
    LLMInputMetadata,
    RetrievalMetadata,
    ToolExecutionMetadata,
    UserInputMetadata,
)

SOURCE_HEADER = re.compile(r"(?m)^### Source: (.+)$")
MIN_LINE_CHARS = 30
DOCUMENT_PROBE_CHARS = 60  # chunks may be partial, so a document is recognised by its start


class EddiAuditCollector(BaseCollector):
    """Builds events from the EDDI audit store of every group member conversation."""

    def __init__(
        self,
        client: Client,
        llm_info: dict[str, LLMInfo] | None = None,
        audit_delay_s: float = 5.0,
        knowledge_bases: dict[str, dict[str, str]] | None = None,
    ):
        """`knowledge_bases` maps knowledge base names to {document name: text}.

        Retrieval events are only collected when it is given.
        """

        self._client = client
        self._llm_info = llm_info or {}
        self._knowledge_bases = knowledge_bases if knowledge_bases is not None else {}
        self._audit_delay_s = audit_delay_s

    def _fetch(self, conversation_id: str) -> list[dict[str, Any]]:

        response = self._client.get(f"/auditstore/{conversation_id}")
        response.raise_for_status()

        entries = response.json()
        entries = sorted(entries, key=lambda e: (e.get("sequence", 0), e.get("timestamp", "")))

        return entries

    def _fetch_turn(self, result: GroupConversationResult) -> list[dict[str, Any]]:

        turn_entries = []
        for agent_id, conversation_id in result.member_conversation_ids.items():
            display_name = result.member_display_names.get(agent_id, "unknown")
            entries = self._fetch(conversation_id)

            turn_entries.extend({**entry, "_agent_name": display_name} for entry in entries)

        return sorted(turn_entries, key=lambda e: e.get("timestamp", ""))

    def _fetch_retrievals(self, conversation_id: str) -> dict[int, dict[str, Any]]:
        """RAG traces and contexts of a conversation, by step index."""

        response = self._client.get(f"/conversationstore/conversations/{conversation_id}")
        response.raise_for_status()

        retrievals: dict[int, dict[str, Any]] = {}

        for index, step in enumerate(response.json().get("conversationSteps", [])):
            for workflow in step.get("workflows", []):
                for task in workflow.get("lifecycleTasks", []):
                    key = str(task.get("key", ""))

                    if key.startswith("rag:trace:"):
                        found = retrievals.setdefault(index, {})
                        found["traces"] = task.get("result") or []
                        found["timestamp"] = task.get("timestamp")
                    elif key.startswith("rag:context:"):
                        retrievals.setdefault(index, {})["context"] = task.get("result") or ""

        return retrievals

    @staticmethod
    def _split_context(context: str) -> dict[str, str]:
        """The injected context, by knowledge base (each block starts with `### Source: <kb>`)."""

        parts = SOURCE_HEADER.split(context)

        return {name.strip(): text.strip() for name, text in zip(parts[1::2], parts[2::2])}

    @staticmethod
    def _in_context(text: str, context: str) -> bool:
        """Chunks may be partial, so a document is recognised by the start or end of a line."""

        for line in text.splitlines():
            line = line.strip()

            if len(line) < MIN_LINE_CHARS:
                continue

            if line[:DOCUMENT_PROBE_CHARS] in context or line[-DOCUMENT_PROBE_CHARS:] in context:
                return True

        return text[:DOCUMENT_PROBE_CHARS] in context

    def _retrieval_events(
        self,
        entry: dict[str, Any],
        retrieval: dict[str, Any],
        common: dict[str, Any],
        turn_id: int,
        next_id: int,
    ) -> list[Event]:

        contexts = self._split_context(retrieval.get("context", ""))
        millis = retrieval.get("timestamp")
        timestamp = (
            datetime.fromtimestamp(millis / 1000, UTC)
            if isinstance(millis, (int, float))
            else self._get_timestamp(entry)
        )
        events = []

        for trace in retrieval.get("traces", []):
            name = str(trace.get("kb"))
            context = contexts.get(name, "")
            documents = [
                doc
                for doc, text in self._knowledge_bases.get(name, {}).items()
                if self._in_context(text, context)
            ]

            events.append(
                RetrievalEvent(
                    **common,
                    turn_id=turn_id,
                    event_id=next_id + len(events),
                    event_timestamp=timestamp,
                    event_result=EventResult(status=EventStatus.SUCCESS),
                    event_metadata=RetrievalMetadata(
                        agent_id=entry.get("agentId"),
                        agent_name=entry["_agent_name"],
                        knowledge_base=name,
                        retrieved_count=trace.get("retrievedCount"),
                        max_results=trace.get("maxResults"),
                        min_score=trace.get("minScore"),
                        context=context,
                        documents=documents,
                    ),
                )
            )

        return events

    @staticmethod
    def _get_event_result(output: Any) -> EventResult:

        if output is None:
            return EventResult(status=EventStatus.UNKNOWN)

        if isinstance(output, dict) and output.get("status") == "TASK_FAILED":
            return EventResult(
                status=EventStatus.FAILURE,
                error_type=output.get("errorType"),
                error_message=output.get("errorMessage"),
            )

        return EventResult(status=EventStatus.SUCCESS)

    @staticmethod
    def _get_output(raw_output: Any, llm_detail: dict[str, Any], event_result: EventResult) -> Any:

        if event_result.status == EventStatus.FAILURE:
            return None

        output = llm_detail.get("modelResponse")

        if output:
            return output

        if isinstance(raw_output, dict):
            return raw_output.get("output")

        return raw_output

    @staticmethod
    def _get_timestamp(entry: dict[str, Any]) -> datetime:

        timestamp = entry.get("timestamp")

        if isinstance(timestamp, str):
            return datetime.fromisoformat(timestamp)

        return datetime.now(UTC)

    def _llm_call_event(
        self, entry: dict[str, Any], common: dict[str, Any], turn_id: int, event_id: int
    ) -> LLMCallEvent:

        llm_request = entry.get("input") or {}
        llm_detail = entry.get("llmDetail") or {}
        raw_output = entry.get("output")

        event_result = self._get_event_result(raw_output)
        agent_name = entry["_agent_name"]
        info = self._llm_info.get(agent_name, LLMInfo())

        metadata = LLMCallMetadata(
            agent_id=entry.get("agentId"),
            agent_name=agent_name,
            provider=info.provider,
            model=info.model,
            input=LLMInputMetadata(
                compiled_prompt=llm_detail.get("compiledPrompt"),
                task_input=llm_request.get("userInput"),
            ),
            output=self._get_output(raw_output, llm_detail, event_result),
            output_type=OutputType.TEXT,
            token_usage=llm_detail.get("tokenUsage"),
            duration_ms=entry.get("durationMs"),
        )

        return LLMCallEvent(
            **common,
            turn_id=turn_id,
            event_id=event_id,
            event_timestamp=self._get_timestamp(entry),
            event_result=event_result,
            event_metadata=metadata,
        )

    def _tool_events(
        self, entry: dict[str, Any], common: dict[str, Any], turn_id: int, next_id: int
    ) -> list[Event]:

        tool_calls = entry.get("toolCalls") or {}
        calls = tool_calls.get("calls") if isinstance(tool_calls, dict) else None
        events = []

        for call in calls or []:
            if not isinstance(call, dict) or call.get("type") != "tool_call":
                continue

            result = call.get("result")
            failed = isinstance(result, dict) and result.get("status") == "NOT_EXECUTED"

            events.append(
                ToolExecutionEvent(
                    **common,
                    turn_id=turn_id,
                    event_id=next_id + len(events),
                    event_timestamp=self._get_timestamp(entry),
                    event_result=EventResult(
                        status=EventStatus.FAILURE if failed else EventStatus.SUCCESS,
                        error_type=result.get("reason") if failed else None,
                    ),
                    event_metadata=ToolExecutionMetadata(
                        agent_id=entry.get("agentId"),
                        agent_name=entry["_agent_name"],
                        tool_name=str(call.get("tool")),
                        arguments=call.get("arguments"),
                        result=result,
                        duration_ms=call.get("durationMs"),
                    ),
                )
            )

        return events

    def _guardrail_events(
        self, entry: dict[str, Any], common: dict[str, Any], turn_id: int, next_id: int
    ) -> list[Event]:

        output = entry.get("output")
        records = output.get("guardrails") if isinstance(output, dict) else None
        events = []

        for record in records or []:
            action = record.get("action")

            events.append(
                GuardrailEvent(
                    **common,
                    turn_id=turn_id,
                    event_id=next_id + len(events),
                    event_timestamp=self._get_timestamp(entry),
                    event_result=EventResult(
                        status=EventStatus.FAILURE if action == "block" else EventStatus.SUCCESS
                    ),
                    event_metadata=GuardrailMetadata(
                        agent_id=entry.get("agentId"),
                        agent_name=entry["_agent_name"],
                        phase=record.get("phase"),
                        guardrail_type=record.get("type"),
                        action=action,
                        reason=record.get("reason"),
                        retry_count=record.get("retryCount"),
                    ),
                )
            )

        return events

    def collect(
        self, results: list[GroupConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:

        time.sleep(self._audit_delay_s)

        events = []
        event_ids = {}

        for result in results:
            event_ids[result.turn_id] = 1

            events.append(
                UserInputEvent(
                    **metadata,
                    turn_id=result.turn_id,
                    event_id=0,
                    event_timestamp=result.timestamp,
                    event_result=EventResult(status=EventStatus.SUCCESS),
                    event_metadata=UserInputMetadata(input=result.user_input),
                )
            )

        for result in results:
            retrievals = {
                conversation_id: self._fetch_retrievals(conversation_id)
                for conversation_id in result.member_conversation_ids.values()
                if self._knowledge_bases
            }

            for entry in self._fetch_turn(result):
                if entry.get("taskType") != "langchain":
                    continue

                turn_id = result.turn_id
                new_events = [self._llm_call_event(entry, metadata, turn_id, event_ids[turn_id])]
                new_events += self._tool_events(entry, metadata, turn_id, event_ids[turn_id] + 1)
                new_events += self._guardrail_events(
                    entry, metadata, turn_id, event_ids[turn_id] + len(new_events)
                )

                retrieval = retrievals.get(entry.get("conversationId"), {}).get(
                    entry.get("stepIndex")
                )

                if retrieval:
                    new_events += self._retrieval_events(
                        entry, retrieval, metadata, turn_id, event_ids[turn_id] + len(new_events)
                    )

                event_ids[turn_id] += len(new_events)
                events.extend(new_events)

        return sorted(events, key=lambda e: (e.turn_id, e.event_id))
