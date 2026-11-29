# Callback handling and CRM

**VERIFIED:** `request_founder_callback` collects a response and confirmation, with interest, reason, questions, business context and preferred IST time. The same request is idempotent. Session final outcome can contain a confirmed callback or opt-out. The latter wins and removes callback permission.

LiveKit session event logs and session reports are the primary records. Match the hashed room, LiveKit job/session identifier, SIP call ID and lead in the local SQLite row. Operators can review the transcript/outcome in LiveKit. `pilot.py reconcile` is a manual trusted-outcome import keyed by session ID, destination and designated founder. It inserts one confirmed callback or creates DNC and cancels queued callbacks. Protect any downloaded report and delete it according to the project policy.

**UNKNOWN:** Cross-session ordering when an operator delays reconciliation, audited actual retention settings and integrated CRM writeback. Founder worklist assignment and writing outcome to the prospect workbook are local/manual. The source import and top-20 spreadsheet are upstream data workspaces. No cloud CRM auto-enrolment was found.
