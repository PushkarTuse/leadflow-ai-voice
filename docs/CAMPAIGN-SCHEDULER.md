# Priority campaign scheduler

`dialer/campaign.py` prepares the ranked queue and owns the SQLite ledger. `campaign_worker.py` runs the existing LiveKit and SIP transport after approval. A cold restart leaves any open attempt unresolved until a carrier or LiveKit record establishes the outcome. The SQLite file and the shared pilot lock must stay on one machine and at stable paths.

## Sample dashboard

Synthetic dry-run example from `test_five_unanswered_then_five_substantive_calls`.

| Prepared | Attempts | Answered | Automated | Human | Substantive | Interested | Callbacks | Stop reason |
|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 20 | 10 | 5 | 0 | 5 | 5 | 1 | 0 | Conversation target reached |

The dashboard command prints JSON with the ranked pool, each attempt, verified charges, reserved amounts and skipped-lead reasons. Two recipient turns and a relevant sales topic are the default for the next local draft. A greeting, unanswered call or voicemail earns no progress.

## Local preparation and review

1. Run `python campaign.py --db campaign.local.sqlite3 --id CAMPAIGN prepare --rankings rankings.csv --plan plan.local.json --evidence recipients.local.json`. Omit the evidence file to stage a review-only queue.
2. The ranking importer expects `rank,id,name,industry,observation,url,checked_on,hook,solution`. The reviewed evidence file is keyed by lead ID. Each entry holds `phone`, `brief_verified`, `hours`, the existing agent-compatible `context`, and `authorization`. Hours use weekday keys `0` through `6` starting Monday, with local start/end pairs. Authorization holds `phone,scope,route,evidence_ref,identity_ref,dnc_check_ref,verified_at,expires_at`. Use the exact scope `automated promotional voice` and offset-aware timestamps. Stage a new campaign ID after changing the approved pool or limits.
3. The plan holds `date,start,end,max_seconds,cooldown_seconds,target,min_user_turns,require_sales_topic,attempt_limit,route,trunk_id,caller_id,carrier_address,agent_version,project_console_id,reserve_usd,reserve_inr,daily_usd,daily_inr`. USD units are microdollars and INR units are paise. Set the reserves to cover the chosen maximum duration and keep the attempt and spend ceilings explicit.
4. Run `python campaign.py --db campaign.local.sqlite3 --id CAMPAIGN summary` and review its fingerprint. Keep phone numbers, approvals, snapshots, transcripts, keys and SQLite outside version control.

## Go or no-go

- Confirm the ready pool has at least 20 distinct, reviewed destinations with current authorization, business hours and DNC evidence.
- Verify the carrier has approved the exact promotional caller ID and trunk. Match the LiveKit release and console project. Keep the shared emergency stop available.
- Confirm the plan, date, calling window, fingerprint and available balances. The approval file binds these through `enabled,fingerprint,route_ref,carrier_approval_ref,owner_approval_ref,trunk_id,caller_id,carrier_address,agent_version,approved_at,expires_at,balance_checked_at,balance_ref,funds`. Funds use the same units as the plan.
- Arrange supervision for billing reconciliation and for classifying human versus automated answers. After the separate final approval, `run --approval approval.local.json --pilot-db pilot.local.sqlite3 --livekit-cli PATH` starts the serial worker. No Windows trigger is registered by this command.
- Use `record ATTEMPT_ID outcome.local.json` on the same campaign database. The file contains `result` with `outcome,outcome_ref,billing_ref,user_turns,sales_topic,interested,callback_ref,opt_out` and any independently observed `session_url,sip_call_id,transcript_url,recording_url`. Include `actual_usd` and `actual_inr` only when supported by provider evidence. The worker retains unverified reserves, waits for reconciliation and reads a fresh balance snapshot. Replace the snapshot file atomically. The last permitted balance check age is five minutes. A timed-out SIP request can establish no answer, but the carrier can still charge a fee. An unresolved SIP request blocks further dispatch until verified.
