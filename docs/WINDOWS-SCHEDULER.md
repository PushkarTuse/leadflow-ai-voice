# Windows scheduler and SQLite

**VERIFIED, read-only audit on 30 November 2026.** The existing task `LeadFlow Pilot 2026-11-30` was Ready. Trigger was 12:58 IST on that date, followed by five SQLite target times at 13:00, 13:30, 14:00, 14:30 and 15:00 IST. Five rows were scheduled, the exact batch was armed and emergency stop was off. This is a point-in-time observation before planned execution.

| Windows field | Observed configuration |
|---|---|
| Executable | `D:\freelance_personal\vobiz-livekit-test\.venv\Scripts\python.exe` |
| Working directory | `D:\freelance_personal\vobiz-livekit-test` |
| Action arguments | `pilot.py timed run --batch <local dated draft> --approval <local activation JSON> --livekit-cli <local lk.exe>`, absolute local paths in task |
| Timezone/trigger | One-time local IST, 30 November at 12:58, system zone India Standard Time |
| User context | Interactive signed-in task principal, limited privileges. Lock screen can remain. Signing out stops availability |
| Conditions | WakeToRun and network-required enabled. AC wake timers enabled by operator, DC wake timers disabled at last inspection |
| Duplicate/retry | IgnoreNew task instances, Windows restart count 0, no StartWhenAvailable catch-up. Python mutex and SQLite in-flight unique index |
| Pilot control | Worker waits for target and cooldown, rechecks stop/DNC/budget, records call and cleans room. No ChatGPT dependency |

## Local tables and constraints

| Table | Columns verified with PRAGMA |
|---|---|
| settings | id, stopped |
| queue | phone, day, context, max_cost_paise |
| attempts | phone, day, at, deadline, reserve_paise, result |
| dnc | phone |
| callbacks | session_id, phone, assignee, preferred_time, status |
| timed_pilot_slots | id, day, at, lead_id, phone, room, batch_hash, status, inr_paise, usd_micros, details |
| timed_pilot_armed | id, batch_hash |

Legacy queue/attempts implement a dry-run planner. Timed slots are keyed by time, local lead and phone constraints. The room name is derived from the slot ID. The batch hash covers ordered destinations and expanded contexts. The owner attestation binds the exact batch and release, while the activation file supplies route and budget data. The real row data and approval files remain local.

During launch, `run` refuses missing approval, inactive exact hash or stop enabled. A claim consumes one slot before calling. The worker records actual requested dial time, answer, session identifiers, estimated budget allocation and failure reason. After a call, the next date-specific target is the later of its planned time and previous attempt end plus three minutes. Pending targets are skipped with a written reason if safety, approved window or budget prevents launch. On crash, recover conservatively cleans the known room. If cleanup cannot be verified, the unique constraint and worker protect later calls.

The production pilot uses the available-balance snapshot minus its own budget reserves. Reservations are not actual charges. Concurrent external account usage and long calls can change actual remaining credit. Use both billing portals and unique room/SIP IDs to reconcile.

**Emergency stop command for an expressly authorised operator, from the dialer directory:** `./.venv/Scripts/python.exe pilot.py timed stop`. It persists in SQLite and prevents new calls. If the release is under operator control and active call stop is necessary, polling detects the switch and removes the active room. Disabling one Windows task prevents new launches but cannot substitute for the active worker’s stop flag. Audit performed neither action.
