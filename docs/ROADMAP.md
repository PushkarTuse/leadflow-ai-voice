# Limitations and roadmap

- **VERIFIED:** The enrolled dated batch is tied to one local Windows machine and an interactive login. Task Scheduler can launch independently of ChatGPT. Sleep, disconnect, power changes or loss of login affect availability.
- **VERIFIED:** Status was scheduled and armed at audit time. This says nothing about later provider results, connect rates or actual spend.
- **INFERRED:** SQLite one-row concurrency is correct for the pilot. Scaling requires shared lease/queue, carrier admission control, exactly-once negotiation across outages and an externally managed stop flag.
- **VERIFIED:** Callback and CRM reconciliation are manual. Downloaded billable receipts remain in provider dashboards. Add read-only CDR reconciliation and idempotent callback event import before building automatic follow-up.
- **UNKNOWN:** True cloud overrides, long-call observed cost, speech quality after the deployed changes, take-home provider quote, number retention, and small-volume 140 contracts.
- **INFERRED:** Next technical phases are provider adapter and route policy, hosted worker with approved timezones and encrypted storage, metering reconciliation, then measured language/timing comparison and explicit volume gating. Preserve current working audio stack until route validation is complete.
