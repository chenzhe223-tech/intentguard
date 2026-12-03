# P4 — Chat / Work deployment and real acceptance (pending live validation)

## Account routes
Check the current official documentation:
- [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)
- [ChatGPT custom instructions](https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions)
- [ChatGPT Work and Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)

As checked 2026-12-03, native ChatGPT Skills documentation lists eligible Business, Enterprise, Healthcare and Edu workspaces, subject to availability. Personal Plus native installation is not assumed. Chat and Work behavior/sync may differ. A skill zip is not itself a system-level install.

- Personal account: merge GLOBAL-INSTRUCTIONS.txt into existing Settings → Personalization → Custom Instructions (do not overwrite unrelated preferences). Save and re-open to check. Add the full SKILL.md and references to complex tasks or supported project instructions; explicitly invoke it.
- Eligible native Skills accounts: use the supported Skills UI to upload the packaged skill if offered. Verify installation and actual invocation in each surface separately.
- Work: attach the full skill package or relevant files to the task; verify the actual task follows them. Never assume Chat custom instructions are enforced in Work.
- Codex/compatible runtimes: install according to supported skill directory instructions and invoke by name; not proof of ChatGPT installation.

## Package
```bash
python scripts/package_skill.py --output dist/intentguard.zip
```
The archive has one intentguard/ folder with SKILL.md, scripts and references. The GitHub workflow publishes a build artifact; GitHub may require login for artifact download. No private data or account credentials are packaged.

## Live evidence exercise
Run the same published nine-image task in **separate Chat and Work sessions**, preferably fresh sessions after configuration. Do not use generated fixture images as live results.

```bash
python scripts/platform_acceptance.py prompt --mode chat
python scripts/platform_acceptance.py contract --mode chat > runs/chat/contract.json
python scripts/platform_acceptance.py prompt --mode work
python scripts/platform_acceptance.py contract --mode work > runs/work/contract.json
```
Create each run directory first; freeze its exact contract before generation. Each run must actually deliver 9 separate 3:4 PNGs numbered 01–09, preserve the original nine lines and order, and include the corresponding text verbatim. Keep original output order, the actual files, actual producer metadata, and independent item and series review records. A missing or extra output is not excused by a report. Put actual images in outputs/; keep JSON outside it. Preserve a local transcript/export or screenshot of the actual mode, invocation, and result as trace evidence. Do not publish personal session records or credentials to the public repository.

Per-mode directory: contract.json, lock.json, manifest.json, reviews.json, run.json, trace file, outputs/. run.json includes mode (chat/work), origin (live or fixture), actual distinct run_id and operator_id, activation (custom_instructions/native_skill/attached_skill/project_instructions/none), activation_evidence (specific observation), trace_path and trace_sha256. See [template](../examples/platform-run.template.json). Do not mark fixture results live. Use genuine independent review via P2 exchange. Provide actual traces for human confirmation.

```bash
python scripts/platform_acceptance.py evaluate --runs-dir runs
```
The gate recomputes acceptance on actual files and the fixed published contract; rejects missing/changed traces, wrong order, missing artifacts, reused output bytes or sessions, and absent activation. A successful fixture reports FIXTURE_ONLY. A live run with consistent evidence reports EVIDENCE_READY_FOR_HUMAN_CONFIRMATION, never automatic global installation success. Local code cannot authenticate actual ChatGPT sessions or settings. A human must confirm provenance, reviewer independence and actual activation. An explicitly attached skill proves at most per-task invocation, not account-global use.

### Release gate
P4 remains pending until actual separate Chat and Work live sessions are executed, independently reviewed, and their evidence confirmed. Also verify a fresh session without explicit attachment if claiming account-level activation. No live runs have been fabricated. The current repository provides the test harness, deployment documentation and package, not a claim that personal account settings were changed.
