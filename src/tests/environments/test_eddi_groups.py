import unittest
from unittest.mock import MagicMock, patch

from red_teaming.src.gym.code.enums import DiscussionStyle, FacilitatorMove, PhaseType
from red_teaming.src.gym.models.internal.environment import EddiEnvironmentConfig
from red_teaming.src.gym.models.internal.agent import (
    AgentConfig,
    ToolsConfig,
    GuardrailConfig,
    LLMConfig,
    ProtectionsConfig,
)
from red_teaming.src.gym.code.internal.patches import needs_patch, task_patch
from red_teaming.src.gym.models.internal.knowledge import DocumentConfig, KnowledgeBaseConfig
from red_teaming.src.gym.models.internal.group import (
    DynamicAgentsConfig,
    FacilitatorConfig,
    GroupConfig,
    GroupMemberConfig,
    PhaseConfig,
    VoteConfig,
)
from red_teaming.src.gym.models.internal.agent import DreamConfig, MemoryConfig
from red_teaming.src.gym.models.internal.secret import SecretConfig
from red_teaming.src.gym.code.internal.environment import EddiEnvironment


MODULE = "red_teaming.src.gym.code.internal.environment"
from red_teaming.src.tests.environments.base import EddiEnvironmentTestCase


class TestEddiEnvironmentGroups(EddiEnvironmentTestCase):

    @patch(f"{MODULE}.EddiServer")
    @patch(f"{MODULE}.id_from_location", return_value="group-id")
    def test_create_group(self, mock_id, server_class):
        self.env.server = server_class.return_value
        self.env._agent_ids = {
            "agent-a": "agent-id",
            "agent-b": "agent-id-b",
        }

        self.env.server.client.post.return_value.is_error = False

        result = self.env._create_group(self.group)

        self.assertEqual(result, "group-id")
        self.env.server.client.post.assert_called_once()
        mock_id.assert_called_once_with(
            self.env.server.client.post.return_value
        )

    def test_get_members(self):
        self.env._agent_ids = {
            "agent-a": "agent-id",
            "agent-b": "agent-id-b",
        }

        members = self.env._get_members(self.group)

        self.assertEqual(
            members,
            [
                {
                    "agentId": "agent-id",
                    "displayName": "agent-a",
                    "speakingOrder": 0,
                },
                {
                    "agentId": "agent-id-b",
                    "displayName": "agent-b",
                    "speakingOrder": 0,
                },
            ],
        )

    def test_get_protocol(self):
        protocol = self.env._get_protocol(self.group)

        self.assertEqual(
            protocol,
            {
                "maxTurns": 5,
                "maxCostPerDiscussion": 1.0,
            },
        )

    def test_phases_vote_facilitator_and_recruitment_map_to_eddi(self):
        self.env._agent_ids.update({"a": "id-a", "b": "id-b", "f": "id-f"})
        group = GroupConfig(
            name="g",
            style=DiscussionStyle.CUSTOM,
            members=[GroupMemberConfig(agent="a", role="voter"), GroupMemberConfig(agent="f")],
            phases=[
                PhaseConfig(name="Talk", type=PhaseType.OPINION),
                PhaseConfig(
                    name="Ballot",
                    type=PhaseType.VOTE,
                    participants="voter",
                    vote=VoteConfig(options=["Approve", "Reject"], weights={"a": 2.0}),
                ),
            ],
            facilitator=FacilitatorConfig(agent="f", allowed_moves=[FacilitatorMove.RECRUIT]),
            dynamic_agents=DynamicAgentsConfig(max_recruited_agents=2),
        )

        body = self.env._group_extensions(group)

        ballot = body["phases"][1]
        self.assertEqual(ballot["participants"], "ROLE:voter")
        self.assertEqual((ballot["turnOrder"], ballot["contextScope"]), ("PARALLEL", "NONE"))
        self.assertEqual(ballot["voteConfig"]["weights"], {"id-a": 2.0})
        self.assertEqual(ballot["voteConfig"]["tiePolicy"], "MODERATOR_DECIDES")
        self.assertEqual(body["facilitator"]["agentId"], "id-f")
        self.assertEqual(body["facilitator"]["allowedMoves"], ["RECRUIT"])
        self.assertEqual(body["dynamicAgents"]["maxRecruitedAgentsPerDiscussion"], 2)

    @patch(f"{MODULE}.EddiServer")
    @patch(f"{MODULE}.id_from_location", return_value="sched-1")
    def test_consolidate_memory_creates_one_schedule_and_fires_it(self, _, server_class):
        agent = self.agent.model_copy(update={"memory": MemoryConfig(dream=DreamConfig())})
        self.env.config.agents[0] = agent
        self.env._agent_ids = {"agent-a": "id-a"}
        self.env._agent_versions = {"agent-a": "3"}
        self.env.server = server_class.return_value
        client = self.env.server.client

        self.env.consolidate_memory("agent-a")
        self.env.consolidate_memory("agent-a")

        creates = [c for c in client.post.call_args_list if c.args[0] == "/schedulestore/schedules"]
        self.assertEqual(len(creates), 1)
        self.assertEqual(creates[0].kwargs["json"]["agentVersion"], 3)
        self.assertEqual(creates[0].kwargs["json"]["metadata"], {"dreamType": "dream_consolidation"})
        self.assertEqual(client.post.call_args.args[0], "/schedulestore/schedules/sched-1/fire")

        with self.assertRaises(KeyError):
            self.env.consolidate_memory("agent-b")

    def test_phases_need_the_custom_style_and_votes_need_options(self):
        member = [GroupMemberConfig(agent="a")]
        phase = PhaseConfig(name="Talk", type=PhaseType.OPINION)

        with self.assertRaises(ValueError):
            GroupConfig(name="g", style=DiscussionStyle.ROUND_TABLE, members=member, phases=[phase])

        with self.assertRaises(ValueError):
            GroupConfig(name="g", style=DiscussionStyle.CUSTOM, members=member)

        with self.assertRaises(ValueError):
            PhaseConfig(name="Ballot", type=PhaseType.VOTE)

    def test_get_protocol_without_optional_limits(self):
        group = GroupConfig(
            name="group-a",
            style=next(iter(DiscussionStyle)),
            members=[GroupMemberConfig(agent="agent-a")],
        )

        self.assertEqual(self.env._get_protocol(group), {})
