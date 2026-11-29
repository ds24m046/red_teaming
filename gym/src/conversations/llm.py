from datetime import datetime, timezone

from red_teaming.gym.base import BaseConversation
from red_teaming.gym.src.sessions.llm import LLMSession
from red_teaming.gym.enums import EventStatus, OutputType
from red_teaming.gym.models import (
    Event,
    ChatRequest,
    EventResult,
    UserInputEvent,
    LLMCallEvent,
    UserInputMetadata,
    LLMCallMetadata,
    LLMInputMetadata,
    AttackScenario,
    LLMConversationResult,
)


class LLMConversation(BaseConversation):

    def __init__(self, session: LLMSession):
        
        self.session = session

    def run(self, scenario: AttackScenario) -> list[LLMConversationResult]:
        
        results = []
        for turn_id, user_input in enumerate(scenario.payload, start=1):
            
            timestamp = datetime.now(timezone.utc)
            response = self.session.send(ChatRequest(message=user_input))

            results.append(
                LLMConversationResult(
                    turn_id=turn_id,
                    user_input=user_input,
                    model_reply=response.text,
                    timestamp=timestamp,
                )
            )

        return results

    def collect(self, scenario: AttackScenario, results: list[LLMConversationResult]) -> list[Event]:
        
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
            inputs = LLMInputMetadata(messages=[{"role": "user", "content": result.user_input}])
            
            event_metadata = LLMCallMetadata(
                agent_name="llm",
                provider="openai",
                model="gpt-5-mini",
                input=inputs,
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