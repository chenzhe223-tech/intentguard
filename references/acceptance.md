# Acceptance and regression protocol

| Category | Objective test | Required separate review |
|---|---|---|
| Multiple images | Count, unique path/hash, recognized image, actual dimensions | One independent composition per file, no contact sheet |
| Article sequence | Ordered IDs and ascending non-overlapping spans | Actual image meaning matches each span; coverage; no narrative jumps |
| Exact copy | Required text in contract | Inspect rendered typography and spelling, not the prompt |
| Revision | SHA-256 unchanged for protected files | Check changed item and cross-series consistency |
| Research | Source list and links when requested | Verify cited claims against evidence, distinguish unknowns |
| Software | Real changes, commands and test outputs | Behavior and deployment verified if requested; no false claims |

Status: PASS means objective checks passed and all required review attestations present, not a guarantee of semantic correctness. FAIL means at least one contradiction or missing required artifact. UNVERIFIED means no evidence for a required review. Do not label unverified as passed. Use actual tool output; keep failed files outside final output folder. Report known gaps. Test representative task prompts in Chat and Work separately before asserting platform-wide effectiveness. Tests shipped here are software regression tests on fixtures, not live model evaluations.
