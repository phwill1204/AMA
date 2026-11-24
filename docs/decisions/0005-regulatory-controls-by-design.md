# 0005. Regulatory controls by design

- Status: Accepted
- Date: 2026-09-30

## Context

The [regulatory assessment](../compliance/regulatory-assessment.md) identified 39 gaps (since removed from that document) across EMIR, MiFID II, DORA/NIS2, GDPR, Swedish accounting, IFRS 9 and the EU AI Act. Four of them change how the agents behave, not just what data is stored:

- **EMIR reporting responsibility.** If the group is NFC−, EU banks report OTC trades on each subsidiary's behalf. An agent that "submits EMIR reports" under the group LEI would be doing the wrong job with the wrong identifier.
- **Hedge accounting.** IFRS 9 requires a hedge designation **before** the trade. A trade executed first loses hedge accounting for good.
- **Speculation.** Trades without an underlying exposure count towards the EMIR clearing threshold and could put the MiFID exemption at risk.
- **Inside information and personal data.** Covenant breaches can be inside information under MAR. Immutable logs conflict with GDPR minimisation unless identities are pseudonymised.

## Decision

1. **Two layers of control.**
   - Agents follow [shared regulatory guardrails](../../src/agents/shared/regulatory-guardrails.md).
   - Deterministic [regulatory checks](../../src/control-plane/policy/regulatory-checks.json) enforce the same rules independently.
   - Agent claims (`regulatoryContext`) are always recalculated, never trusted.
2. **The proposal contract** ([proposal.schema.json](../../src/agents/schemas/proposal.schema.json)) requires:
   - evidence;
   - an abstention path;
   - for hedges: hedged exposures, EMIR scope, the entity LEI and the hedge-accounting intent;
   - for funding: transfer-pricing evidence;
   - AI Act provenance for every proposal.
3. **The Regulatory Reporting agent becomes a reconciliation agent.**
   - It reconciles bank-delegated reports.
   - It drafts self-reports only for third-country-bank, ETD and non-exempt intragroup trades, under the entity LEI.
   - It never submits.
4. **The FX agent proposes exposure-linked FX trades only.** A draft IFRS 9 designation is approved before execution.
5. **Blocking rules:**
   - lapsed LEI;
   - missing prior designation;
   - forecast accuracy below threshold for cash flow hedges;
   - funding rate outside the arm's-length range;
   - failed agent evaluation (blocks promotion);
   - approver without AI literacy training.
6. **Restricted routing and identity:**
   - covenant breaches go only to the Disclosure Committee;
   - NIS2 deadlines escalate to the CISO;
   - user identities are pseudonymised in immutable evidence, with the mapping held in SQL and crypto-shredded at end of retention.
7. **Evidence retention:**
   - version-level WORM until the later of BFL (seven years after the calendar year) and EMIR (five years after termination), with legal hold;
   - copies stay in Sweden, so the DR evidence copy goes to Sweden South. This narrows the ADR 0004 option.

## Consequences

- The agents get somewhat less autonomous. Some proposals now abstain or are blocked, which is intended and shown in demo scenarios CMP-01..12.
- New Gold data products are needed: LEI register, scope classification, designations, accuracy evidence and transfer-pricing benchmarks.
- No deployed component needs redeploying. The immutable archive and the agents are not deployed yet.
- Legal, Tax, Group Accounting, the DPO and Model Risk must sign off the thresholds and classifications before Pilot.
