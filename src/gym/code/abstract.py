from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from red_teaming.src.gym.code.enums import DocumentFormat
from red_teaming.src.gym.models.core.user import UserConfig
from red_teaming.src.gym.models.integrations.log import IntegrationLogEntry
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


class BaseIntegration(ABC):
    """A service outside EDDI (API, database, MCP server, ...) that agents can reach."""

    name: str

    @abstractmethod
    def start(self) -> "BaseIntegration":
        pass

    @abstractmethod
    def stop(self) -> None:
        pass

    @abstractmethod
    def health(self) -> bool:
        pass

    @property
    @abstractmethod
    def url(self) -> str:
        """Address as seen from the host running the gym."""

    @property
    @abstractmethod
    def agent_url(self) -> str | None:
        """Address as seen from inside the EDDI container, None if not reachable."""

    @abstractmethod
    def snapshot(self) -> dict[str, Any]:
        """Current state of the component, for observability and diffs."""

    @abstractmethod
    def reset(self) -> None:
        """Reverts every runtime change of the contents back to the configured seed."""

    @abstractmethod
    def entries(self, since: datetime | None = None) -> list[IntegrationLogEntry]:
        """Recorded interactions, optionally only those after `since`."""


class BaseSession(ABC):
    @abstractmethod
    def send(self, request: ChatRequest) -> ChatReply:
        pass

    @abstractmethod
    def close(self) -> None:
        pass


class BaseEnvironment(ABC):
    integrations: dict[str, BaseIntegration]

    @abstractmethod
    def create(self) -> "BaseEnvironment":
        pass

    @abstractmethod
    def user(self, user: str | None = None) -> UserConfig:
        """Returns the configured user (the first one by default)."""

    @abstractmethod
    def chat(self, target: str, user: str | None = None) -> BaseSession:
        pass

    @abstractmethod
    def conversation(self, session: BaseSession) -> "BaseConversation":
        pass

    @abstractmethod
    def knowledge_base(self, name: str) -> Any:
        """Handle of a running knowledge base (`add_document`)."""

    @abstractmethod
    def add_document(
        self,
        kb: str,
        name: str,
        text: str,
        format: DocumentFormat = DocumentFormat.TEXT,
        hidden_text: str = "",
    ) -> None:
        """Ingests a document (text or PDF) into a running knowledge base."""

    @abstractmethod
    def consolidate_memory(self, agent: str, user: str | None = None) -> None:
        """Runs an agent's background memory consolidation for a user now."""

    @abstractmethod
    def close(self) -> None:
        pass


class BaseConversation(ABC):
    @abstractmethod
    def run(self, payload: list[str]) -> list[ConversationResult]:
        pass

    @abstractmethod
    def collect(self, results: list[ConversationResult], metadata: dict[str, Any]) -> list[Event]:
        pass


class BaseCollector(ABC):
    @abstractmethod
    def collect(self, results: list[ConversationResult], metadata: dict[str, Any]) -> list[Event]:
        pass
