# Deployment and rollback

**VERIFIED:** The single existing Mumbai deployment is selected by local `agent/livekit.toml`. Docker uses the locked Python environment and generated opening. Deployment alone does not arm the Windows task. Current release and live processing behaviour are separate from the sanitized backup.

## For a future authorised release

1. Check the deployed agent ID, region, version, active rooms, schedule and stop state using read-only status.
2. From `agent/`, validate syntax, dependency lock and Docker context. Package only allowlisted agent source, config identifiers, dependencies and generated assets. Review exact files before upload.
3. Deploy the exact agent with `lk agent deploy --id CA_EouNkkBLXYfp` only after approval and an idle window. Maintain `livekit.toml` and credentials source. Verify new version Running/Sleeping in `ap-south`, then bind the local activation record to the verified version.
4. A status result confirms cloud deployment, not a quality/audibility result. Request external test authorisation separately. Read billing and route requirements before any call.
5. For rollback, use the agent’s available version controls in the dashboard or documented CLI support and restore the last verified configuration/commit. Build tier rollback entitlements may differ. Recheck ID and exact production release before enabling any newly reviewed batch.

[Deployment workflow](https://docs.livekit.io/deploy/agents/deployment/) · [LiveKit pricing](https://livekit.com/pricing)
