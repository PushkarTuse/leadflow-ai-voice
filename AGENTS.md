# LeadFlow AI Voice engineering handoff

LeadFlow AI sells web, software and automation services. Priya is its outbound voice agent. The scope of this repository is agent code, the caller, reproducible configuration and operating knowledge. Start with [the handoff](docs/00-START-HERE.md).

## Evidence labels

- **VERIFIED** means local code, an authenticated account, a command result or an official source was inspected.
- **REPORTED** means historical call testimony or owner-reported carrier/recipient permission.
- **INFERRED** means a modeled result, architectural deduction or recommendation.
- **UNKNOWN** means account-level evidence, a quote or an end-to-end measurement is unavailable.

## Sources of truth

| Concern | Source of truth |
|---|---|
| Reproducible code and synthetic examples | This private GitHub repository |
| Currently executable Windows caller | Local `vobiz-livekit-test` tree and its venv |
| Campaign, approvals, exclusions and attempt ledger | Local JSON and SQLite, restricted to the operator |
| Wake behavior, action and trigger | Windows Task Scheduler |
| Active agent release and runtime configuration | LiveKit Cloud agent status, deployment environment and session observability |
| Route provisioning, wallet, actual carrier settlement | Vobiz console and provider account records |
| Actual hosted inference usage | LiveKit billing and metrics |
| Qualification and draft business facts | Separate LeadFlow workspaces and reviewed workbook |

Treat runtime files, secrets, customer data, real audio and transcripts as operational material. Keep them out of Git even on a private branch. The generated greeting asset is synthetic. The copied code has no enrolled historical exception hash and the test number must be set locally when explicitly authorised. Copy configuration templates to ignored files. Check deployment identity and run local validation before any cloud mutation. Use [deployment procedures](docs/DEPLOYMENT-AND-ROLLBACK.md) and [incident recovery](docs/INCIDENT-RECOVERY.md).

For provider work, follow [the migration map](docs/SIP-PROVIDER-MIGRATION.md). Validate commercial permission through the actual carrier account and applicable route independently of a test connecting. Do not arm drafts, start a worker, place calls, move an active trunk or upload operational data as part of inspecting this repository. Any live action must be expressly in the current task scope.
