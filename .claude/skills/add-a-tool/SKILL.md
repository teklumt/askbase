---
name: add-a-tool
description: Add a new tool to the Askbase agent, such as a new lookup or a new action that needs confirmation. Use when the agent must read a new kind of data or do something new.
---

# Add a tool

1. **Decide: read or write.** A read runs right away. A write must not. It creates a `pending_actions` row and the user confirms it in the UI. `_create_ticket` in `apps/api/askbase/agent/tools.py` is the example to follow.
2. **Input model.** In `agent/tools.py`, add a `Strict` Pydantic model. Every field is required for the model providers, so optional fields are typed `X | None`.
3. **Definition.** Add it to the tool list in the same file. The description says when to use the tool, what comes back, and what to do when nothing is found.
4. **Implementation.** Add a `_your_tool` method on `Toolbox`.
   - Use `tenant_tx(self.identity)` and parameterized SQL.
   - Register everything the answer may cite with `self._cite(...)`. The verifier only accepts quotes from registered sources.
   - Leave personal data (names, emails, addresses) out of the result.
   - Raise `ToolInputError` with a helpful message for bad input. The model reads it and can try again.
5. **New table?** Write an Alembic migration, and add the table to `TENANT_TABLES` for row-level security.
6. **Outside access.** If it is read-only and useful to other clients, add a route in `routes/tools.py` and register it in `packages/mcp/src/index.ts`. Never expose a write there.
7. **UI.** Give the tool a readable name in `TOOLS` in `apps/web/app/(app)/chat/trace.tsx`.
8. **Tests.** In `tests/test_agent.py`: normal use, bad input, and another tenant's data staying hidden.
9. **Evals.** Add at least three questions to `evals/golden.jsonl` with the tool in `tools`: a plain one, a badly phrased one, and one with no answer. Raise `PROMPT_VERSION`, then follow the `run-evals` skill.
