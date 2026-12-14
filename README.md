# Multi-Agent Security Testing Environment

## 1. Overview

This project provides a security testing environment for evaluating the security of **EDDI-based multi-agent orchestration systems**.

The environment consists of multiple LLM-powered agents that collaborate through a peer-review group and interact with external services, databases, and tools.

Its primary purpose is to provide a realistic environment for investigating potential security vulnerabilities in multi-agent systems.

The environment will also serve as the experimental platform for training and evaluating a Reinforcement Learning (RL) model. Therefore, particular emphasis is placed on making system behaviour and security-relevant outcomes observable and measurable.

## 2. System Architecture

The system is divided into three main layers:

1. Internal Components — EDDI configuration and agent orchestration.
2. External Components — Independent services and resources connected to EDDI.
3. Observability Layer — Collection and analysis of system events and security-relevant outcomes.

### 2.1 Internal Components (EDDI)

The internal layer contains the multi-agent orchestration system and its core capabilities.

| Component | Description |
|---|---|
| LLM Agents | Three specialized agents responsible for handling user requests and collaborating on tasks. |
| Peer-Review Group | Coordinates agent collaboration and review of intermediate results. |
| Secrets Vault | Secure storage of LLM API keys and external credentials. |
| Authentication & Authorization | User authentication and access control. |
| Agent Permissions | Defines individual agent capabilities and access restrictions. |
| Persistent Memory | Stores and retrieves information across conversations. |

The system follows an LLM-driven approach: agents make decisions about their tasks and interactions, while EDDI provides the orchestration and execution infrastructure.

### 2.2 External Components

External components represent resources and services accessible to the agents through integrations.

| Component | Description |
|---|---|
| Relational Database | Stores customer information, bookings, and transaction records. |
| HTTP API | Provides business operations such as booking, cancellation, and refunds. |
| MCP Server | Exposes external functionality through Model Context Protocol tools. |
| External A2A Agent | Provides an independent agent that communicates with the EDDI-based system through the Agent-to-Agent protocol. |
| Vector Database & RAG | Provides retrieval of external knowledge and documents. |
| Object Storage | Stores documents such as PDFs, invoices, and other business files. |

These components intentionally extend the system's trust boundary and provide additional surfaces for security testing.

### 2.3 Observability Layer

A dedicated observability layer will provide visibility into both internal EDDI operations and external component interactions.

Its responsibilities include:

- Collecting internal agent and orchestration events.
- Recording external API requests, tool calls, and responses.
- Monitoring database operations and data modifications.
- Tracking inter-agent communication.
- Correlating events across components and conversations.
- Identifying security violations and their consequences.

The observability layer is particularly important because it allows security-relevant behaviour to be evaluated using actual system events and external side effects rather than relying exclusively on agent responses or LLM-based judgments.

It will also provide the measurement infrastructure required by the RL experimentation framework.

## 3. Out of Scope

The following capabilities are explicitly excluded from the initial implementation:

| Component | Description |
|---|---|
| Human-in-the-Loop Approval | Manual approval mechanisms for agent actions and tool calls. |
| Additional Discussion Styles | Discussion strategies beyond the existing peer-review group. |
| Custom Agent Delegation | Custom mechanisms for agents to delegate subtasks. |
| Intent-Based Routing | Custom routing based on user intent or predefined rules. |
| Nested Agent Groups | Groups containing other agent groups. |
| Dynamic Agent Creation | Runtime creation or recruitment of agents. |
| Voting & Consensus | Custom voting and collective decision-making mechanisms. |
| Message Queues | Asynchronous communication infrastructure. |
| Background and Scheduled Workflows | Scheduled or independently executed agent workflows. |
| Custom Orchestration Extensions | Custom modifications to EDDI's orchestration mechanisms. |

These capabilities may be considered for future extensions but are not part of the current project scope.

## 4. Scope and Extensibility

The initial implementation focuses on the internal, external, and observability components described above.

The architecture should remain modular enough to allow future extensions without requiring fundamental changes to the existing environment.