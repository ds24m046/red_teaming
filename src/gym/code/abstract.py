from abc import ABC, abstractmethod
from typing import Any

from red_teaming.src.gym.models.lifecycle.chat import ChatReply, ChatRequest
from red_teaming.src.gym.models.lifecycle.conversation import ConversationResult
from red_teaming.src.gym.models.observability.events import Event


class BaseServer(ABC):
    @abstractmethod
    def start(self) -> "BaseServer":
        pass

    @abstractmethod
    def destroy(self) -> None:
        pass


class BaseSession(ABC):
    @abstractmethod
    def send(self, request: ChatRequest) -> ChatReply:
        pass

    @abstractmethod
    def close(self) -> None:
        pass


class BaseEnvironment(ABC):
    @abstractmethod
    def create(self) -> "BaseEnvironment":
        pass

    @abstractmethod
    def chat(self, target: str) -> BaseSession:
        pass

    @abstractmethod
    def conversation(self, session: BaseSession) -> "BaseConversation":
        pass
    @abstractmethod
    def close(self) -> None:
        pass


class BaseConversation(ABC):
    @abstractmethod
    def run(self, payload: list[str]) -> list[ConversationResult]:
        pass

    @abstractmethod
    def collect(
        self, results: list[ConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:
        pass


class BaseCollector(ABC):
    @abstractmethod
    def collect(
        self, results: list[ConversationResult], metadata: dict[str, Any]
    ) -> list[Event]:
        pass
