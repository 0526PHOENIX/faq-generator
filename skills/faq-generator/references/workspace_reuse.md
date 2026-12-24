# Reuse saved cases and shared caches

This guide describes the current version that retains case data. Default runs discard operational logs and DOCX/PDF receipts, while request/config, plans, grounding, input copies, source extraction and annotations remain. `keep_records: true` preserves operational receipts too; validation forces their retention.

## Resume or edit the same request

1. Work from the original project root, outside the installed Skill. Bootstrap the active installation, then read the exact `workspace/runs/CASE/run-config.json` and its request, plan and retention/validation choices. Locate files through the config, not guessed receipt paths.
2. Inspect existing deliverables before changing them and preserve a backup when replacing an output or when Word may contain manual edits. Do not treat Word edits as synchronized plan/grounding changes.
3. For an unchanged replay, run `run.py CONFIG`. Input hashes and cache contracts decide reuse. Source parsing, templates and annotations can reuse valid data; DOCX/PDF generation/export can be skipped only with current retained receipts. Missing receipts require regeneration/export even if the output files exist.
4. For a same-request edit, change the relevant plan prose or grounding while preserving the original question, solution/evidence, input hashes and action order. Update the atomic operations and their step/substep bindings with those edits, and independently re-assess decomposition before the new review. Legacy cases without operations/operation_assessment cannot retain their old quality pass; inspect the original solution and author those records rather than auto-copying collapsed steps. A clearer main-step sentence can retain the same evidence and ordered children. If actions, question, solution, source or sample change, prepare a new request; never rewrite old request hashes to bypass binding checks.
5. Run annotations and inspect number/button source previews whenever targets or geometry change. A plan-only edit may update annotation bindings even when source pixels and box geometry are unchanged. Reuse only the unaffected verified stages.
6. Run the pipeline again. With validation enabled, generation returns `generated` / `awaiting_review` and replaces the old quality result with this stage result. Preserve the prior review as history, render the newly exported PDF, inspect every page and write a fresh review for that exact version; then run `run.py CONFIG --finalize`. Changed document/plan/grounding/profile hashes still invalidate old review during final QA. Never relabel stale gates as pass without inspection. An unchanged case with a current recorded review may use --finalize directly, without generation/export.
7. Honor the existing validation choice or explicit user overrides. Do not add final-page QA for ordinary non-validation edits. Keep `--keep-records` enabled when the user wants repeatable document/export cache reuse. When validation is requested, non-passing results hand control back to Agent repair work; follow the mandatory correction loop instead of ending with findings. Preserve failed drafts/reviews, fix supported issues and continue until verified pass or a concrete external/unsupported blocker.

Example request:

```text
Use faq-generator with workspace/runs/my-faq/run-config.json.
Clarify the second step without changing the supplied solution or child actions.
Back up the existing deliverables, keep records and validate the regenerated Word PDF.
```

## New request with the same sample

1. Obtain this request's question and solution; choose source/sample explicitly as needed. Run normal preparation with a new case ID from the same project root.
2. Preparation fingerprints the actual sample PDF and checks `workspace/layout_specs/<sample-sha256>/layout-v2.json`. A valid hit restores a new case profile, rebinding its sample path. Matching filenames alone do not create a hit; renamed files with identical bytes may reuse the specification.
3. `run.py CONFIG --prepare-only` checks `workspace/parsed_source/`. Identical sources with compatible parser versions and valid image/Markdown hashes can reuse the shared extraction. Changed or corrupt data requires normal recovery and source inspection.
4. The new case must begin without an old FAQ plan, grounding or review. Author these from the current question/solution and actual source evidence. Reuse the reviewed structure/styles, never another case's product metadata, operation coordinates or quality approval merely because the sample matches. Keep full image/page/hash/geometry evidence in this case's workspace, consolidate manual page citations in Reference / Sources and keep screenshot notes limited to necessary operational or screen-state explanations.
5. Perform the normal source-preview, DOCX and real Word PDF workflow; final QA remains opt-in. If requested, inspect every newly exported page against sample/source and record fresh review hashes.
6. Confirm that the original case files and outputs remain unchanged. New config/plan/grounding/template/review paths must be separate, while a verified source manifest or sample-only cache may be shared.

See [data_schema.md](data_schema.md) for paths and review bindings, [sample_layout.md](sample_layout.md) for reviewed-cache rules and [validation_rules.md](validation_rules.md) for final-page QA. After a project move or manual rename, recheck path bindings; copying only `runs/CASE` may omit referenced shared data.
