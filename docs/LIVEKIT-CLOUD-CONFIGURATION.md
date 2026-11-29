# LiveKit configuration

**VERIFIED, authenticated CLI readback on 30 November 2026 IST.**

| Parameter | Value and source | Dependency and migration |
|---|---|---|
| Project | `leadflowai-zt6ro8ch`, from local `livekit.toml` and configured CLI | Room/SIP API credentials and inference usage associated with project |
| Agent identity | `leadflow-test-india`, `CA_EouNkkBLXYfp` | Worker dispatch by name, preflight checks ID and version |
| Production | `eGVtoMyAaNAc`, Running, enabled, Mumbai `ap-south` at snapshot | Later runtime may sleep on Build. Recheck before rollout, pilot is pinned to version |
| Earlier release | `MkNeew43Tz6G`, prior verified deployment | Baseline before engagement and idle changes |
| Compute | 1 replica, min/max 1, requested 1 CPU and 1 GiB | No worker scaling/concurrency inference from these values |
| Runtime | Dockerfile base Python 3.13 on Debian, uv lock, nonroot `appuser` | Image caches generated opening and optional plugin resources |
| Packages | Local installed snapshot `livekit-agents 1.9.0`, `livekit-api 1.2.3`, ai-coustics plugin 0.3.6, noise-cancellation plugin 0.3.3 | **INFERRED** deployed installs follow `uv.lock`. Package versions not re-probed inside cloud container |
| Inference settings | `LEADFLOW_MODEL` default `google/gemini-3.8-live`; realtime text mode; separate TTS `LEADFLOW_TTS_MODEL` default `cartesia/sonic-3` | Local code & prior billing rows show Gemini realtime and Cartesia consumption. Provider swap belongs in session construction/voice adapter |
| Voice configuration | `LEADFLOW_VOICE` default `9626c31c-bec5-4cca-baa8-f8ba9e84c8bc`; `LEADFLOW_VOICE_SPEED` default `1.0`; prefix 32 | Local source defaults. **UNKNOWN** for uninspected cloud environment overrides. Existing wording is multilingual with unchanged configured voice identity |
| Credentials | `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` from local ignored env, project-scoped access | Never upload values. SIP credentials configured separately on trunk. Hosted Inference billed by LiveKit |
| Audio input | ai-coustics QUAIL VF S in room I/O | No standalone STT component in deployed source. Gemini handles realtime audio understanding and emits text for TTS |
| Turn handling | `user_away_timeout=20.0`, `min_interruption_duration=0.7`, `session_close_transcript_timeout=5.0` | SDK away detection requires both sides quiet, skips active tools and processing. Agent uses check-in and 5s response grace |
| Room and metadata | `leadflow-pilot-<slot hash>`, named dispatch, context JSON plus outbound flag/policy; SIP participant `authorized_test_phone` | Required to pair local slot, SIP leg and agent job. Heartbeat and job ID are room participant attributes |
| Tools | `set_language`, `set_speech_pace`, `request_founder_callback`, `record_do_not_call`, `finish_call` | Maintain structured outcomes when changing model provider |
| Observability | Audio, transcript, traces and logs enabled by source | Privacy and retention depend on account configuration. Actual usage and records stay in LiveKit; access via session dashboard |
| Billing | Build at snapshot, prior voice pipeline usage implies about $0.5003 of $2.50 allowance left on 30 November | Snapshot is inferred using observed metering, not a direct balance meter. When app starts later use own billing and reconcile ledger |

**VERIFIED** matched local entrypoint and contemporaneous deployment status. **INFERRED** that no further UI overrides exist. A matching release ID and local lock do not independently verify live speech quality, provider latency or cloud secret values, which were intentionally not exported. Tier quota and billing details are mutable. [LiveKit pricing](https://livekit.com/pricing) · [LiveKit observability](https://docs.livekit.io/agents/observability/)
