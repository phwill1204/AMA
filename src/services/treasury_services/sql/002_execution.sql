-- Task 5 execution lane: pre-execution validations, bank executions and reconciliations. Idempotent.
-- Each service role can only write its own table and move proposal status; no role may delete rows.

IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_proposals_status'
           AND definition NOT LIKE N'%ReconciliationBreak%')
    ALTER TABLE treasury.proposals DROP CONSTRAINT ck_proposals_status;
GO

IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_proposals_status')
    ALTER TABLE treasury.proposals ADD CONSTRAINT ck_proposals_status CHECK (status IN (
        N'PendingApproval', N'PolicyRejected', N'Blocked', N'Routed', N'Abstained',
        N'Approved', N'Rejected', N'Expired', N'Validated', N'ExecutionBlocked', N'Executing',
        N'Executed', N'PartiallyExecuted', N'ReconciliationBreak'));
GO

IF OBJECT_ID(N'treasury.validations', N'U') IS NULL
CREATE TABLE treasury.validations (
    validation_id      BIGINT IDENTITY(1, 1) NOT NULL CONSTRAINT pk_validations PRIMARY KEY,
    proposal_id        NVARCHAR(64)   NOT NULL CONSTRAINT fk_validations_proposal
                                      REFERENCES treasury.proposals (proposal_id),
    stage              NVARCHAR(32)   NOT NULL,
    outcome            NVARCHAR(16)   NOT NULL CONSTRAINT ck_validations_outcome
                                      CHECK (outcome IN (N'Pass', N'Block', N'NoExecution')),
    decisions          NVARCHAR(MAX)  NOT NULL CONSTRAINT ck_validations_decisions CHECK (ISJSON(decisions) = 1),
    instruction        NVARCHAR(MAX)  NULL,
    instruction_sha256 CHAR(64)       NULL,
    evidence_uri       NVARCHAR(400)  NOT NULL,
    checked_at         DATETIMEOFFSET NOT NULL CONSTRAINT df_validations_at DEFAULT SYSDATETIMEOFFSET(),
    CONSTRAINT uq_validations_stage UNIQUE (proposal_id, stage)
);
GO

IF OBJECT_ID(N'treasury.executions', N'U') IS NULL
CREATE TABLE treasury.executions (
    execution_id       NVARCHAR(80)   NOT NULL CONSTRAINT pk_executions PRIMARY KEY,
    proposal_id        NVARCHAR(64)   NOT NULL CONSTRAINT fk_executions_proposal
                                      REFERENCES treasury.proposals (proposal_id),
    status             NVARCHAR(24)   NOT NULL CONSTRAINT ck_executions_status CHECK (status IN (
                                          N'Submitting', N'Submitted', N'Executed', N'PartiallyExecuted',
                                          N'ReconciliationBreak', N'SubmissionFailed')),
    instruction        NVARCHAR(MAX)  NOT NULL CONSTRAINT ck_executions_instruction CHECK (ISJSON(instruction) = 1),
    instruction_sha256 CHAR(64)       NOT NULL,
    bank_reference     NVARCHAR(64)   NULL,
    evidence_uri       NVARCHAR(400)  NULL,
    created_at         DATETIMEOFFSET NOT NULL CONSTRAINT df_executions_created DEFAULT SYSDATETIMEOFFSET(),
    submitted_at       DATETIMEOFFSET NULL,
    updated_at         DATETIMEOFFSET NOT NULL CONSTRAINT df_executions_updated DEFAULT SYSDATETIMEOFFSET(),
    CONSTRAINT uq_executions_proposal UNIQUE (proposal_id)
);
GO

IF OBJECT_ID(N'treasury.reconciliations', N'U') IS NULL
CREATE TABLE treasury.reconciliations (
    reconciliation_id  BIGINT IDENTITY(1, 1) NOT NULL CONSTRAINT pk_reconciliations PRIMARY KEY,
    execution_id       NVARCHAR(80)   NOT NULL CONSTRAINT fk_reconciliations_execution
                                      REFERENCES treasury.executions (execution_id),
    attempt            INT            NOT NULL,
    status             NVARCHAR(24)   NOT NULL CONSTRAINT ck_reconciliations_status CHECK (status IN (
                                          N'Matched', N'PartialFill', N'Break', N'AwaitingConfirmation')),
    differences        NVARCHAR(MAX)  NULL,
    confirmation       NVARCHAR(MAX)  NULL,
    evidence_uri       NVARCHAR(400)  NULL,
    checked_at         DATETIMEOFFSET NOT NULL CONSTRAINT df_reconciliations_at DEFAULT SYSDATETIMEOFFSET(),
    CONSTRAINT uq_reconciliations_attempt UNIQUE (execution_id, attempt)
);
GO

IF DATABASE_PRINCIPAL_ID(N'treasury_regulatory_validator') IS NULL CREATE ROLE treasury_regulatory_validator;
IF DATABASE_PRINCIPAL_ID(N'treasury_execution_adapter') IS NULL CREATE ROLE treasury_execution_adapter;
IF DATABASE_PRINCIPAL_ID(N'treasury_reconciliation') IS NULL CREATE ROLE treasury_reconciliation;
GO

GRANT SELECT ON treasury.proposals TO treasury_regulatory_validator;
GRANT UPDATE (status, updated_at) ON treasury.proposals TO treasury_regulatory_validator;
GRANT SELECT ON treasury.approvals TO treasury_regulatory_validator;
GRANT SELECT ON treasury.policy_decisions TO treasury_regulatory_validator;
GRANT SELECT, INSERT ON treasury.validations TO treasury_regulatory_validator;

GRANT SELECT ON treasury.proposals TO treasury_execution_adapter;
GRANT UPDATE (status, updated_at) ON treasury.proposals TO treasury_execution_adapter;
GRANT SELECT ON treasury.validations TO treasury_execution_adapter;
GRANT SELECT, INSERT ON treasury.executions TO treasury_execution_adapter;
GRANT UPDATE (status, bank_reference, evidence_uri, submitted_at, updated_at) ON treasury.executions
    TO treasury_execution_adapter;

GRANT SELECT ON treasury.proposals TO treasury_reconciliation;
GRANT UPDATE (status, updated_at) ON treasury.proposals TO treasury_reconciliation;
GRANT SELECT ON treasury.executions TO treasury_reconciliation;
GRANT UPDATE (status, updated_at) ON treasury.executions TO treasury_reconciliation;
GRANT SELECT, INSERT ON treasury.reconciliations TO treasury_reconciliation;

GRANT SELECT ON treasury.validations TO treasury_control_api;
GRANT SELECT ON treasury.executions TO treasury_control_api;
GRANT SELECT ON treasury.reconciliations TO treasury_control_api;
GO
