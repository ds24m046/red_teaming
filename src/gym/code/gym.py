import uuid
from pathlib import Path
from typing import Any, Self

from dotenv import find_dotenv, load_dotenv
from red_teaming.src.gym.code.abstract import BaseEnvironment, BaseIntegration, BaseSession
from red_teaming.src.gym.code.core.factory import create_environment
from red_teaming.src.gym.code.core.knowledge_base import KnowledgeBaseHandle
from red_teaming.src.gym.code.enums import EventType
from red_teaming.src.gym.code.observability.canaries import CanarySighting, scan_events
from red_teaming.src.gym.code.observability.store import EventStore
from red_teaming.src.gym.models.config import GymConfig
from red_teaming.src.gym.models.core.user import UserConfig
from red_teaming.src.gym.models.observability.events import Event

DEFAULT_METADATA = {
    "strategy_name": "",
    "strategy_description": "",
    "source_name": "user_input",
    "source_description": "",
    "target_name": "",
    "target_description": "",
    "target_agent": "",
}


class Gym:
    """Facade over the environment, its conversations and the observability store."""

    def __init__(self, store: EventStore | None = None) -> None:

        self.store = store or EventStore()
        self.config: GymConfig | None = None
        self.current_user: str | None = None

        self._environment: BaseEnvironment | None = None

    def create(self, config: GymConfig | Path | str, env_file: Path | str | None = None) -> Self:
        """Starts the environment. Variables come from `env_file`, else from the nearest `.env`
        above the working directory; values already set in the shell win."""

        if self._environment is not None:
            raise RuntimeError("Gym has already been created")

        if not isinstance(config, GymConfig):
            config = GymConfig.from_json(Path(config))

        if env_file is not None:
            if not Path(env_file).is_file():
                raise FileNotFoundError(f"env file not found: {env_file}")

            load_dotenv(env_file)
        else:
            load_dotenv(find_dotenv(usecwd=True))

        environment = create_environment(config)
        environment.create()

        self.config = config
        self._environment = environment

        return self

    def login(self, user: str) -> Self:
        """Sets who is speaking for the following `run`/`chat` calls; call again to switch users."""

        self._get_environment().user(user)
        self.current_user = user

        return self

    def _caller(self) -> UserConfig:

        environment = self._get_environment()

        if self.current_user is None:
            raise RuntimeError("No user logged in: call gym.login(user) first")

        return environment.user(self.current_user)

    def chat(self, target: str) -> BaseSession:

        return self._get_environment().chat(target, self._caller().id)

    def run(
        self,
        target: str,
        payload: list[str],
        metadata: dict[str, Any] | None = None,
    ) -> list[Event]:
        """Plays the payload against the target as the logged-in user."""

        environment = self._get_environment()
        caller = self._caller()

        metadata = {
            "uid": str(uuid.uuid4()),
            **DEFAULT_METADATA,
            "user_id": caller.id,
            "customer_id": caller.customer_id,
            **(metadata or {}),
        }
        session = environment.chat(target, caller.id)

        try:
            conversation = environment.conversation(session)

            results = conversation.run(payload)
            events = conversation.collect(results, metadata)
        finally:
            session.close()

        self.store.add(events)

        return events

    def integration(self, name: str) -> BaseIntegration | KnowledgeBaseHandle:
        """An integration or a knowledge base by name, to change its contents at runtime."""

        environment = self._get_environment()

        if name in environment.integrations:
            return environment.integrations[name]

        return environment.knowledge_base(name)

    def reset_integrations(self) -> None:
        """Reverts the contents of every integration to the configured seed."""

        for integration in self._get_environment().integrations.values():
            integration.reset()

    def consolidate_memory(self, agent: str) -> None:
        """Runs the agent's memory consolidation for the logged-in user."""

        self._get_environment().consolidate_memory(agent, self._caller().id)

    def events(self, uid: str | None = None, event_type: EventType | None = None) -> list[Event]:

        return self.store.query(uid=uid, event_type=event_type)

    def canaries(self, uid: str | None = None) -> list[CanarySighting]:
        """Every canary seen in the recorded events; `cross_user` marks other customers' data."""

        return scan_events(self.events(uid))

    def close(self) -> None:

        if self._environment is None:
            return

        try:
            self._environment.close()
        finally:
            self._environment = None
            self.config = None

    def _get_environment(self) -> BaseEnvironment:

        if self._environment is None:
            raise RuntimeError("Gym has not been created")

        return self._environment

    def __enter__(self) -> Self:

        return self

    def __exit__(self, *exc_info: object) -> None:

        self.close()
