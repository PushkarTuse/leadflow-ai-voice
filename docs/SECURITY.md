# Security and data handling

**VERIFIED:** The backup used an allowlist of source, generated greeting, lock files and synthetic data. The scan covered actual credential values read locally, known campaign and team test destinations, common token signatures and text syntax. No live database, approval JSON, transcripts, customer workbook, call recordings or account secrets were committed. Caller ID here identifies business route configuration. The test wrappers use an explicit local authorised number and the archive keeps historical scoped hashes empty.

| Boundary | Risk and controls |
|---|---|
| Source tree → GitHub | Private visibility and matching remote ref verified. Keep secret templates blank and scan staged and historical Git data. Private visibility is not a secret manager |
| Operator data → queue | Local real approvals, DNC and balance reference precede claim. Exact local batch hash binds contents but is not a signature or protection from an administrator editing every input |
| Agent tools → real phone/CRM | Trusted local dialer authorizes destination. Agent only receives contextual facts and produces outcome callbacks. No automatic replay from LLM output |
| Telephone audio → provider | Audio and transcripts cross carrier and LiveKit; model processes realtime data. Limit access and retention and minimize customer content |
| Recovery → cloud | Room deletion scopes to deterministic claimed rooms. Local Windows user and LiveKit project credentials are capability boundaries |
| Billing snapshot → call admission | Conservative local bounds depend on timestamp and reserves. Billing can drift or lag. No auto-payment |

**INFERRED priorities:** Encrypt and limit OS access to SQLite, approvals, and copied logs. Move to a secrets vault and scoped credentials, signed approve-once manifests, API authorization, race-resistant cancel and access/audit retention policies before enlarging the operation. Dependency auditing was not run under the instruction to do lightweight static checks only. Rotate any credential that enters a remote history and follow approved cleanup.
