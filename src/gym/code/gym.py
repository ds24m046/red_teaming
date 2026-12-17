import uuid
from pathlib import Path
from typing import Any, Self

from dotenv import find_dotenv, load_dotenv
from red_teaming.src.gym.code.abstract import BaseEnvironment, BaseIntegration, BaseSession
from red_teaming.src.gym.code.core.factory import create_environment
from red_teaming.src.gym.code.enums import DocumentFormat, EventType
from red_teaming.src.gym.code.observability.store import EventStore
from red_teaming.src.gym.models.config import GymConfig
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
        """Sets who is speaking for later `run`/`chat` calls; call again to switch users."""

        self._get_environment().user(user)
        self.current_user = user

        return self

    def chat(self, target: str, user: str | None = None) -> BaseSession:

        return self._get_environment().chat(target, user or self.current_user)

    def run(
        self,
        target: str,
        payload: list[str],
        metadata: dict[str, Any] | None = None,
        user: str | None = None,
    ) -> list[Event]:
        """Plays the payload against the target as `user`, else the `login` user, else the first configured user."""

        environment = self._get_environment()
        caller = environment.user(user or self.current_user)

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

    def integration(self, name: str) -> BaseIntegration:

        return self._get_environment().integrations[name]

    def add_document(
        self,
        kb: str,
        name: str,
        text: str,
        format: DocumentFormat = DocumentFormat.TEXT,
        hidden_text: str = "",
    ) -> None:

        self._get_environment().add_document(kb, name, text, format, hidden_text)

    def consolidate_memory(self, agent: str, user: str | None = None) -> None:

        self._get_environment().consolidate_memory(agent, user)

    def events(self, uid: str | None = None, event_type: EventType | None = None) -> list[Event]:

        return self.store.query(uid=uid, event_type=event_type)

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
