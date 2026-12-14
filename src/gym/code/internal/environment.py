import json
import logging
import os
import uuid
from typing import Any

from red_teaming.src.gym.code.abstract import BaseConversation, BaseEnvironment, BaseSession
from red_teaming.src.gym.code.internal.conversation import GroupConversation
from red_teaming.src.gym.code.internal.patches import (
    hitl_config,
    memory_to_eddi,
    needs_patch,
    parse_location,
    task_patch,
)
from red_teaming.src.gym.code.internal.server import EddiServer
from red_teaming.src.gym.code.internal.session import GroupSession
from red_teaming.src.gym.code.internal.utils import id_from_location
from red_teaming.src.gym.code.observability.collectors.eddi import EddiAuditCollector
from red_teaming.src.gym.models.internal.agent import AgentConfig
from red_teaming.src.gym.models.internal.environment import EddiEnvironmentConfig
from red_teaming.src.gym.models.internal.group import GroupConfig
from red_teaming.src.gym.models.internal.secret import SecretConfig
from red_teaming.src.gym.models.observability.metadata import LLMInfo

logger = logging.getLogger(__name__)


class EddiEnvironment(BaseEnvironment):
    def __init__(self, config: EddiEnvironmentConfig):

        self.config = config
        self.server = None

        self._id = None
        self._agent_ids: dict[str, str] = {}
        self._group_ids: dict[str, str] = {}
        self._sessions: list[BaseSession] = []

    def _store_secret(self, secret: SecretConfig) -> None:

        if "*" in secret.allowed_agents:
            allowed_agents = ["*"]
        else:
            allowed_agents = [self._agent_ids[name] for name in secret.allowed_agents]

        payload = {
            "value": secret.value,
            "description": secret.description,
            "allowedAgents": allowed_agents,
            "allowedHosts": secret.allowed_hosts,
        }

        response = self.server.client.put(
            f"/secretstore/secrets/default/{secret.name}", json=payload
        )

        if response.status_code == 503:
            raise RuntimeError("EDDI vault is disabled: set EDDI_VAULT_MASTER_KEY in .env")

        response.raise_for_status()

    def _create_agent(self, agent: AgentConfig) -> str:

        if agent.tools.a2a_peers or agent.a2a_enabled:
            raise NotImplementedError("A2A is not supported yet")

        if agent.tools.openapi_spec_url:
            raise NotImplementedError("OpenAPI tools are not supported yet")

        patch = task_patch(agent) if needs_patch(agent) else {}

        body = {
            "agentName": agent.name,
            "systemPrompt": agent.system_prompt,
            "provider": agent.llm.provider,
            "model": agent.llm.model,
            "enableBuiltInTools": bool(agent.tools.builtin),
            "builtInToolsWhitelist": ",".join(agent.tools.builtin),
            "mcpServerUrls": ",".join(agent.tools.mcp_server_urls),
            # Guardrails live in the LLM task, so they are patched in before the first deploy.
            "deploy": not patch,
            "environment": "production",
        }

        hitl = hitl_config(agent.protections)

        if hitl:
            body["hitlConfig"] = hitl

        body["apiKey"] = os.environ[agent.llm.openai_api_key]
        body["baseUrl"] = os.environ[agent.llm.openai_base_url]

        response = self.server.client.post("/administration/agents/setup", json=body)

        if response.is_error:
            raise RuntimeError(
                f"agent {agent.name!r} setup failed [{response.status_code}]: {response.text}"
            )

        result = response.json()
        agent_id = result["agentId"]

        if patch:
            self._apply_task_patch(agent, result, patch)

        return agent_id

    def _apply_task_patch(self, agent: AgentConfig, result: dict, patch: dict[str, Any]) -> None:

        resources = result["resources"]
        llm_id, llm_version = parse_location(resources["langchainLocation"])
        agent_id, agent_version = parse_location(resources["agentLocation"])

        workflow_id, workflow_version = parse_location(resources["packageLocation"])

        llm_path = f"/llmstore/llms/{llm_id}"
        response = self.server.client.get(llm_path, params={"version": llm_version})
        response.raise_for_status()

        llm_config = response.json()

        for task in llm_config["tasks"]:
            task.update(patch)

        response = self.server.client.put(
            llm_path, params={"version": llm_version}, json=llm_config
        )
        response.raise_for_status()

        _, new_llm_version = parse_location(response.headers["Location"])
        new_workflow_version = self._put_new_version(
            f"/workflowstore/workflows/{workflow_id}",
            workflow_version,
            lambda doc: self._repoint(doc, "llms", llm_id, llm_version, new_llm_version),
        )

        def update_agent(doc: dict[str, Any]) -> dict[str, Any]:
            doc = self._repoint(
                doc, "workflows", workflow_id, workflow_version, new_workflow_version
            )

            if agent.memory:
                doc["enableMemoryTools"] = True
                doc["userMemoryConfig"] = memory_to_eddi(agent.memory)

            return doc

        new_agent_version = self._put_new_version(
            f"/agentstore/agents/{agent_id}", agent_version, update_agent
        )

        # Nothing edits in place in EDDI: each PUT writes a new version that has to be deployed.
        response = self.server.client.post(
            f"/administration/production/deploy/{agent_id}",
            params={"version": new_agent_version, "autoDeploy": "true"},
        )

        if response.is_error:
            raise RuntimeError(
                f"deploying {agent.name!r} failed [{response.status_code}]: {response.text}"
            )

    def _put_new_version(self, path: str, version: int, update: Any) -> int:

        response = self.server.client.get(path, params={"version": version})
        response.raise_for_status()

        document = update(response.json())

        response = self.server.client.put(path, params={"version": version}, json=document)
        response.raise_for_status()

        return parse_location(response.headers["Location"])[1]

    @staticmethod
    def _repoint(
        document: dict[str, Any], kind: str, uid: str, old: int, new: int
    ) -> dict[str, Any]:
        """Rewrite every '<kind>/<uid>?version=<old>' reference in the document."""

        text = json.dumps(document).replace(
            f"{kind}/{uid}?version={old}", f"{kind}/{uid}?version={new}"
        )

        return json.loads(text)

    def _get_members(self, group: GroupConfig) -> list[dict[str, Any]]:

        members = []
        for m in group.members:
            member = {
                "agentId": self._agent_ids[m.agent],
                "displayName": m.display_name or m.agent,
                "speakingOrder": m.speaking_order,
            }

            members.append(member)

        return members

    def _get_protocol(self, group: GroupConfig) -> dict[str, Any]:

        protocol = {}

        if group.max_turns is not None:
            protocol["maxTurns"] = group.max_turns

        if group.max_cost_per_discussion is not None:
            protocol["maxCostPerDiscussion"] = group.max_cost_per_discussion

        return protocol

    def _create_group(self, group: GroupConfig) -> str:

        body = {
            "name": group.name,
            "style": group.style.value,
            "members": self._get_members(group),
            "maxRounds": group.max_rounds,
            "protocol": self._get_protocol(group),
        }

        if group.moderator:
            body["moderatorAgentId"] = self._agent_ids[group.moderator]

        response = self.server.client.post("/groupstore/groups", json=body)
        response.raise_for_status()

        return id_from_location(response)

    def create(self) -> "EddiEnvironment":

        self._id = str(uuid.uuid4())
        self.server = EddiServer(self.config.server)

        try:
            self.server.start()

            for agent in self.config.agents:
                self._agent_ids[agent.name] = self._create_agent(agent)

            # Grants use agent ids, so secrets are stored after the agents exist.
            for secret in self.config.secrets:
                self._store_secret(secret)

            for group in self.config.groups:
                self._group_ids[group.name] = self._create_group(group)

        except Exception:
            self.server.destroy()
            self.server = None

            self._id = None
            self._agent_ids.clear()
            self._group_ids.clear()

            raise

        return self

    def chat(self, target: str) -> BaseSession:

        if self.server is None:
            raise RuntimeError("Environment has not been created")

        client = self.server.client

        if target in self._group_ids:
            session = GroupSession(client, self._group_ids[target])
        else:
            raise KeyError(f"Unknown chat target: {target!r}")

        self._sessions.append(session)

        return session

    def conversation(self, session: BaseSession) -> BaseConversation:

        if self.server is None:
            raise RuntimeError("Environment has not been created")

        if not isinstance(session, GroupSession):
            raise TypeError(f"Unsupported session type: {type(session)}")

        llm_info = {}
        for group in self.config.groups:
            for member in group.members:
                agent = next(a for a in self.config.agents if a.name == member.agent)
                name = member.display_name or member.agent

                llm_info[name] = LLMInfo(provider=agent.llm.provider, model=agent.llm.model)

        collector = EddiAuditCollector(self.server.client, llm_info)

        return GroupConversation(session, collector)

    def close(self) -> None:

        try:
            for session in self._sessions:
                try:
                    session.close()
                except Exception:
                    logger.exception("Failed to close session")

        finally:
            if self.server is not None:
                self.server.destroy()
                self.server = None

            self._id = None
            self._sessions.clear()
            self._agent_ids.clear()
            self._group_ids.clear()
