# LeadFlow AI Voice

Private, sanitised source snapshot of the Mumbai voice agent and Windows outbound worker. Local production workspaces remain the operational source of truth.

Start with [the engineering handoff](docs/00-START-HERE.md). See also the [code map](docs/COMPLETE-CODE-MAP.md), [provider evidence](docs/TELEPHONY-PROVIDER-DEEP-DIVE.md), [price matrix](docs/PROVIDER-PRICING-MATRIX.md) and [migration procedure](docs/SIP-PROVIDER-MIGRATION.md).

- `agent/` contains the agent, dependency lock, deployment recipe and generated greeting.
- `dialer/` contains the scheduler, SQLite schema and test callers. Included contacts are synthetic fixtures.
- `config/env.example` lists runtime inputs without credentials.

The copied dialer retains its operational safeguards. The historical owner-attested exception hashes are intentionally blank. Restore reviewed approval material and campaign data through a private operational channel before enabling a live schedule.
