# V2 evidence-bound acceptance and repair (preview)

IntentGuard 2.0 is being built incrementally. This preview does not change the v1 API or claim system-level installation, autonomous tool control, or verified live model behavior.

## Workflow
1. Freeze the user's original contract **before** generation; keep the returned lock outside the output directory, under caller control. Do not recompute it merely to accept failed work. An authorized revision creates a new contract/lock and invalidates old review bindings.
2. Produce actual artifacts, one at a time in order when required. Manifest entries contain id, path, sha256, producer_id, producer_session, attempts. Use stable producer/session identifiers from the runtime if available. Never make up a second reviewer.
3. Prepare reviewer packets containing actual file hash, source excerpt and required checks. Give the reviewer the actual files separately. Do not ask the generating agent to certify its own work as independent. Use an independent human or genuinely separate reviewer session/agent, if available. If not, leave the checks unverified. Compare across the entire series for consistency. A reviewer must inspect the delivered sequence, not merely the order of metadata.
4. The separate reviewer supplies a JSON object with a reviews array, one record per (id, check). Record fields: id, check, observed_path, observed_sha256, source_sha256, contract_sha256, reviewer_id, review_session, method ("opened_actual_artifact"), status ("pass", "fail", "unverified"), and evidence (specific observation). A review cannot be reused for changed bytes, source, or contract. Do not provide fixture attestations for live outputs.
5. Run review and use its repair plan. Preserve listed hashes, fix only targeted items, reconcile delivery order without regenerating correct images, quarantine extras only with appropriate authorization, and restore protected artifacts from known approved copies. The calling agent executes repairs and increments attempts on actual generation attempts; after bounded retries report the blocker. Re-run the full acceptance pass and inspect the series again where cross-item evidence has changed. Do not auto-delete files.

## Commands

```bash
python scripts/review_v2.py freeze --contract task.json > lock.json
python scripts/review_v2.py prepare --contract task.json --lock lock.json --manifest manifest.json --output-dir outputs > reviewer-packets.json
# Separate reviewer opens actual artifacts and produces reviews.json.
python scripts/review_v2.py review --contract task.json --lock lock.json --manifest manifest.json --reviews reviews.json --output-dir outputs > acceptance.json
```

Exit codes: 0 PASS (or successful freeze/prepare), 1 FAIL, 2 UNVERIFIED/invalid input. Keep JSON documents outside outputs. On invalid lock or malformed inputs, resolve them before attempting delivery. A lock is a caller-controlled checksum, not a signed timestamp or authorization mechanism. Reviewer IDs are self-reported unless the calling environment verifies them. A separate identity is required by this gate but not proven by it. The validator cannot establish semantic truth from attestations alone, cannot independently call a vision model, and cannot guarantee that ChatGPT will invoke this protocol. PNG checks cover CRC and bounded non-interlaced compressed scanlines; image_decode must still be independently attested for every image. JPEG/GIF checks are header-only in the legacy gate. For P1 full decoding, install optional local Pillow and see [P1 series protocol](p1-series-protocol.md). No paid services or runtime network calls.

## Review rubric

- independent_image: one distinct intended deliverable per actual file; if a multi-panel comic was explicitly requested, panels within that comic are allowed, but separate required outputs cannot be merged into a contact sheet.
- image_decode: open and inspect the actual rendering, not its thumbnail, filename or header.
- source_fidelity: compare the depicted meaning and text against the supplied excerpt and original request, not the generation prompt.
- source_order: verify actual displayed sequence and source correspondence, not filenames alone.
- text_accuracy: compare all required text verbatim when requested, including punctuation.
- style_consistency: compare actual artifacts as a series; style, brand and recurring subjects only when required.

Report observations, not generic "OK"; a missing inspection remains unverified. Cross-item style/coverage reviews must be refreshed when relevant items change even if individual bytes stay the same. The legacy engine binds reviews per file. P1 series contracts add series-wide freshness checks, as documented in [P1 series protocol](p1-series-protocol.md).
