# Installation and environment

The same self-contained folder works in Codex desktop, Codex CLI and Claude Code conversations. Installation copies the Skill; dependencies are prepared on first activation of that installation and shared across workspaces. No project launcher or custom installer is required.

## Install through conversation

Give the agent a GitHub Skill URL or a local folder, and ask it to install `skills/faq-generator`. Copy the entire folder including SKILL.md, defaults.json, requirements.txt, scripts/, references/ and assets/. No files outside it are required.

- Codex desktop/CLI: default to personal scope at `~/.agents/skills/faq-generator/`; use `<project>/.agents/skills/faq-generator/` when project scope is requested. Apply these destinations to both GitHub and local sources. For GitHub prefer the available `skill-installer`, passing an explicit `--dest` with the absolute expanded path to `~/.agents/skills` or `<project>/.agents/skills`. This is the parent skills directory, not the final `faq-generator` directory. Do not rely on the installer's default destination. For local sources copy the complete Skill into the same chosen location. Avoid duplicate same-name skills across active scopes and follow host discovery refresh instructions.
- Claude Code: use `.claude/skills/faq-generator/` for project scope or `~/.claude/skills/faq-generator/` when personal scope is requested.
- Without a host installer, fetch the requested GitHub revision with available download/git tools into a temporary directory and copy the complete Skill folder to the chosen scope. Exclude .git, .venv, caches, cases and credentials. Use existing authentication for private repositories.
- Inspect an existing destination before updating. Preserve its local `.venv`, unrelated files and user edits; report conflicts instead of silently overwriting them. Do not copy a source machine's `.venv`. Reject source/destination overlap and escaping symlinks. Verify required resources arrived, including both PDFs. Follow host discovery refresh instructions; Codex's bundled installer indicates availability on the next turn.

Installation does not generate an FAQ or install system software. An agent that has not installed the Skill can follow the repository README installation prompts.

## First activation and later checks

Choose an existing writable workspace outside the installed Skill. Find a working Python 3.11+; prefer this installation's working `.venv` interpreter, then a known Python path, `py -3` or `python3`. Avoid Windows Store aliases that cannot execute. Use native shell/image tools and quote paths containing spaces. Run from that workspace:

```text
PYTHON ABSOLUTE_SKILL_PATH/scripts/bootstrap.py
```

Substitute and quote the interpreter and paths for the current shell. Prefer the installed Skill's interpreter if it already works. Bootstrap uses the standard library and resolves the installation directory from its own script path, regardless of the caller's working directory. It creates `ABSOLUTE_SKILL_PATH/.venv`, installs bundled pinned requirements and checks imports/versions. Later activations check and skip pip when healthy. Changed requirements or broken dependencies trigger repair. Incomplete/cross-platform environments are reported and preserved; never copy a venv between machines.

Use the printed absolute Skill `.venv/Scripts/python.exe` (Windows) or `.venv/bin/python` (macOS) for internal helpers, running case tools from the appropriate workspace. Different workspaces using the same installation share one environment; separate installed copies have separate environments. Case files and outputs stay in their workspace. Existing workspace environments are not moved or deleted automatically, and saved interpreter paths do not override the newly checked shared interpreter. If the installation directory is not writable, report the permission problem instead of creating a workspace environment.

When changing an installation path, rebuild its environment entry points at the destination rather than assuming a moved `.venv` is portable. Python/import checks can pass while activation scripts or console launchers still contain the old absolute path. Bootstrap checks dependencies; it does not repair relocated launchers. Preserve installed package versions and verify the canonical interpreter, activation path and console entry points after relocation.

Missing Python is a prerequisite failure. Do not install system Python, Word or model CLIs or change global permissions. Network/file access follows normal host approvals; a denial means setup remains incomplete.

## Recovering a damaged source cache

Run `PYTHON SKILL/scripts/run.py CONFIG --prepare-only --rebuild-source-cache` from the original project root. It parses into a new `workspace/parsed_source-recovered/<unique-id>/` directory and updates the config only after parsing succeeds. Existing extraction, crops and case outputs remain intact. Review the fresh source candidates, adjust grounding if needed and regenerate annotations/source previews before the normal build. `--output-dir` selects deliverables and cannot repair a source cache. For standalone parsing, `parse_source.py SOURCE --output NEW_CACHE` creates a separate extraction, but the case config must be explicitly rebound before building.

## Word export

PDF requires installed and activated Microsoft Word. Windows uses the bundled PowerShell Word COM exporter in a hidden independent Word instance. macOS uses the bundled JXA exporter and may request automation access or show Word. DOCX alone requires no Word. Export failure blocks completion of a DOCX+PDF request; do not silently reduce deliverables.

## Distribution references

Local standalone Skill installation remains supported; keep the complete folder self-contained. For reusable public distribution, current OpenAI guidance prefers packaging skills in a plugin. This project continues to ship a standalone Skill; it does not contain a plugin manifest or require plugin installation. The retired `openai/skills` catalog is not the current distribution guide.

References: [OpenAI: Build skills](https://learn.chatgpt.com/docs/build-skills), [OpenAI: Build plugins](https://developers.openai.com/plugins/build/plugins), [Agent Skills specification](https://agentskills.io/specification), [Claude Code skills](https://code.claude.com/docs/en/skills).
