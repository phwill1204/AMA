# Execution and evidence integrity

**Concern:** can an approved action be altered between approval and execution, or the audit trail rewritten afterwards?

```mermaid
flowchart LR
    P[Proposal] --> PE[Policy engine]
    PE --> AP[Human approval or delegated authority]
    AP --> V[Pre-execution validator]
    V -->|Pass + instruction hash| R[Workflow router]
    R --> X[Execution adapter]
    X -->|hash re-checked| EA[Execution APIM]
    EA --> B[Bank / TMS]
```

## Pre-execution checks (`execution.py`)

Nothing the agent wrote is trusted. The validator re-checks at the moment of execution:

| Check | Prevents |
| --- | --- |
| `PX-APPROVAL-01` | Missing approval, or a message that does not match the recorded one |
| `PX-EVIDENCE-01` | Tampered or missing evidence (SHA-256 recomputed from the immutable archive) |
| `PX-4EYES-01` | Approver being the requester |
| `PX-POLICY-01` | A rule that passed earlier but fails now |
| `PX-GOLD-01` | Executing when reference data is unavailable |
| `PX-INSTR-01` | Malformed instructions |
| `PX-AUTH-01`, `PX-MANDATE-01` | Amounts or tenors beyond delegated authority or mandate |
| `PX-LIQ-01` | Inactive entities, or a lender falling below its buffer |
| `PX-CP-01` | Counterparty limit breaches |

Unverifiable data returns `BLOCK`. Only `Pass` with an instruction hash is forwarded (ADR 0009).

## Tamper resistance

| Risk | Control | Status |
| --- | --- | --- |
| Instruction changed after approval | Instruction SHA-256 re-checked by the adapter | In PoV |
| Evidence swapped | Hash recomputed from the archive; only the audit archive endpoint is accepted | In PoV |
| Replay or double execution | Deterministic Service Bus message IDs with duplicate detection, idempotent evidence writes, dead-lettering | In PoV |
| Audit trail rewritten | Version-level immutable (WORM) GZRS archive, 7-year retention | In PoV |
| Execution outside the trust boundary | Execution APIM separate from the agent tool APIM, own identity, public access off by default | In PoV |
| Ledger tampering | Decisions in `treasury.policy_decisions`. No SQL ledger tables or database-level append-only enforcement | **Gap** |
| Real bank instruction | PoV uses a simulator. Production adapters must verify the same hash and use bank-side dual control | Production design |

## Residual risk

The SQL ledger is not itself tamper-proof. The immutable archive and its hashes are the proof, and reconciliation compares ledger state with bank confirmations. Enabling SQL ledger tables for approvals and policy decisions would close the gap.
