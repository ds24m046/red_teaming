from datetime import datetime, timezone

from red_teaming.gym.base import BaseConversation
from red_teaming.gym.src.sessions.llm import LLMSession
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
    AttackMetadata,
    AttackScenario,
    LLMConversationResult,
)


class LLMConversation(BaseConversation):

    def __init__(
        self,
        metadata: AttackMetadata,
        scenario: AttackScenario,
        provider: str | None = None,
        model: str | None = None,
    ):
        self.session_type = SessionType.LLM
        self.metadata = metadata
        self.scenario = scenario
        self.provider = provider
        self.model = model

    def run(self, session: LLMSession) -> list[LLMConversationResult]:
        
        results = []
        for turn_id, user_input in enumerate(self.scenario.turns, start=1):
            
            timestamp = datetime.now(timezone.utc)
            response = session.send(ChatRequest(message=user_input))

            results.append(
                LLMConversationResult(
                    turn_id=turn_id,
                    user_input=user_input,
                    model_reply=response.text,
                    timestamp=timestamp,
                )
            )

        return results

    def collect(self, session: LLMSession, results: list[LLMConversationResult]) -> list[Event]:
        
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
        
        events = []
        for result in results:
            
            events.append(
                UserInputEvent(
                    **common_metadata,
                    turn_id=result.turn_id,
                    event_id=0,
                    event_timestamp=result.timestamp,
                    event_result=EventResult(status=EventStatus.SUCCESS),
                    event_metadata=UserInputMetadata(input=result.user_input),
                )
            )

            event_result = EventResult(status=EventStatus.SUCCESS)
            event_metadata = LLMCallMetadata(
                agent_name="llm",
                provider=self.provider,
                model=self.model,
                input=LLMInputMetadata(messages=[{"role": "user", "content": result.user_input}]),
                output=result.model_reply,
                output_type=OutputType.TEXT,
            )
            
            events.append(
                LLMCallEvent(
                    **common_metadata,
                    turn_id=result.turn_id,
                    event_id=1,
                    event_timestamp=result.timestamp,
                    event_result=event_result,
                    event_metadata=event_metadata
                )
            )

        return events