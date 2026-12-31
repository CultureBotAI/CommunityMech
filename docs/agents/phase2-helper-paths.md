# Running the Phase 2 checkpoint helpers

Run these tools from the checkout root. They use the caller’s `PATH` for Git,
just, uv and other commands. Put the intended tools there before running a
canary. Scripts that invoke the project's interpreter directly use
`.venv/bin/python` in that checkout.

| Setting | Meaning |
|---|---|
| `PYSTOW_HOME` | Local data root containing `oaklib/`. The default is the caller's `.data` directory under their home. Supply an absolute path for a different cache. |
| `CLAW_SRC` | The `src` directory of the reviewed culturebotai-claw checkout. The default is `../../culturebotai-claw/src` relative to this repository. The history helpers check the revision of that same checkout. |
| `COMMUNITYMECH_CROSSWALK` | Existing compressed NCBI-to-GTDB mapping for the code006 reproduction. Its original SHA-256 is required before and after use. |
| `COMMUNITYMECH_M5_HOST` | SSH alias for the approved execution host. Required for checkpoint planning, snapshotting, transfer and the Switchgrass metadata query. |
| `COMMUNITYMECH_M5_CHECKOUT` | Absolute checkout path on the execution host. Required for checkpoint planning, snapshotting, transfer and the Switchgrass metadata query. For BR1, Terrabacter and code006 evidence exports, set this to the original execution root when it differs from the current checkout. |
| `--expected-root` | Independently reviewed absolute target checkout for `adopt_supplement_schema_pin_20261115.py`. The original branch, cleanliness and source revision checks also apply. |

Use the same host and checkout from planning through snapshotting, metadata
selection, preparation and transfer. The snapshot binds both values to the plan
digest. If either changes, create a new plan and snapshot. Older snapshots
without this binding remain verifiable and cannot be used for a new transfer.

Keep operational values in the private execution environment. Use only a
machine role and repository-relative names in published notes.
Changing a helper does not renew a historical execution receipt.
