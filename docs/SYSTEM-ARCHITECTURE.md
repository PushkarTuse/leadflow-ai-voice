# System architecture

**VERIFIED** unless a box or note is identified as proposed or inferred. Match each observation to its source in the [configuration inventory](LIVEKIT-CLOUD-CONFIGURATION.md) and [code map](COMPLETE-CODE-MAP.md).

## Component architecture

```mermaid
flowchart LR
  L[LeadFlow research and qualification] --> W[Reviewed local workbook]
  W -->|manual selection and context authoring| J[Local JSON contexts and reviewed batch]
  T[Windows Task Scheduler] --> P[Local Python worker]
  J --> P
  P <--> S[(Local SQLite)]
  P -->|authenticated control APIs| K[LiveKit Mumbai rooms and SIP]
  K -->|agent dispatch| A[LiveKit Cloud agent]
  A --> G[Gemini Live realtime text mode]
  A --> C[Cartesia Sonic 3 TTS]
  K <--> V[Vobiz outbound SIP trunk]
  V <--> N[Recipient handset]
  A --> O[LiveKit session telemetry]
  V --> D[Vobiz CDR and wallet]
```

## Full outbound sequence

```mermaid
sequenceDiagram
  participant W as Windows
  participant P as Python worker
  participant D as SQLite
  participant L as LiveKit
  participant A as Priya
  participant V as Vobiz
  participant H as Handset
  W->>P: Launch once before the first slot
  P->>D: Validate armed hash, stop, DNC, budget
  P->>L: Verify release and trunk
  P->>D: Atomically claim slot and reserve spend
  P->>L: Create room and dispatch agent with context
  L->>A: Start named agent with metadata
  A-->>P: Presence and heartbeat
  P->>L: Create outbound SIP participant
  L->>V: INVITE with approved caller ID
  V->>H: Ring
  H-->>A: Answer and speak
  A-->>H: Greeting and generated speech
  H-->>L: Disconnect or agent closes room
  P->>L: Confirm disconnect and remove room
  P->>D: Record outcome, identifiers and estimates
  P->>P: Wait at least three minutes after attempt ends
```

## Conversation audio

```mermaid
flowchart LR
  RD[Recipient audio] --> PSTN[Vobiz PSTN and SIP]
  PSTN --> R[LiveKit room audio input]
  R --> NC[ai-coustics QUAIL]
  NC --> GM[Gemini Live realtime listening and text response]
  GM -->|text chunks| CT[Cartesia Sonic 3]
  CT --> OUT[LiveKit audio track]
  OUT --> PSTN
  CACHE[Generated opening WAV] --> OUT
```

**VERIFIED:** Production source selects `modalities=["text"]` in `inference.RealtimeModel` and supplies separate Cartesia TTS. There is no standalone STT plugin in this path. SDK/model events and transcripts populate observability; report quality depends on the supported realtime model, particularly during code-switching. TTS waits for a prefix to infer language and keeps one configured voice. See [voice behaviour](VOICE-AGENT-BEHAVIOR.md).

## Call state

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> scheduled: exact reviewed batch arm
  scheduled --> claimed: DNC, clock, stop and reserve checks
  scheduled --> skipped: stated stop, DNC, budget, unsafe cleanup or window
  claimed --> disconnected: connected and ended normally
  claimed --> sip_error: carrier or SIP API rejection
  claimed --> setup_failed: setup fails before outbound submission
  claimed --> cleanup_pending: room removal unconfirmed
  cleanup_pending --> interrupted_unknown: recovery confirms cleanup
```

SQLite also stores other terminal statuses, including stopped, unanswered/cutoff, unknown submission and heartbeat loss. A claimed or attempted slot is consumed, including a crash. Retry never follows automatically.

## Callback path

```mermaid
flowchart LR
  R[Recipient asks for a founder] --> A[Agent names founders and requests IST preference]
  A --> Q{Consent and slot confirmed?}
  Q -->|yes| C[Structured request in session state and logs]
  Q -->|no| P[Keep discussion pending]
  C --> O[Operator reconciles trusted session outcome]
  O --> D[(Local callbacks table)]
  D --> F[Founder follows up manually]
  X[Explicit opt-out] --> Y[Cancel request and record DNC on reconciliation]
```

## Scheduled lifecycle

```mermaid
flowchart LR
  JSON[Context and reviewed JSON] --> H[Hash exact ordered batch]
  H --> DB[(Stage disabled in SQLite)]
  DB --> G{Route, release, authorisation and budget pass?}
  G -->|yes| AR[Arm exact batch and enable one Windows task]
  G -->|no| DB
  AR --> W[Sequential wait, claim, dispatch and reconcile]
  W --> S[End of date or budget, stop, or carrier rejection]
```

## Existing provider dependencies

```mermaid
flowchart LR
  W[Timed workflow] --> K[LiveKit room and dispatch APIs]
  W --> Z[Vobiz route validation and wallet reserve]
  K --> V[Vobiz SIP / India provisioning]
  A[Voice agent] --> K
  A --> G[LiveKit-hosted Gemini and Cartesia adapters]
```

## Proposed provider-independent boundary

```mermaid
flowchart LR
  J[Queue, consent, DNC and budget] --> P[Route policy registry]
  P --> T[CarrierTransport contract]
  T --> S[LiveKit SIP BYOC adapter]
  T --> F[Future carrier audio-stream adapter]
  S --> A[LiveKit room and agent dispatch]
  F --> A
  A --> M[Replaceable STT/realtime/TTS adapters]
  T --> C[CDR and outcome normalizer]
```

**INFERRED:** Date, authorization and budget rules belong before dialing. SIP route changes should not change Priya’s policy or context shape. A carrier API or proprietary audio streaming route changes transport/media integration and can reuse the scheduling ledger. See [exact migration changes](SIP-PROVIDER-MIGRATION.md).

## State, cost and boundaries

The Python process performs control and owns local state. Voice inference runs remotely after agent dispatch. SIP call state and actual billed carrier charges live with the carrier. Rooms and agent activity can consume LiveKit usage before or after connected audio. A successful SIP answer verifies that transport worked for that call. Authorisation for a commercial purpose remains a route/consent concern. Deployment, local scheduler, credit, carrier and recipient can fail independently.
