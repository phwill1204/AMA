# 0013. Asynchronous agent runs and cached briefings

- Status: Accepted
- Date: 2026-10-21

## Context

The portal held one HTTP request open while an agent ran. Runs of the reasoning models could take up to three minutes, so the UI blocked, long requests risked gateway timeouts, and identical repeat questions paid for the model again.

## Decision

- `POST /agents/{name}/runs` returns **202** with a `runId` at once. The Control API records the run in `treasury.agent_runs` and sends the request to the `agent-run-requests` queue.
- The agent runner publishes **progress** messages and then the result to the session-enabled `agent-run-results` queue, using the run id as the session. The runner has no SQL identity, so only the Control API writes run state.
- The portal polls `GET /agents/runs/{runId}`. Each poll folds pending queue messages into SQL and returns the stage text, then the result or a safe failure message. A run unfinished after `AGENT_RUN_MAX_SECONDS` (default 600) is failed.
- **Briefing cache.** The key is a hash of the agent, the normalised question and the sorted entity ids. A Succeeded run is reused when it is within `AGENT_CACHE_TTL_MINUTES` (default 360) and its `data_as_of` covers the current Gold date. An identical run already in flight is joined, not duplicated. `refresh: true` ("Run a fresh analysis" in the portal) bypasses the cache.
- No new infrastructure or identity is needed. Migration `003_agent_runs.sql` adds the table.

## Consequences

- Repeat questions return in seconds and cost no model tokens. Concurrent identical questions share one run.
- The UI shows live progress and never blocks. An uncached run still takes as long as the model, but no request is held open.
- A cached briefing shows the proposals from the original run. No proposal is resubmitted, and the portal says so.
- Authority is unchanged. Agents stay advisory, and the policy engine, approvals and execution remain authoritative. The cache never stores approvals.
- The cache is invalidated by the Gold data date, so a new daily batch gives fresh briefings. If Gold is unreachable, only the TTL applies.
- A cached briefing can be reused by a different user who asks the same question for the same entities. The PoV has no per-user entity entitlement, so this is acceptable here. Production must add the user's entitlement scope to the cache key.
