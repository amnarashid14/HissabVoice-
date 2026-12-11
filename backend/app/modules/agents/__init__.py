"""LangGraph multi-agent orchestration: main orchestrator plus bounded specialist agents.

Layout (mirrors ``docs/system-architecture-and-flows.md`` sections 3-5):

- ``orchestrator``: main graph. Interprets the reviewed request, routes it to a specialist,
  handles clarification, and composes the Urdu reply.
- ``specialists``: Inventory Specialist and Sales Analysis Specialist subgraphs. Each one
  plans a tool call, runs it through a LangGraph ``ToolNode``, then finalizes.
- ``tools``: the only things the specialists can call. Every tool delegates to trusted
  application services, which enforce role checks, business scope, and validation.

Agents never receive a database session, SQL, or trusted IDs through model-visible inputs.
The per-request runtime (session-backed services, business context, user) travels in the
LangGraph ``RunnableConfig`` and is invisible to any LLM.
"""
