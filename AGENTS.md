A generated deck alone cannot establish SRAM timing. For sign-off, inspect waveforms at the far end and check data retention.

Before tuning drivers or yield, establish read, write, hold, sense and recovery margins. Trace TIME_CONTROL from clock and selects through replicas, enables, precharge and sense isolation. Say which waveform checks ran.
Keep topology separate from sizing and timing policy. Derive loads from physical routes. Treat equivalent cells as approximations.
Start layout with the bitcell, then read and write periphery, decoder and wordline drivers, and finally control. Favor a square controller beside the decoder and periphery. Size replica paths for worst-case delay. Inspect the layout PNG for routing and placement after physical changes.

Resolve ambiguity before coding. Wait for the user's decision on any critical change to the plan. Maintain the plan after changes in the project.

Before a task is done, do the following checks:

1. Write plainly, with conclusions first. Update the plan and changelog. Commit and push to `main`.
2. Inventory: list every doc, rule, and skill file, its byte size, and classify eachclaim into:

- Restates code or types (delete)
- Mechanically enforceable (convert into a linter, compiler check, typed API, or test, then delete the prose)
- Irreducible judgment call (candidate to keep, only if concise)

3. Prune and enforce: move enforceable rules into CI/lints/tests first, deletethe dead prose, and shrink root instructions to only what automatedchecks cannot catch.
