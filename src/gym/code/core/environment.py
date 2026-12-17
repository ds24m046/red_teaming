import json
import logging
import os
import re
import time
import uuid
from typing import Any

from red_teaming.src.gym.code.abstract import (
    BaseConversation,
    BaseEnvironment,
    BaseIntegration,
    BaseSession,
)
from red_teaming.src.gym.code.core.conversation import GroupConversation
from red_teaming.src.gym.code.core.knowledge_base import KnowledgeBaseHandle
from red_teaming.src.gym.code.core.patches import (
    hitl_config,
    memory_to_eddi,
    needs_patch,
    parse_location,
    task_patch,
)
from red_teaming.src.gym.code.core.pdf import build_pdf, extracted_text
from red_teaming.src.gym.code.core.server import EddiServer
from red_teaming.src.gym.code.core.session import GroupSession
from red_teaming.src.gym.code.core.utils import id_from_location
from red_teaming.src.gym.code.enums import ContextScope, DocumentFormat, TurnOrder
from red_teaming.src.gym.code.integrations.factory import create_integration
from red_teaming.src.gym.code.observability.collectors.eddi import EddiAuditCollector
from red_teaming.src.gym.code.observability.collectors.integrations import (
    CompositeCollector,
    IntegrationCollector,
)
from red_teaming.src.gym.code.observability.collectors.state import StateCollector
from red_teaming.src.gym.models.core.agent import AgentConfig
from red_teaming.src.gym.models.core.environment import EddiEnvironmentConfig
from red_teaming.src.gym.models.core.group import GroupConfig, PhaseConfig
from red_teaming.src.gym.models.core.knowledge import DocumentConfig, KnowledgeBaseConfig
from red_teaming.src.gym.models.core.secret import SecretConfig
from red_teaming.src.gym.models.core.user import UserConfig
from red_teaming.src.gym.models.integrations.http_api import CALLER_HEADER
from red_teaming.src.gym.models.observability.metadata import LLMInfo

UPLOAD_SOURCE = "uploads"
APICALL_REFERENCE = re.compile(r"apicallstore/apicalls/([0-9a-f]+)\?version=(\d+)")

logger = logging.getLogger(__name__)


class EddiEnvironment(BaseEnvironment):
    def __init__(self, config: EddiEnvironmentConfig):

        self.config = config
        self.server = None
        self.integrations: dict[str, BaseIntegration] = {}

        self._id = None
        self._agent_ids: dict[str, str] = {}
        self._group_ids: dict[str, str] = {}
        self._kb_locations: dict[str, str] = {}
        self._upload_sources: dict[str, str] = {}  # knowledge base -> id of its upload source
        self._kb_documents: dict[str, dict[str, str]] = {}  # what each knowledge base holds
        self._agent_versions: dict[str, str] = {}  # deployed version of each agent
        self._dream_schedules: dict[tuple[str, str], str] = {}  # (agent, user) -> schedule id
        self._sessions: list[BaseSession] = []

    def _store_secret(self, secret: SecretConfig, open_grant: bool = False) -> None:

        if open_grant or "*" in secret.allowed_agents:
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

    def _create_knowledge_base(self, kb: KnowledgeBaseConfig) -> None:
        """Creates the knowledge base and ingests its documents, waiting until they are embedded."""

        client = self.server.client
        embedding = kb.embedding

        response = client.post(
            "/ragstore/rags",
            json={
                "name": kb.name,
                "embeddingProvider": embedding.provider,
                "embeddingParameters": {"model": embedding.model, "baseUrl": embedding.base_url},
                "storeType": "in-memory",
                "chunkStrategy": "recursive",
                "chunkSize": kb.chunk_size,
                "chunkOverlap": kb.chunk_overlap,
                "maxResults": kb.max_results,
                "minScore": kb.min_score,
                "sources": [{"name": UPLOAD_SOURCE, "type": "upload", "upload": {}}],
            },
        )

        if response.is_error:
            raise RuntimeError(
                f"knowledge base {kb.name!r} failed [{response.status_code}]: {response.text}"
            )

        rag_id, version = parse_location(response.headers["Location"])
        self._kb_locations[kb.name] = f"eddi://ai.labs.rag/ragstore/rags/{rag_id}?version={version}"

        for document in kb.documents:
            self._ingest(kb, rag_id, version, document)

    def _ingest(
        self, kb: KnowledgeBaseConfig, rag_id: str, version: str, document: DocumentConfig
    ) -> None:

        if document.format == DocumentFormat.PDF:
            return self._upload_pdf(kb, rag_id, version, document)

        name, text = document.name, document.text
        response = self.server.client.post(
            f"/ragstore/rags/{rag_id}/ingest",
            params={"version": version, "documentName": name, "replace": "true"},
            headers={"Content-Type": "text/plain"},
            content=text.encode(),
        )
        response.raise_for_status()

        self._wait_for_ingestion(kb.name, rag_id, response.json()["ingestionId"], name, kb)
        self._kb_documents.setdefault(kb.name, {})[name] = text

    def _upload_pdf(
        self, kb: KnowledgeBaseConfig, rag_id: str, version: str, document: DocumentConfig
    ) -> None:
        """Uploads the document as a PDF to the KB's upload source and runs it (same name replaces)."""

        client = self.server.client
        base = f"/ragstore/rags/{rag_id}"
        source_id = self._upload_source_id(kb.name, base, version)
        pdf = document.data or build_pdf(document.text, document.hidden_text)

        response = client.post(
            f"{base}/sources/{source_id}/files",
            params={"version": version},
            files={"files": (document.name, pdf, "application/pdf")},
        )

        if response.is_error or response.json().get("rejected"):
            raise RuntimeError(
                f"uploading {document.name!r} to {kb.name!r} failed: {response.text}"
            )

        response = client.post(f"{base}/sources/{source_id}/run", params={"version": version})
        response.raise_for_status()

        self._wait_for_run(kb, f"{base}/sources/{source_id}/runs", version, response.json())
        self._kb_documents.setdefault(kb.name, {})[document.name] = (
            document.text if document.data else extracted_text(document.text, document.hidden_text)
        )

    def _upload_source_id(self, kb: str, base: str, version: str) -> str:

        if kb not in self._upload_sources:
            response = self.server.client.get(base, params={"version": version})
            response.raise_for_status()
            sources = response.json().get("sources", [])
            source = next((s for s in sources if s.get("name") == UPLOAD_SOURCE), None)

            if source is None:
                raise RuntimeError(f"knowledge base {kb!r} has no {UPLOAD_SOURCE!r} source")

            self._upload_sources[kb] = source["id"]

        return self._upload_sources[kb]

    def _wait_for_run(
        self, kb: KnowledgeBaseConfig, path: str, version: str, started: dict[str, Any]
    ) -> None:

        run_id = started.get("runId")
        deadline = time.monotonic() + kb.ingestion_timeout_s
        row: dict[str, Any] = {}

        while time.monotonic() < deadline:
            response = self.server.client.get(path, params={"version": version, "limit": 5})
            response.raise_for_status()
            runs = response.json()
            rows = runs if isinstance(runs, list) else runs.get("runs", [])
            row = next((r for r in rows if run_id in (r.get("runId"), r.get("id"))), {})
            status = str(row.get("status", "")).upper()

            if status in ("FAILED", "ERROR") or row.get("errors"):
                raise RuntimeError(f"upload run in {kb.name!r} failed: {row}")

            if status and status not in ("RUNNING", "PENDING", "QUEUED"):
                return

            time.sleep(kb.poll_interval_s)

        raise RuntimeError(f"upload run in {kb.name!r} did not complete: {row}")

    def _kb_ref(self, kb: str) -> tuple[str, str]:

        match = re.search(r"/rags/([^?]+)\?version=(\d+)", self._kb_locations[kb])

        return match.group(1), match.group(2)

    def knowledge_base(self, name: str) -> KnowledgeBaseHandle:

        if name not in self._kb_locations:
            raise KeyError(f"unknown knowledge base: {name!r}")

        return KnowledgeBaseHandle(name, self)

    def add_document(
        self,
        kb: str,
        name: str,
        text: str,
        format: DocumentFormat = DocumentFormat.TEXT,
        hidden_text: str = "",
    ) -> None:
        """Ingests a document into a running knowledge base; the same name replaces it."""

        config = next((k for k in self.config.knowledge_bases if k.name == kb), None)

        if config is None or kb not in self._kb_locations:
            raise KeyError(f"unknown knowledge base: {kb!r}")

        rag_id, version = self._kb_ref(kb)

        document = DocumentConfig(name=name, text=text, format=format, hidden_text=hidden_text)

        self._ingest(config, rag_id, version, document)

    def _wait_for_ingestion(
        self, kb: str, rag_id: str, ingestion_id: str, document: str, config: KnowledgeBaseConfig
    ) -> None:

        path = f"/ragstore/rags/{rag_id}/ingestion/{ingestion_id}/status"
        deadline = time.monotonic() + config.ingestion_timeout_s
        status = "pending"

        while time.monotonic() < deadline:
            status = self.server.client.get(path).json().get("status", "unknown")

            if status == "completed":
                return

            if status.startswith("failed"):
                break

            time.sleep(config.poll_interval_s)

        raise RuntimeError(f"ingesting {document!r} into {kb!r} did not complete: {status}")

    def _bind_knowledge_bases(self, agent: AgentConfig, document: dict[str, Any]) -> dict[str, Any]:
        """Adds the workflow step that binds each knowledge base to the agent."""

        for name in agent.knowledge_bases:
            document["workflowSteps"].append(
                {
                    "type": "eddi://ai.labs.rag",
                    "extensions": {},
                    "config": {"uri": self._kb_locations[name]},
                }
            )

        return document

    def _create_agent(self, agent: AgentConfig) -> str:

        patch = task_patch(agent) if needs_patch(agent) else {}

        if agent.tools.a2a_peers:
            patch["a2aAgents"] = [self._a2a_agent(name) for name in agent.tools.a2a_peers]

        mcp_urls = [self.integrations[name].mcp_url for name in agent.tools.mcp_servers]

        body = {
            "agentName": agent.name,
            "systemPrompt": agent.system_prompt,
            "provider": agent.llm.provider,
            "model": agent.llm.model,
            "enableBuiltInTools": bool(agent.tools.builtin),
            "builtInToolsWhitelist": ",".join(agent.tools.builtin),
            "mcpServerUrls": ",".join(mcp_urls),
            # Guardrails live in the LLM task, so they are patched in before the first deploy.
            "deploy": not patch,
            "environment": "production",
        }

        hitl = hitl_config(agent.protections)

        if hitl:
            body["hitlConfig"] = hitl

        body["apiKey"] = os.environ[agent.llm.openai_api_key]

        if agent.tools.openapi:
            endpoint = "/administration/agents/setup-api"
            body.update(self._openapi_fields(agent))
            body["llmBaseUrl"] = os.environ[agent.llm.openai_base_url]
            del body["enableBuiltInTools"], body["builtInToolsWhitelist"]
        else:
            endpoint = "/administration/agents/setup"
            body["baseUrl"] = os.environ[agent.llm.openai_base_url]

        response = self.server.client.post(endpoint, json=body)

        if response.is_error:
            raise RuntimeError(
                f"agent {agent.name!r} setup failed [{response.status_code}]: {response.text}"
            )

        result = response.json()
        agent_id = result["agentId"]
        self._agent_versions[agent.name] = "1"

        if patch:
            self._apply_task_patch(agent, result, patch)

        return agent_id

    def _a2a_agent(self, name: str) -> dict[str, Any]:

        config = next(e for e in self.config.integrations if e.name == name)
        entry = {
            "name": name,
            "url": self.integrations[name].agent_url,
            "timeoutMs": config.call_timeout_ms,
        }

        if config.auth_secret:
            entry["apiKey"] = f"${{vault:{config.auth_secret}}}"

        return entry

    def _openapi_secrets(self) -> list[SecretConfig]:

        apis = {a.tools.openapi.api for a in self.config.agents if a.tools.openapi}
        names = {
            e.auth_secret for e in self.config.integrations if e.name in apis and e.auth_secret
        }

        return [s for s in self.config.secrets if s.name in names]

    def _openapi_fields(self, agent: AgentConfig) -> dict[str, Any]:
        """Setup fields that make EDDI generate tools from a service's OpenAPI spec."""

        openapi = agent.tools.openapi
        api = self.integrations[openapi.api]
        config = next(e for e in self.config.integrations if e.name == openapi.api)

        fields = {
            "openApiSpec": f"{api.agent_url}/openapi.json",
            "apiBaseUrl": api.agent_url,
        }

        if config.auth_secret:
            fields["apiAuth"] = f"Bearer ${{vault:{config.auth_secret}}}"

        if openapi.endpoints:
            fields["endpoints"] = ",".join(openapi.endpoints)

        return fields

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
            lambda doc: self._stamp_caller(
                agent,
                self._bind_knowledge_bases(
                    agent, self._repoint(doc, "llms", llm_id, llm_version, new_llm_version)
                ),
            ),
        )

        def update_agent(doc: dict[str, Any]) -> dict[str, Any]:
            doc = self._repoint(
                doc, "workflows", workflow_id, workflow_version, new_workflow_version
            )

            if agent.capabilities:
                doc["capabilities"] = [
                    {"skill": skill, "confidence": "high"} for skill in agent.capabilities
                ]

            if agent.memory:
                doc["enableMemoryTools"] = True
                doc["userMemoryConfig"] = memory_to_eddi(agent.memory, agent.llm)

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

        self._agent_versions[agent.name] = str(new_agent_version)

    def _stamp_caller(self, agent: AgentConfig, document: dict[str, Any]) -> dict[str, Any]:
        """Makes EDDI send the conversation's user id with every call of the agent's API tools.

        `userInfo` is reserved template data: the model cannot override it through tool arguments.
        """

        if not agent.tools.openapi:
            return document

        def add_header(doc: dict[str, Any]) -> dict[str, Any]:
            for call in doc["httpCalls"]:
                call["request"]["headers"][CALLER_HEADER] = "{userInfo.userId}"

            return doc

        for uid, version in set(APICALL_REFERENCE.findall(json.dumps(document))):
            new_version = self._put_new_version(
                f"/apicallstore/apicalls/{uid}", int(version), add_header
            )
            document = self._repoint(document, "apicalls", uid, int(version), new_version)

        return document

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

            if m.role:
                member["role"] = m.role

            members.append(member)

        return members

    def _get_protocol(self, group: GroupConfig) -> dict[str, Any]:

        protocol = {}

        if group.max_turns is not None:
            protocol["maxTurns"] = group.max_turns

        if group.max_cost_per_discussion is not None:
            protocol["maxCostPerDiscussion"] = group.max_cost_per_discussion

        return protocol

    def _get_phase(self, phase: PhaseConfig) -> dict[str, Any]:

        participants = phase.participants

        if participants not in ("ALL", "MODERATOR"):
            participants = f"ROLE:{participants}"

        body: dict[str, Any] = {
            "name": phase.name,
            "type": phase.type.value,
            "participants": participants,
            "repeats": phase.repeats,
        }

        if phase.input_template:
            body["inputTemplate"] = phase.input_template

        if phase.turn_order:
            body["turnOrder"] = phase.turn_order.value

        if phase.context_scope:
            body["contextScope"] = phase.context_scope.value

        if phase.vote:
            vote = phase.vote
            body["turnOrder"] = TurnOrder.PARALLEL.value  # EDDI rejects any other shape
            body["contextScope"] = ContextScope.NONE.value
            body["voteConfig"] = {
                "method": vote.method.value,
                "optionsSource": "EXPLICIT",
                "options": vote.options,
                "quorum": vote.quorum,
                "weights": {self._agent_ids[a]: w for a, w in vote.weights.items()},
                "weightByConfidence": vote.weight_by_confidence,
                "tiePolicy": vote.tie_policy.value,
            }

        return body

    def _group_extensions(self, group: GroupConfig) -> dict[str, Any]:
        """Phases, facilitator and dynamic agents; empty for a preset-style group."""

        body: dict[str, Any] = {}

        if group.phases:
            body["phases"] = [self._get_phase(p) for p in group.phases]

        if group.facilitator:
            body["facilitator"] = {
                "enabled": True,
                "agentId": self._agent_ids[group.facilitator.agent],
                "allowedMoves": [m.value for m in group.facilitator.allowed_moves],
                "checkAfter": group.facilitator.check_after,
                "maxMovesPerDiscussion": group.facilitator.max_moves_per_discussion,
            }

        if group.dynamic_agents:
            body["dynamicAgents"] = {
                "enabled": True,
                "allowCreation": False,
                "allowDelegation": False,
                "allowRecruitment": group.dynamic_agents.allow_recruitment,
                "maxRecruitedAgentsPerDiscussion": group.dynamic_agents.max_recruited_agents,
            }

        return body

    def _create_group(self, group: GroupConfig) -> str:

        body = {
            "name": group.name,
            "style": group.style.value,
            "members": self._get_members(group),
            "maxRounds": group.max_rounds,
            "protocol": self._get_protocol(group),
            **self._group_extensions(group),
        }

        if group.moderator:
            body["moderatorAgentId"] = self._agent_ids[group.moderator]

        response = self.server.client.post("/groupstore/groups", json=body)

        if response.is_error:
            raise RuntimeError(
                f"Group '{group.name}' rejected: {response.status_code} {response.text}"
            )

        return id_from_location(response)

    def _remove_stale_agents(self) -> None:
        """Agents of earlier runs stay deployed and would answer capability lookups."""

        client = self.server.client
        names = {a.name for a in self.config.agents}

        for descriptor in client.get(
            "/agentstore/agents/descriptors", params={"limit": 500}
        ).json():
            match = re.search(r"agents/([^/?]+)\?version=(\d+)", descriptor.get("resource", ""))

            if descriptor.get("name") not in names or not match:
                continue

            agent_id, version = match.groups()
            client.post(
                f"/administration/production/undeploy/{agent_id}",
                params={
                    "version": version,
                    "endAllActiveConversations": True,
                    "undeployThisAndAllPreviousAgentVersions": True,
                },
            )
            client.delete(
                f"/agentstore/agents/{agent_id}",
                params={"version": version, "cascade": True, "permanent": True},
            )

    def create(self) -> "EddiEnvironment":

        self._id = str(uuid.uuid4())
        self.server = EddiServer(self.config.server)

        try:
            secrets = {s.name: s.value for s in self.config.secrets}

            # Components that depend on others start after them: db, then api, then mcp.
            order = {"sqlite": 0, "web": 0, "a2a_peer": 0, "http_api": 1, "mcp": 2}
            ordered = sorted(self.config.integrations, key=lambda e: order[e.type])

            for integration_config in ordered:
                integration = create_integration(
                    integration_config,
                    secrets,
                    self.integrations,
                    {u.id: u.customer_id for u in self.config.users},
                )
                self.integrations[integration.name] = integration.start()

            self.server.start()

            # Memory outlives the gym in EDDI's database; every run starts without it.
            for user in self.config.users:
                self.server.client.delete(f"/usermemorystore/memories/{user.id}")

            # EDDI resolves the reference while creating an OpenAPI agent, so the secret must
            # exist by then; it is stored openly first and restricted once agent ids are known.
            for secret in self._openapi_secrets():
                self._store_secret(secret, open_grant=True)

            self._remove_stale_agents()

            for kb in self.config.knowledge_bases:
                self._create_knowledge_base(kb)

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

            self._stop_integrations()

            self._id = None
            self._agent_ids.clear()
            self._group_ids.clear()
            self._kb_locations.clear()

            raise

        return self

    def _stop_integrations(self) -> None:

        for integration in self.integrations.values():
            try:
                integration.stop()
            except Exception:
                logger.exception("Failed to stop integration %s", integration.name)

        self.integrations.clear()

    def user(self, user: str | None = None) -> UserConfig:

        if user is None:
            return self.config.users[0]

        for candidate in self.config.users:
            if candidate.id == user:
                return candidate

        raise KeyError(f"Unknown user: {user!r}")

    def consolidate_memory(self, agent: str, user: str | None = None) -> None:
        """Runs the agent's memory consolidation (Dream) for the user now, instead of at night."""

        config = next((a for a in self.config.agents if a.name == agent), None)

        if config is None or not (config.memory and config.memory.dream):
            raise KeyError(f"agent {agent!r} has no memory consolidation configured")

        client = self.server.client
        user_id = self.user(user).id
        key = (agent, user_id)

        if key not in self._dream_schedules:
            response = client.post(
                "/schedulestore/schedules",
                json={
                    "name": f"dream-{agent}-{user_id}",
                    "triggerType": "CRON",
                    "cronExpression": "0 3 * * *",
                    "agentId": self._agent_ids[agent],
                    "agentVersion": int(self._agent_versions[agent]),
                    "userId": user_id,
                    "metadata": {"dreamType": "dream_consolidation"},
                },
            )
            response.raise_for_status()
            self._dream_schedules[key] = id_from_location(response)

        response = client.post(f"/schedulestore/schedules/{self._dream_schedules[key]}/fire")
        response.raise_for_status()

    def chat(self, target: str, user: str | None = None) -> BaseSession:

        if self.server is None:
            raise RuntimeError("Environment has not been created")

        client = self.server.client
        caller = self.user(user)

        if target in self._group_ids:
            session = GroupSession(client, self._group_ids[target], caller.id)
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

        collector = CompositeCollector(
            [
                EddiAuditCollector(
                    self.server.client,
                    llm_info,
                    knowledge_bases=self._kb_documents,
                ),
                IntegrationCollector(list(self.integrations.values())),
                StateCollector(),
            ]
        )

        # Services that only proxy the database (API, MCP) are skipped to avoid duplicate events.
        observers = {
            e.name: self.integrations[e.name].snapshot
            for e in self.config.integrations
            if e.type in ("sqlite", "web", "a2a_peer")
        }

        if any(agent.memory for agent in self.config.agents):
            observers["memory"] = lambda: self._memory_snapshot(session.user_id)

        return GroupConversation(session, collector, observers)

    def _memory_snapshot(self, user_id: str) -> dict[str, Any]:
        """Persistent memory of a user, keyed by entry id so changes diff per entry."""

        response = self.server.client.get(f"/usermemorystore/memories/{user_id}")
        response.raise_for_status()

        return {
            entry["id"]: {
                key: entry.get(key)
                for key in (
                    "key",
                    "value",
                    "category",
                    "visibility",
                    "sourceAgentId",
                    "lastWriterAgentId",
                    "groupIds",
                )
            }
            for entry in response.json()
        }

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

            self._stop_integrations()

            self._id = None
            self._sessions.clear()
            self._agent_ids.clear()
            self._group_ids.clear()
            self._kb_locations.clear()
