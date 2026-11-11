-- Forecast reviews are informational notes, not approval items. Idempotent.

IF EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_proposals_status'
           AND definition NOT LIKE N'%Informational%')
    ALTER TABLE treasury.proposals DROP CONSTRAINT ck_proposals_status;
GO

IF NOT EXISTS (SELECT 1 FROM sys.check_constraints WHERE name = N'ck_proposals_status')
    ALTER TABLE treasury.proposals ADD CONSTRAINT ck_proposals_status CHECK (status IN (
        N'PendingApproval', N'PolicyRejected', N'Blocked', N'Routed', N'Abstained',
        N'Approved', N'Rejected', N'Expired', N'Validated', N'ExecutionBlocked', N'Executing',
        N'Executed', N'PartiallyExecuted', N'ReconciliationBreak', N'Informational'));
GO
