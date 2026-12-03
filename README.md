# IntentGuard 2.0.0-alpha.3 — By DAVYLAB
Portable intent-preservation and acceptance skill. No third-party API or paid dependencies. Python 3.9+; core validators are standard-library-only. P1 supports optional local Pillow decoding of PNG, JPEG and GIF (install with pip; network may be required for installation). Actual visual/semantic acceptance is a separate inspection, not computed by the script.

## V2 preview — evidence-bound review
The original v1 validator remains available. The new strict-mode pipeline freezes the contract, prepares independent reviewer packets, verifies review-to-artifact/source bindings, checks bounded PNG scanline integrity and produces a non-destructive targeted repair plan.

- [V2 protocol and CLI examples](references/v2-review-protocol.md)
- [Anonymized historical failure patterns](regressions/cases.json)
- [Roadmap and remaining gates](ROADMAP.md)

```bash
python scripts/review_v2.py freeze --contract task.json > lock.json
python scripts/review_v2.py prepare --contract task.json --lock lock.json --manifest manifest.json --output-dir outputs > reviewer-packets.json
# A separate reviewer opens real artifacts and records observations.
python scripts/review_v2.py review --contract task.json --lock lock.json --manifest manifest.json --reviews reviews.json --output-dir outputs
```

P1 adds exact source-coverage contracts, explicit cover/closing roles, a hash-bound whole-series review, stale cross-item evidence invalidation and bounded real image decoding. The series policy is required for ordered/series tasks under the current SKILL.md. Legacy contracts remain compatible and report series_enabled=false. It verifies evidence consistency, not reviewer identity or semantic truth. No vision API is automatically called; separate review is required. The P3 local adapter can apply an explicitly supplied candidate with a checkpoint; it is not an autonomous generator. Live Chat/Work and global native installation remain unverified. No paid dependencies are added.

- [P1 series protocol and examples](references/p1-series-protocol.md)
- [Example series contract](examples/contract.series.json)
- Optional full-image decoding: `python -m pip install -r requirements-vision.txt`.

## P2–P4 integration preview
- [P2 offline independent reviewer exchange and pixel triage](references/p2-reviewer-exchange.md)
- [P3 authorized local repair and checkpoint](references/p3-local-repair.md)
- [P4 platform deployment and live evidence exercise](references/p4-platform-acceptance.md)
- Build a portable package: `python scripts/package_skill.py --output dist/intentguard.zip`. CI publishes the package and a narrow synthetic pixel benchmark report as an artifact.

P2 external semantic reviewer evaluation is pending. P3 local replacement/recovery is implemented and tested on actual fixture files; autonomous image generation remains pending. P4 live Chat/Work evaluation and account-global installation are pending. The fixture gate must never be described as actual ChatGPT platform validation.

## Install/use
- ChatGPT personal account: merge GLOBAL-INSTRUCTIONS.txt into Settings → Personalization → Custom Instructions, preserving existing instructions. Enable customization. This is behavioral guidance, not a guarantee of tool enforcement. For complex tasks attach SKILL.md and relevant references, explicitly ask to use IntentGuard; attach the archive if supported.
- Native Skills, when your account is eligible: upload the archive using the supported Skills interface. Automatic selection is product-dependent. Do not assume Chat and Work share installation.
- Codex/compatible agent: put the intentguard folder in the supported skills directory; invoke by name and adapt to that product's instructions. No global installation has been performed by this package.
- Validator: python scripts/validate.py --contract examples/contract.json --manifest /path/to/manifest.json --output-dir /path/to/output ; exit 0 PASS, 1 FAIL, 2 UNVERIFIED or invalid inputs. Supply actual rendered files and review manifest; examples are templates only.
- Tests: python -m unittest discover -s tests -v from the skill folder.

Official setup references: https://help.openai.com/en/articles/20001066-skills-in-chatgpt and https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions . Live Chat/Work acceptance and native install remain unverified.

## License and customization
MIT — Copyright (c) 2026 DAVYLAB. The DAVYLAB signature and WeChat defaults in the skill/global instructions are example preferences; replace or omit them for your own deployment. The validator does not enforce a brand unless the task contract requires a corresponding review.
