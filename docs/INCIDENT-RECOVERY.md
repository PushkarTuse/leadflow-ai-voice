# Incident recovery

| Symptom | Action and evidence |
|---|---|
| Task never launched | Inspect Windows next/last result, time zone, interactive logon, wake timers, AC and network. Read worker log and SQLite. Expired slots do not become catch-up jobs |
| Missing agent heartbeat | Confirm named release, worker region and room attributes. Inspect cloud logs. Treat call as setup failure rather than dialing a cold worker |
| Rejected SIP or route | Record service error, carrier code, trunk, timestamp and caller ID. Vobiz CDR/console is authoritative for provision and fees. Preserve exact evidence and acquire an approved correction |
| A dial was submitted but answer result is missing | Treat as potentially called. Inspect room, carrier CDR and SQLite. Do not requeue blindly. Cleanup can block later calls if unresolved |
| Accidental launch or unsafe behaviour | Authorised operator invokes persisted stop, reads status and confirms room removal. Disable task if future starts must be prevented |
| Silence/prolonged processing | Inspect audio state, VAD, model/TTS latency, heartbeat and final outcome. Verify whether provider quota was hit and whether the call was actually billed |
| Budget depleted | Compare SQLite reservations against LiveKit inference and Vobiz settled usage. Current worker skips slots whose reserved admission cost does not fit. No automatic top-up |
| Founder callback missing | Locate the final agent outcome and verify consent/time. Reconcile using a trusted local file with the correct target and session |

**VERIFIED mechanisms:** One local mutex and the SQLite in-flight index, persistent claims, no automatic retries, bounded ring wait, watchdog and conservative cleanup. **UNKNOWN:** Full failure recovery after OS shutdown and cloud account changes has not been exercised in this audit.
