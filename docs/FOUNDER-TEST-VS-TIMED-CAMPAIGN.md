# Historical handset tests and timed dispatch

**VERIFIED** from redacted local metadata. The 28 November `call-2026-11-28.json` has `answered_and_agent_dispatched`. The successful 29 November listening retry contains `answered`, room, participant and dial/answer timestamps. **REPORTED:** Team members answered the completed test calls and the retry was used to assess founder callback behaviour. The precise timestamp order in the older release should be taken from its archived logs, as the local caller has since changed.

| Path | Launch to handset | Exit and persistence |
|---|---|---|
| Founder/cofounder scheduled test | Old local trigger → `scheduled_call.py` → exact historical date/window and exclusive log → `make_test_call.make_call` → LiveKit room/dispatch and SIP participant → Vobiz gateway → handset | One ordinal attempt. Historical one-shot record stores answer/dispatch result |
| Founder listening retry | Explicit authorised number and phrase → `listening_test.py` → `make_call` with authorized handset → room, agent dispatch, answer wait and greeting → test handset | One-shot result JSON and separate LiveKit session observation |
| Business pilot | Windows launches `pilot.py timed run` → exact batch approval and budget snapshot → `LiveKitTransport.warm` → heartbeat → `dial` → wait for stop/disconnect → cleanup → reserve reconciliation | Dated SQLite queue, errors, IDs, cooldown and explicit skip reasons. No automatic retry. Five target slots and one current reserve financially viable on last observed balance |

The SIP trunk replaces the carrier leg. The named worker, agent identity, contextual metadata, voice policy and founder tools remain the same for a compatible BYOC carrier. Successful connection from the old caller is transport evidence only.
