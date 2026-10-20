-- Treasury decision ledger (Azure SQL, Entra-only authentication). Idempotent: safe to re-run.
-- Proposals are written by the policy engine; approvals by the control API. No role may delete rows.

IF SCHEMA_ID(N'treasury') IS NULL EXEC(N'CREATE SCHEMA treasury');
GO

IF OBJECT_ID(N'treasury.proposals', N'U') IS NULL
CREATE TABLE treasury.proposals (
    proposal_id        NVARCHAR(64)   NOT NULL CONSTRAINT pk_proposals PRIMARY KEY,
    proposal_type      NVARCHAR(32)   NOT NULL,
    agent_name         NVARCHAR(64)   NOT NULL,
    status             NVARCHAR(32)   NOT NULL,
    entity_ids         NVARCHAR(400)  NOT NULL,
    amounts            NVARCHAR(1000) NULL,
    confidence         DECIMAL(4, 3)  NULL,
    rationale          NVARCHAR(4000) NOT NULL,
    payload            NVARCHAR(MAX)  NOT NULL CONSTRAINT ck_proposals_payload CHECK (ISJSON(payload) = 1),
    data_as_of         DATETIMEOFFSET NOT NULL,
    expires_at         DATETIMEOFFSET NOT NULL,
    gold_run_id        NVARCHAR(64)   NULL,
    run_id             NVARCHAR(64)   NULL,
    requested_by       NVARCHAR(32)   NULL,
    received_at        DATETIMEOFFSET NOT NULL CONSTRAINT df_proposals_received DEFAULT SYSDATETIMEOFFSET(),
    updated_at         DATETIMEOFFSET NOT NULL CONSTRAINT df_proposals_updated DEFAULT SYSDATETIMEOFFSET(),
    CONSTRAINT ck_proposals_status CHECK (status IN (
        N'PendingApproval', N'PolicyRejected', N'Blocked', N'Routed', N'Abstained',
        N'Approved', N'Rejected', N'Expired', N'Executed'))
);
GO

IF OBJECT_ID(N'treasury.policy_decisions', N'U') IS NULL
CREATE TABLE treasury.policy_decisions (
    decision_id        BIGINT IDENTITY(1, 1) NOT NULL CONSTRAINT pk_policy_decisions PRIMARY KEY,
    proposal_id        NVARCHAR(64)   NOT NULL CONSTRAINT fk_policy_decisions_proposal
                                      REFERENCES treasury.proposals (proposal_id),
    rule_id            NVARCHAR(32)   NOT NULL,
    outcome            NVARCHAR(16)   NOT NULL,
    detail             NVARCHAR(2000) NOT NULL,
    policy_version     NVARCHAR(32)   NOT NULL,
    evaluated_at       DATETIMEOFFSET NOT NULL CONSTRAINT df_policy_decisions_at DEFAULT SYSDATETIMEOFFSET()
);
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = N'ix_policy_decisions_proposal')
CREATE INDEX ix_policy_decisions_proposal ON treasury.policy_decisions (proposal_id);
GO

IF OBJECT_ID(N'treasury.approvals', N'U') IS NULL
CREATE TABLE treasury.approvals (
    approval_id        BIGINT IDENTITY(1, 1) NOT NULL CONSTRAINT pk_approvals PRIMARY KEY,
    proposal_id        NVARCHAR(64)   NOT NULL CONSTRAINT fk_approvals_proposal
                                      REFERENCES treasury.proposals (proposal_id),
    decision           NVARCHAR(16)   NOT NULL CONSTRAINT ck_approvals_decision CHECK (decision IN (N'Approved', N'Rejected')),
    approver_pseudonym NVARCHAR(32)   NOT NULL,
    comment            NVARCHAR(1000) NULL,
    evidence_uri       NVARCHAR(400)  NULL,
    decided_at         DATETIMEOFFSET NOT NULL CONSTRAINT df_approvals_at DEFAULT SYSDATETIMEOFFSET(),
    CONSTRAINT uq_approvals_proposal UNIQUE (proposal_id)
);
GO

IF DATABASE_PRINCIPAL_ID(N'treasury_policy_engine') IS NULL CREATE ROLE treasury_policy_engine;
IF DATABASE_PRINCIPAL_ID(N'treasury_control_api') IS NULL CREATE ROLE treasury_control_api;
GO

GRANT SELECT, INSERT, UPDATE ON treasury.proposals TO treasury_policy_engine;
GRANT SELECT, INSERT ON treasury.policy_decisions TO treasury_policy_engine;
-- Delegated authority: the policy engine records an in-limit approval as a system approver.
GRANT SELECT, INSERT ON treasury.approvals TO treasury_policy_engine;

GRANT SELECT ON treasury.proposals TO treasury_control_api;
GRANT UPDATE (status, updated_at) ON treasury.proposals TO treasury_control_api;
GRANT SELECT ON treasury.policy_decisions TO treasury_control_api;
GRANT SELECT, INSERT ON treasury.approvals TO treasury_control_api;
GO
