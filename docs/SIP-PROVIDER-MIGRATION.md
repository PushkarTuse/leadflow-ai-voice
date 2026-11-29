# SIP provider migration

**INFERRED recommendation.** Use a separately provisioned, authorised 140 BYOC route from the strongest verified quote. Compare Plivo with the incumbent Vobiz first. Do not transfer a historical trial exception. Do not change a live scheduler or trunk mid-campaign.

| Layer | Exact upcoming change | Reuse |
|---|---|---|
| Carrier account | Register Principal Entity and required route documents, provision originating CLI and DND/consent workflow, obtain destination policy and pricing | Business review and consent records where still applicable |
| LiveKit cloud SIP | Add a new outbound trunk with carrier address/transport, authenticated secret or approved IP ACL, assigned caller-ID, region/media anchoring and codec/RTT agreement | Current Cloud project, agent dispatch and room handling for compatible BYOC |
| `dialer/pilot_timed.py` | Configure route validation in `validate_approval` for an approved carrier address. The current suffix check is Vobiz-specific, as are the dated trial constants. `LiveKitTransport.verify_route` continues exact trunk/address/number verification | `load_batch`, hashing, SQLite stop/DNC/claim/cleanup, cooldown, heartbeat, reporting |
| Activation and budget files | Replace trunk ID, address, caller ID, carrier approval evidence and actual rates/pulse. Review or remove dated exception logic for normal route. Update physical launch path only if necessary | One Windows scheduler trigger, unchanged sequential worker contract |
| Test helpers | Replace hard-coded SIP ID in `make_test_call.py` and route-only values in `warm_probe.py` if needed. Require an independently approved test only when expressly authorised | Agent dispatch and test report shape |
| End-call and billing | Map carrier CDR IDs, close/retry rules and billing rounding. Adjust local reserve calculations and refund/no-answer cleanup only after provider settlement evidence | Local session/room identifiers and SQLite bookkeeping |
| Agent source and contexts | No carrier-specific change expected when a normal LiveKit SIP participant uses the expected identity. Retain answer gating and hang-up semantics | Priya, multilingual policy, context JSON, Gemini and Cartesia, callback and opt-out |

For an API-only carrier whose hosted product cannot hand off standard SIP, add a media adapter to bridge provider PCM, control and disconnect states to LiveKit. Place the billing, authentication and hang-up implementation in that adapter. A managed AI platform like Bolna can abstract the media path, but requires reimplementing the LiveKit-specific agent and callback tools to retain equivalent behaviour.

## Gated migration procedure

1. Obtain written route/AI-use approval, actual quote, KYC requirements, CLI and DND process. Determine callback DID separately because promotional origination may be outbound-only.
2. Store new auth in secret storage. Create and inspect trunk in an approved staging environment, checking CLI, region and format. Use no live dialing during planning.
3. Validate normal calls, cancellation, 4xx carrier reject, busy, no answer, ring timeout, disconnect and SIP cleanup with authorised tests after explicit approval. Compare both CDRs, recordings where consented, time to first audio and actual cost.
4. Bind a new date/batch to the approved trunk and release. Preserve stop enabled until review. Promote after healthy test, confirm real task trigger and observe first accepted pilot.
5. Roll back by stopping new slots and restoring the previously approved trunk only where authorisation still applies. Preserve actual outcomes and never replay uncertain calls.

[LiveKit outbound calls](https://docs.livekit.io/telephony/making-calls/outbound/) · [SIP API](https://docs.livekit.io/reference/telephony/sip-api/)
