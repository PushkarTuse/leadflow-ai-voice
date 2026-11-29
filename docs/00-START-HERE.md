# Start here

**VERIFIED — snapshot on 30 November 2026 IST.** The voice frontend lives in `D:\freelance_personal\leadflow-test`; the local outbound operations source is `D:\freelance_personal\vobiz-livekit-test`. They were standalone working directories. The code here is a sanitised snapshot, with the existing agent deployment and local caller preserved separately.

LeadFlow AI helps businesses with web development and automation. Priya has a personalized discovery conversation, identifies herself as an AI, honours opt-outs and can request a founder callback. The production architecture is LiveKit Cloud in Mumbai, realtime Gemini processing, Cartesia TTS and a Vobiz SIP/PSTN leg. Windows initiates calls, and SQLite records local scheduling state. See [architecture](SYSTEM-ARCHITECTURE.md) and [code map](COMPLETE-CODE-MAP.md).

## Route through the repository

| Need | Read |
|---|---|
| Source and historical test path | [Code map](COMPLETE-CODE-MAP.md), [founder test versus campaign](FOUNDER-TEST-VS-TIMED-CAMPAIGN.md) |
| Current cloud and SIP account evidence | [LiveKit](LIVEKIT-CLOUD-CONFIGURATION.md), [Vobiz](VOBIZ-SIP-CONFIGURATION.md) |
| Timing, control and outcomes | [Scheduler](WINDOWS-SCHEDULER.md), [callbacks and CRM](CALLBACK-AND-CRM.md) |
| Operations | [Deployment](DEPLOYMENT-AND-ROLLBACK.md), [incidents](INCIDENT-RECOVERY.md), [security](SECURITY.md) |
| Selecting a different carrier | [Provider investigation](TELEPHONY-PROVIDER-DEEP-DIVE.md), [pricing matrix](PROVIDER-PRICING-MATRIX.md), [onboarding](PROMOTIONAL-CALL-ONBOARDING.md), [migration](SIP-PROVIDER-MIGRATION.md) |
| Cost and product planning | [Inference](AI-INFERENCE-COMPARISON.md), [cost model](TOTAL-COST-MODEL.md), [limitations and roadmap](ROADMAP.md) |

## Recreate a local development environment

1. Create a dedicated checkout, restricted to authorised users. For the agent, run `uv sync --locked` from `agent/` on supported Python 3.13 and keep the existing asset folder. Build the image from that directory. For the local caller, use Python 3.11 or later with the checked-in requirements and the LiveKit CLI. The installed Windows caller uses its own virtual environment.
2. Copy [the environment template](../config/env.example) to a local ignored `.env.local` in each workspace as appropriate. Obtain authorised LiveKit credentials through the project settings. Configure the SIP credentials in LiveKit’s outbound trunk; obtain those secrets from the carrier.
3. Prefer `python -m py_compile` or AST checks while wiring. Do not run a live caller to validate setup. Included JSONs contain synthetic examples for reviewing validation and data shape.
4. For an authorised deployment, use the exact agent ID and account and follow the [release procedure](DEPLOYMENT-AND-ROLLBACK.md). For a dated live batch, obtain explicit owner approval, route and budget evidence and perform [the scheduler steps](WINDOWS-SCHEDULER.md). Local exception hashes and real approval material must come from reviewed operational records.

## Workspace evidence

| Workspace | VERIFIED local/ref state |
|---|---|
| `leadflow-test`, `vobiz-livekit-test` | Standalone folders without a Git root. Source copied into `agent/`, `dialer/` |
| `leadflow-ai` | `main`, `a22cc656ed6d9688074adebc2cab2b1118bcd49a`, matched origin main. Thirteen untracked local items included sales intelligence artifacts. Public origin separate |
| `leadflow-leads` | `feature-new-sources-aa`, `0620dd1c8485ad94366c5a0c9ed12ab52141a227`. Origin default main `52f8c49899dfcddc58d09e4bff92f9447163238d`. One untracked item |
| Voice backup | First private remote source commit `245f23aa682337c7c11047618694f156fff86deb` verified via ref readback |

**UNKNOWN from Git alone:** Current wallet and quotas, LiveKit secret values and runtime overrides, SIP credentials, operator authorisations, recent live outcomes, recordings, Windows logon/power/network and current queue state.
