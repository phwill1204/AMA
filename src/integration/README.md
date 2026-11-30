# Integration

Placeholder for the integration and execution boundary. Nothing is deployed yet.

Planned components (target resource group `rg-treasury-integration-pov-swc`):

- **Agent-tool API Management gateway**: read-only tools the agents may call.
- **Execution API Management gateway**: separate gateway used only by the control plane.
- **Execution adapters**: narrow, allowlisted interfaces to the TMS, bank APIs, SWIFT and trade repositories. For the PoV these are simulated.

See [architecture §2 and §7](../../docs/architecture/treasury-agent-azure-architecture.md).
