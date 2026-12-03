# P1 — series integrity, full source coverage and real image decoding

## Use the P1 gate
Add a `series` object before freezing the contract for ordered and multi-output series. Legacy contracts without it remain supported, but `series_enabled: false` means no P1 series acceptance occurred. Use the original source text, not a rewritten summary, and preserve the caller-controlled lock. P1 checks coverage of the supplied text; the caller/reviewer must compare it with the actual original.

### Contract policy
- `source_coverage: "full"` (default for ordered source): body spans must exactly partition all source characters, including whitespace, with no gaps or overlaps. Map whitespace to a neighboring span.
- `source_coverage: "selected"`: only with actual authorization, record every excluded span as `{"span":[start,end],"reason":"..."}`. The union of mapped and excluded intervals must partition the entire source. No silent omission.
- `source_coverage: "none"` only for non-ordered tasks. The original P0 ordered source-span rules still apply.
- A requested extra cover or closing page has `role: "cover"` or `"closing"` plus `role_reason`, no source span, and must be first/last respectively. It counts toward the total, is reviewed for front-matter fidelity, and does not reduce required source coverage. Body is the default role.
- `visual_consistency: "required"` by default for multiple images. Only use `"not_applicable"` with a clear `visual_exception_reason` where user intent is unrelated imagery. Use `checks` for additional whole-series checks (e.g. character_consistency, brand_consistency). Explicit item-level cross-checks are still mandatory at series level.
- `decode: "required"` is default; optional is a deliberate disclosed policy choice, not a way to waive a failed decode. A missing/limited decoder is unverified under required mode, even if a reviewer claims the image opens.

See [example contract](../examples/contract.series.json).

## Execute and review
Use the same freeze/prepare/review commands in [v2 protocol](v2-review-protocol.md). P1 preparation includes the whole-series packet, with a hash of the locked contract, complete source, actual file bytes, ordered manifest IDs, recorded producer information, and unexpected file inventory. Provide the reviewer the actual outputs as separate files. The reviewer must independently inspect all items in the actual delivery order.

Per-item `source_order`, `source_coverage`, `style_consistency`, `character_consistency`, `brand_consistency`, `visual_continuity`, and `series_visual_consistency` reviews must include the packet's `series_sha256`, and must not use the identity or session of **any** series producer. Other per-item reviews remain byte-bound and can survive a change elsewhere.

In the same reviews JSON, add a `series_reviews` array, one record per required whole-series check:
```json
{"check":"source_order","contract_sha256":"<packet>","source_sha256":"<packet>","series_sha256":"<packet>","observed_ids":["01","02","03"],"reviewer_id":"<actual independent reviewer>","review_session":"<actual separate session>","method":"opened_actual_series","status":"unverified","evidence":"Inspect the actual sequence first.","affected_ids":[]}
```
For a failure, supply actual affected IDs if known. A failure with no localization requires inspection of the full series. Do not invent IDs or evidence. Series checks include source_order and source_coverage for ordered work, plus visual consistency for multiple related images. Coverage checks require review of the semantic content in each mapped span, not just matching character offsets. Compare actual identity, style, text, and branding when specified.

## Local full decoding
```bash
python -m pip install -r requirements-vision.txt
python -m unittest discover -s tests -v
```
Pillow is optional for installation; with a required P1 decoder policy its absence is UNVERIFIED. PNG, JPEG and GIF are opened, verified and all frames loaded under file-size/pixel/frame limits. Corrupt files FAIL. Resource limits, unavailable decoder or unsafe truncated-image mode return UNVERIFIED. This is not recognition of collages, visual quality or meaning. The engine does not automatically call an external model. The core runtime has no network calls.

## Repair semantics
After any change, create a new packet from actual files. The original lock remains unless the user authorizes a revision. Whole-series evidence and cross-item reviews become stale when a file or delivery metadata changes. The plan separates:
- preserve: individually accepted bytes; not a claim of overall series PASS;
- retain_for_review: existing bytes requiring evidence refresh/reconciliation, not regeneration;
- repair: targeted item actions according to objective/per-item defects;
- series_review_targets: ordered IDs for inspecting whole-series issues, advisory only; do not blindly regenerate them.
Re-review the complete series as appropriate. No deletion, generation or repair is performed by this script. A series with FAIL or UNVERIFIED status is not fully accepted.

Reviewer identities and evidence are caller-supplied attestations, not authenticated proof. No live Chat or Work evaluation is claimed. Tests use real decoded image fixtures and synthetic attestations; P2 must evaluate actual visual/semantic reviewer accuracy.
