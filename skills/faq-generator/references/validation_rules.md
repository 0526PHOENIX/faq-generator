# Optional quality validation

Read and apply this file only when the user requests validation. FAQ production skips final-page rendering, review and quality reports by default. Source-image selection and required build checks remain part of production.

Validation forces retention of operational records in the project workspace, regardless of `keep_records`. Use the case config's `document_receipt` and `export_receipt`, not paths beside deliverables. If receipts were discarded by a previous generation, rerun with validation enabled before inspecting and validating the resulting version. Keep DOCX-only preview PDFs, page renders and reports inside the case workspace; only requested deliverable DOCX/PDF files belong in the output folder.

The order is **generate → inspect every page → write review → final validation**. `run.py CONFIG --validate` generates and retains evidence, returning `generated` / `awaiting_review` with a successful generation exit code. It does not run mechanical QA or declare a review failure. Continue the requested workflow before reporting the final outcome. A generation-stage result replaces any old quality result, so an earlier pass cannot describe new output.

After inspection, write the current Review contract and run `run.py CONFIG --finalize`. This enables validation and retention, verifies existing artifacts/review and writes the final report; it never reparses, regenerates or exports. Unchanged reviewed cases can use --finalize directly. Missing review returns review_required; stale/invalid evidence fails as before. CLI exit 0 means final passed; exit 2 means failed or review_required; exceptions also return nonzero. The lower-level `validate.py CONFIG --output REPORT` remains available after review.

Mechanical validation checks evidence, step order, geometry, hashes/provenance, embedded images, receipts and page size. These checks do not perform the Agent's visual inspection.

## Continue after a failed or pending check

When validation was requested, the Agent must fix actionable findings and continue the generation → every-page inspection → fresh review → finalization cycle in the same task. Do not stop with unresolved layout findings simply because mechanical errors is empty. `run.py --finalize` returns continuation_required and next_action for non-passing results while preserving the real status and exit code; it never repairs or approves output by itself. CLI exit 2 is a handoff back to Agent work, not a reason to end the turn.

Preserve draft artifacts/review, correct supported plan/grounding/profile/template issues, rebuild the affected artifacts, actually Word-export and inspect all pages again. Missing review alone requires inspection/review, not automatic document recreation. Finish only with a verified pass, explicit user stop or an evidenced external/unsupported blocker. For a blocker report the cause, attempted supported fixes, retained paths and minimal missing input. Never bypass gates, lower fidelity or mark unresolved as pass to terminate the loop.

Before recording the Review contract, the active agent must verify:

| Gate | Required observation |
| --- | --- |
| `operation_fidelity` | Independently compare original solution against atomic operations BEFORE accepting step grouping. Check every required action, target, parent/child binding, order and visible number; do not accept a multi-action paragraph as one atomic action. A single-action multi-box figure requires a specific semantic explanation. Record the complete solution-bound operation_assessment; missing declaration or generic pass text cannot waive it. |
| `solution_fidelity` | Complete solution procedure in its original order, without unsupported steps. Source page citations are consolidated in Reference / Sources; captions contain only necessary operational or screen-state notes, while detailed provenance stays in workspace. |
| `target_accuracy` | Source context supports technical claims/screenshots. Without existing red frames in the original source, rectangles/numbers are exact pure red `#FF0000`; only existing red frames permit a vivid alternative. Boxes enclose the actual targets and are distinguishable from existing annotations. Button outlines have a visible outside gap from native borders. Number white boxes do not hide original text, controls or other markings; displayed states and substep numbering are accurate. |
| `layout` | Every page of the final DOCX export has readable screenshots/text, without overlaps, clipping, substituted glyphs or unintended blank pages. |
| `template_fidelity` | For every sample compare both information and procedural block order, text/table/illustrated information, merged-cell geometry, fonts/sizes/colors, paragraph/step placement, margins, header/footer and watermark. A plain-text information region must not acquire tables/images. Required procedure text and original editable screenshots remain complete. No bundled-template exception. Record reconstruction differences/unsupported features; pixel identity is not guaranteed. |
| `language_fidelity` | FAQ prose and metadata values use the requested language; UI labels/evidence remain original. Structural labels follow the reviewed sample/language policy; retain the existing Chinese annotation-color legend when applicable. |

Bind review hashes and rendered pages to the current DOCX-derived PDF. Inspect the delivered PDF, or an exported preview for DOCX-only requests. A separately composed PDF cannot establish DOCX layout. Artifact changes require re-export and review. Missing rendering, required PDF or reliable inspection means incomplete work; never fabricate a pass. Human business metadata and release approval remain separate.

Keep render_pdf.py's physical page numbers in the review. Mechanical QA opens the actual PDF and requires the full page count, unique rendered paths and ordered complete page numbers (legacy full unnumbered manifests remain readable). A matching shortened review/render list cannot pass. Malformed export receipts fail with a controlled report; preserve existing PDF files and use a new export path before rebuilding a damaged receipt.

An unreadable/empty or password-required reviewed PDF fails even if its byte hash matches the receipt. Invalid review objects fail with a controlled report. Independent QA also checks DOCX header alignment and proportional/embedded screenshot height; legacy receipts do not exempt malformed output from these checks. These checks do not replace the Agent's actual per-page visual inspection or alter documents automatically.

Validate the unchanged embedded originals and separate native rectangles/text boxes. Check substep labels only when the parent declares at least two substeps; ordinary steps must have no screenshot numbers. Manual Word changes invalidate generated receipts/reviews. Actual Word/macOS layout needs visual inspection when requested; XML checks alone do not establish rendering fidelity.
