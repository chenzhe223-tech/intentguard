# P3 — authorized local repair adapter (partial implementation)

The local adapter executes a real atomic replacement of one output with a candidate explicitly supplied by a caller. It does not invoke a generation tool or paid service. A separate generator/agent or human must produce the candidate; the adapter verifies its hash, format/dimensions, supported decoding, uniqueness and the latest repair plan. A protected output can only be restored from its exact approved hash. No blanket rewrite, shell command or deletion is performed.

```bash
python scripts/repair_local.py stage --contract task.json --lock lock.json --manifest manifest.json --reviews reviews.json --output-dir outputs --checkpoint repair-03 --item-id 03 --candidate /path/to/candidate.png --candidate-sha256 <actual-sha256> --producer-id <actual-id> --producer-session <actual-session>
python scripts/repair_local.py apply --contract task.json --lock lock.json --manifest manifest.json --output-dir outputs --checkpoint repair-03
```

Stage does not modify outputs. Apply uses a same-filesystem atomic replacement and durable checkpoint including the prior file backup and before/after manifest hashes. On a process interruption, re-run apply against the same checkpoint; it detects the candidate already installed and avoids reapplying/incrementing twice. On unexpected bytes/manifest changes, it blocks. Do not remove an apply lock after a crash until a human confirms no process is still using the checkpoint. Use a single writer for outputs and manifest; the per-checkpoint lock does not coordinate unrelated writers/checkpoints, and a power-loss/fsync guarantee is not claimed. Keep checkpoint, candidate, manifest and review files outside the output folder. Apply produces AWAITING_REVIEW, not PASS; re-export the current actual files and get new independent review evidence. The adapter increments local applied-candidate attempts; generator-side unsuccessful calls must be tracked by the caller too.

The test suite performs real replacement of one out of nine generated PNG fixtures and confirms the other eight hashes do not change. It tests interruption recovery, idempotence, candidate rejection and retry limits. General autonomous generation, platform tool execution and continuous agents are not provided by this adapter.
