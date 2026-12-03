# IntentGuard v2 roadmap

| Phase | Scope | Release gate |
|---|---|---|
| P0 evidence-bound QA | Freeze original contract, independent-review packets, artifact/source binding, targeted repair plan, historical failure regression library | v1 and new regression tests pass in CI; verify remote code and limitations |
| P1 series integrity | Series snapshot hash, cross-artifact review binding, stricter source coverage, real image decode integrations | Tests with changed neighboring images, omitted paragraphs, and corrupted real artifacts |
| P2 reviewer integration | Independent multimodal review adapter, provider-agnostic, optional human reviewer | Real visual evaluation on labeled image sets, record false passes and false failures |
| P3 repair orchestration | Authorized execution adapters, durable checkpoints and bounded retries | Real repair of a failed artifact without modifying other approved files |
| P4 platform acceptance | Chat and Work end-to-end nine-image and article-order acceptance; deployment instructions | Actual separate outputs and recorded tests in each environment |

No phase is considered released merely because this roadmap exists. Current v2 P0 preview requires caller-controlled artifacts and separate reviewer evidence; actual Chat/Work acceptance and global installation remain unverified. No additional paid API is required by P0.
