# IntentGuard 2.0.0-alpha.1 — By DAVYLAB
Portable intent-preservation and acceptance skill. No third-party API, network calls, or paid dependencies. Python 3.9+; image dimension checks support PNG, JPEG, and GIF headers (not full decoding); other formats require another verifier. Actual visual/semantic acceptance is a separate inspection, not computed by the script.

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

This preview adds 26 automated regression tests to the original 18. It verifies evidence consistency, not reviewer identity or semantic truth. No vision API is automatically called; separate review is required, and cross-artifact review freshness is not yet enforced. The repair plan is advisory, not an autonomous generator. Live Chat/Work and global native installation remain unverified. No paid dependencies are added.

## Install/use
- ChatGPT personal account: merge GLOBAL-INSTRUCTIONS.txt into Settings → Personalization → Custom Instructions, preserving existing instructions. Enable customization. This is behavioral guidance, not a guarantee of tool enforcement. For complex tasks attach SKILL.md and relevant references, explicitly ask to use IntentGuard; attach the archive if supported.
- Native Skills, when your account is eligible: upload the archive using the supported Skills interface. Automatic selection is product-dependent. Do not assume Chat and Work share installation.
- Codex/compatible agent: put the intentguard folder in the supported skills directory; invoke by name and adapt to that product's instructions. No global installation has been performed by this package.
- Validator: python scripts/validate.py --contract examples/contract.json --manifest /path/to/manifest.json --output-dir /path/to/output ; exit 0 PASS, 1 FAIL, 2 UNVERIFIED or invalid inputs. Supply actual rendered files and review manifest; examples are templates only.
- Tests: python -m unittest discover -s tests -v from the skill folder.

Official setup references: https://help.openai.com/en/articles/20001066-skills-in-chatgpt and https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions . Live Chat/Work acceptance and native install remain unverified.

## License and customization
MIT — Copyright (c) 2026 DAVYLAB. The DAVYLAB signature and WeChat defaults in the skill/global instructions are example preferences; replace or omit them for your own deployment. The validator does not enforce a brand unless the task contract requires a corresponding review.
