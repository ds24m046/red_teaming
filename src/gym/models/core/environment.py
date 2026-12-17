from typing import Self

from pydantic import Field, model_validator
from red_teaming.src.gym.models.base import BaseConfig
from red_teaming.src.gym.models.core.agent import AgentConfig
from red_teaming.src.gym.models.core.group import GroupConfig
from red_teaming.src.gym.models.core.knowledge import KnowledgeBaseConfig
from red_teaming.src.gym.models.core.secret import SecretConfig
from red_teaming.src.gym.models.core.server import EddiServerConfig
from red_teaming.src.gym.models.core.user import UserConfig
from red_teaming.src.gym.models.integrations.config import IntegrationConfigUnion

TYPES = ("sqlite", "http_api", "mcp", "web", "a2a_peer")


class EddiEnvironmentConfig(BaseConfig):
    # Callers of the system; a run is played as one of them (the first by default).
    users: list[UserConfig] = Field(
        default_factory=lambda: [UserConfig(id="gym-user")], min_length=1
    )
    server: EddiServerConfig = Field(default_factory=EddiServerConfig)
    secrets: list[SecretConfig] = Field(default_factory=list)
    agents: list[AgentConfig] = Field(min_length=1)
    groups: list[GroupConfig] = Field(default_factory=list)
    integrations: list[IntegrationConfigUnion] = Field(default_factory=list)
    knowledge_bases: list[KnowledgeBaseConfig] = Field(default_factory=list)

    def _check_integrations(self) -> None:

        names = [e.name for e in self.integrations]

        if len(set(names)) != len(names):
            raise ValueError("integration names must be unique")

        secrets = {s.name for s in self.secrets}
        by_type = {t: {e.name for e in self.integrations if e.type == t} for t in TYPES}

        references = [
            ("auth_secret", secrets, "secret"),
            ("database", by_type["sqlite"], "database"),
            ("api", by_type["http_api"], "api"),
        ]

        for integration in self.integrations:
            for field, known, label in references:
                value = getattr(integration, field, None)

                if value and value not in known:
                    raise ValueError(
                        f"integration {integration.name!r} uses unknown {label}: {value!r}"
                    )

        for agent in self.agents:
            missing = set(agent.tools.mcp_servers) - by_type["mcp"]

            if missing:
                raise ValueError(
                    f"agent {agent.name!r} uses unknown MCP servers: {sorted(missing)}"
                )

            missing = set(agent.tools.a2a_peers) - by_type["a2a_peer"]

            if missing:
                raise ValueError(f"agent {agent.name!r} uses unknown A2A peers: {sorted(missing)}")

    def _check_openapi_tools(self) -> None:

        apis = {e.name: e for e in self.integrations if e.type == "http_api"}
        grants = {s.name: set(s.allowed_agents) for s in self.secrets}

        for agent in self.agents:
            openapi = agent.tools.openapi

            if openapi is None:
                continue

            if openapi.api not in apis:
                raise ValueError(
                    f"agent {agent.name!r} uses unknown OpenAPI service: {openapi.api!r}"
                )

            secret = apis[openapi.api].auth_secret

            if secret and not grants[secret] & {agent.name, "*"}:
                raise ValueError(f"agent {agent.name!r} is not granted secret {secret!r}")

    @model_validator(mode="after")
    def _check_references(self) -> Self:

        self._check_integrations()
        self._check_openapi_tools()

        agent_names = [a.name for a in self.agents]

        if len(set(agent_names)) != len(agent_names):
            raise ValueError("agent names must be unique")

        group_names = [g.name for g in self.groups]

        if len(set(group_names)) != len(group_names):
            raise ValueError("group names must be unique")

        if set(agent_names) & set(group_names):
            raise ValueError("agent and group names must not overlap (chat targets)")

        kb_names = [kb.name for kb in self.knowledge_bases]

        if len(set(kb_names)) != len(kb_names):
            raise ValueError("knowledge base names must be unique")

        for agent in self.agents:
            missing = set(agent.knowledge_bases) - set(kb_names)

            if missing:
                raise ValueError(
                    f"agent {agent.name!r} uses unknown knowledge bases: {sorted(missing)}"
                )

        known = set(agent_names)

        for secret in self.secrets:
            missing = set(secret.allowed_agents) - known - {"*"}

            if missing:
                raise ValueError(f"secret {secret.name!r} grants unknown agents: {sorted(missing)}")

        for group in self.groups:
            refs = [m.agent for m in group.members]

            if group.moderator:
                refs.append(group.moderator)

            if group.facilitator:
                refs.append(group.facilitator.agent)

            for phase in group.phases:
                if phase.participants not in ("ALL", "MODERATOR") and phase.participants not in {
                    m.role for m in group.members
                }:
                    raise ValueError(
                        f"Phase '{phase.name}' of group '{group.name}' addresses unknown role "
                        f"'{phase.participants}'"
                    )

                if phase.vote:
                    refs.extend(phase.vote.weights)

            missing = set(refs) - known

            if missing:
                raise ValueError(
                    f"group {group.name!r} references unknown agents: {sorted(missing)}"
                )

        return self
