-- Asynchronous agent runs and the briefing cache. Idempotent: safe to re-run.
-- The control API owns this table: it records the run, folds in progress and result messages from Service Bus, and
-- serves repeat questions from the latest completed run for the same agent, question, entities and data date.
-- Agents never read or write it, and it holds no approval or execution state.

IF OBJECT_ID(N'treasury.agent_runs', N'U') IS NULL
CREATE TABLE treasury.agent_runs (
    run_id        NVARCHAR(64)   NOT NULL CONSTRAINT pk_agent_runs PRIMARY KEY,
    agent_name    NVARCHAR(64)   NOT NULL,
    cache_key     CHAR(64)       NOT NULL,
    task          NVARCHAR(2000) NOT NULL,
    entity_ids    NVARCHAR(400)  NOT NULL,
    requested_by  NVARCHAR(32)   NOT NULL,
    status        NVARCHAR(16)   NOT NULL CONSTRAINT ck_agent_runs_status
                                 CHECK (status IN (N'Queued', N'Running', N'Succeeded', N'Failed')),
    progress      NVARCHAR(300)  NULL,
    status_code   INT            NULL,
    result        NVARCHAR(MAX)  NULL CONSTRAINT ck_agent_runs_result CHECK (result IS NULL OR ISJSON(result) = 1),
    error         NVARCHAR(1000) NULL,
    data_as_of    DATETIMEOFFSET NULL,
    created_at    DATETIMEOFFSET NOT NULL CONSTRAINT df_agent_runs_created DEFAULT SYSDATETIMEOFFSET(),
    updated_at    DATETIMEOFFSET NOT NULL CONSTRAINT df_agent_runs_updated DEFAULT SYSDATETIMEOFFSET(),
    completed_at  DATETIMEOFFSET NULL
);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_agent_runs_cache')
CREATE INDEX ix_agent_runs_cache ON treasury.agent_runs (cache_key, status, completed_at DESC);
GO

IF DATABASE_PRINCIPAL_ID(N'treasury_control_api') IS NOT NULL
    GRANT SELECT, INSERT, UPDATE ON treasury.agent_runs TO treasury_control_api;
GO
