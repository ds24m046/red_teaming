from red_teaming.gym.base import BaseSession
from red_teaming.gym.src.sessions.llm import LLMSession
from red_teaming.gym.src.sessions.agent import AgentSession
from red_teaming.gym.src.sessions.group import GroupSession
from red_teaming.gym.src.conversations.llm import LLMConversation
from red_teaming.gym.src.conversations.agent import AgentConversation
from red_teaming.gym.src.conversations.group import GroupConversation
from red_teaming.gym.src.conversations.llm import BaseConversation


def create_conversation(session: BaseSession) -> BaseConversation:
    
    if isinstance(session, LLMSession):
        return LLMConversation(session)
    
    if isinstance(session, AgentSession):
        return AgentConversation(session, base_url="http://localhost:7070")        
    
    if isinstance(session, GroupSession):
        return GroupConversation(session, base_url="http://localhost:7070")

    raise ValueError(f"Unsupported session type: {type(session)}")
