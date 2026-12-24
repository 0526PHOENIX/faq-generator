# JSON contracts (schema_version: 1)

Paths resolve from the user's working directory (the workspace). Physical PDF pages start at 1; page labels are separate. SHA-256 tracks bytes, not semantic accuracy.

Preparation accepts `output_dir` (nonempty path, default project root) and `keep_records` (boolean, default false), also available as `--output-dir`, `--keep-records` / `--no-keep-records`. No per-case output folder is created. Request `document` and config `document`/`pdf` point directly into the selected folder; use case-suffixed names if default filenames already exist. Config `records_dir`, `document_receipt`, `export_receipt` and `log` point into the project's `workspace/`, separate from deliverables. Effective record retention is `validate OR keep_records`; validation always wins over a request to discard. Retention affects operational logs and DOCX/PDF receipts only, not source/annotation manifests or case inputs. Rebuild discarded receipts through generation before subsequent validation. Old cases keep their deliverable locations; new executions relocate their operational records into workspace without deleting historical files.

## Source manifest (parse_source.py)

Receipt paths are resolved by `records.case_record_paths`: DOCX and PDF receipts use `workspace/records/<artifact-path-hash>/`, independent of runner context; case logs use `records_dir`. Standalone generation/export CLIs return both the artifact and receipt path. A pipeline may adopt a hash-current legacy receipt into this shared location, preserving the old file. `keep_records` / validation control cleanup through the runner; standalone helpers retain their receipts until a case run applies its retention choice.

Requests may include `preparation_warnings` listing damaged historical reservations. These requests use a fresh unique output name. `run.py CONFIG --prepare-only --rebuild-source-cache` replaces config `parsed_output`/`manifest` only after fresh parsing succeeds and records `source_cache_recovery` with the old binding and the next inspection action. Original caches are preserved. This flag requires `--prepare-only` and does not change deliverable paths or enable quality validation.

Generated fields: `source`, `source_sha256`, `parser`, `toc`, `markdown`, `markdown_sha256`, `pages`, `images`, `warnings`.

Parser v2 snapshots the PDF as `source.pdf` beside its manifest; downstream helpers prefer this hash-checked, cache-owned file so deleting the first case's attachment does not break other cases. Valid unrotated v1 caches may reuse their unchanged manifests after the snapshot is created. Rotated v1 caches require a new parsed-output directory; do not overwrite historical extraction/receipts. Image bbox_pdf is in displayed page coordinates after applying page rotation, also respecting CropBox.
- Page: `page`, `page_label`, `text`, `images` (IDs), `markdown`, `markdown_sha256`.
- Image: `id`, `path`, `page`, `page_label`, `bbox_pdf` (PDF points), `width`, `height`, `sha256`, `source_sha256`, `extraction`.

Markdown groups image links by page: `source.md` uses `images/`, individual page files use `../images/`. Paragraph/image associations are not guaranteed.

Optional fallback candidates have `extraction: agent_page_crop`, an ID containing `-crop-`, `crop_bbox_normalized` (requested full-page XYXY), `crop_bbox_pixels` (actual integer PIL bounds, right/bottom exclusive), `preview` (full-page path/hash, DPI, dimensions and rotation), and `selection_rationale`. `bbox_pdf` uses the displayed page rectangle in PDF points, including rotation. They are added to `images` and the source page's image IDs; the original Markdown is unchanged. Use the workflow in [source_regions.md](source_regions.md) only after extracted candidates prove unsuitable.

Text hashes protect cache reuse. Legacy caches without them are refreshed once at the same paths; image IDs remain stable. Changed or missing hashed text stops reuse.

## Plan (agent-authored)

Required: `question`, `solution`, `solution_sha256`, `description`, `summary`, `reference`, `metadata`, `steps`. New cases also require `source_question` (original request) and `output_language` (matching config); `question` is the translated FAQ title. Keep evidence/UI labels in their original language.

`metadata`: `update_date`, `visibility`, `product`, `document_number`, `keywords` (list), `audience`, `software`, `author`, `reviewer`, `contact`. Explicitly mark unknown values; never copy unrelated sample-file business facts.

Each step: `id` (unique nonempty string), `instruction`, `action_type` (`Click`, `Select`, `Input`, `Navigate`, `Observe`), `target_ui_element`, `search_query`, `solution_evidence` (exact solution substring), `screenshot_note`. Substring matching alone does not establish completeness or fidelity. `screenshot_note` is concise operational/screen-state explanation, without source page citations, source filenames, hashes or audit text. Consolidate manual title, section and PDF/printed page references in the single `reference` field, rendered in Reference / Sources. Full image/page/hash/geometry/evidence provenance stays in workspace manifests and grounding; optional source-trace.json consolidates it without changing the generation contract.

Required `operations` is the Agent-authored atomic-operation inventory, prepared from the original solution BEFORE grouping steps. Each row requires unique nonempty `id`, `instruction`, exact `solution_evidence`, `action_type`, `target_ui_element`, `step_id` and, for child bindings, `substep_id`. Instruction/evidence must equal the bound main action or child. Inventory order must cover every rendered main action (when no children) or every declared child exactly once. Multiple inventory entries assigned to one parent require at least two ordered children. Preconditions/background facts are not additional actions. Never manufacture an inventory by copying already-collapsed main steps; semantic review must independently check the original solution for omissions.

New request/config `operation_contract_version: 1` enforces this before generation. A sibling/original request marker also enforces it if the config marker is removed. Older configs may still regenerate, but final QA requires a valid inventory for every case; an old pass does not waive this contract.

`substeps` is an ordered list within one parent step, REQUIRED whenever that parent contains multiple ordered operations. Each child requires unique-within-parent `id`, nonempty `instruction`, and exact solution substring `solution_evidence`. Keep the main step headings; child instructions appear below their parent. Only lists with at least two children request screenshot order numbers. A single action with several controls is not automatically a list of substeps.

## Grounding (agent-authored)

`steps` follows plan order. Each entry: `step_id`, `image_id`, `status` (`grounded`/`unresolved`), `coordinate_format` (`normalized_xyxy`), `method`, `rationale`, `boxes`. Unresolved entries record `issue` and cannot be annotated.

Optional entry-level `has_existing_red_frame` must be a boolean (explicit null is invalid), supplied only after inspecting the original source to correct red-frame detection. A nonempty visual reason in `rationale` is required. The judgement applies to all entries sharing the same source image SHA-256, including entries without an explicit judgement; conflicting explicit booleans for that source are rejected before replacing annotation metadata. Without existing red frames the color is exact `#FF0000`; with existing red frames use a vivid alternative. Other colors or low contrast alone do not permit switching away from pure red.

Each box: `target_description`, `bbox` = `[x_min,y_min,x_max,y_max]`. For a parent with at least two declared substeps, use `substep_id` to identify a child. Tools derive `sequence` = its 1-based position in that parent's list; if a sequence is explicitly supplied, it must agree. Every ordered child needs a grounded box. Several boxes may refer to the same child and share a number. Other parent-level boxes can remain unnumbered.

Without at least two substeps, boxes have no numeric labels even when old grounding contains main-step `sequence`/`target_step_id`. Do not use those legacy fields to number main steps. Numbers restart at 1 within each parent, not across the FAQ.

Optional `label_position` is normalized `[x,y]` for a child number's top-left; it is ignored for unnumbered boxes. Defaults try positions outside boxes and reject overlap or out-of-bounds placement. `annotation.label_size_fraction` controls text-box font size (default 0.025).

For a visually identified button, add `target_type: "button"` and ground its actual border tightly. Other targets omit `target_type`. Button display geometry adds an outside gap even without a detected chromatic frame; optional `button_gap_pixels` (integer 2–20, buttons only) adjusts the desired clear source-pixel gap, otherwise the default is 6–10. Inspect neighboring controls before choosing the gap. A button with no available outside gap is rejected. All numbered/button figures require the source-check preview procedure in [annotation_rules.md](annotation_rules.md) before building, independently of optional final-page QA.

## Annotation manifest (tool-generated)

`annotation_mode` is `editable_word_shapes`; `annotator_version` is 4. Top-level hashes bind source manifest, grounding, profile and plan (`plan_sha256`). Unchanged complete metadata can be reused; changed inputs or the older version regenerate metadata without modifying source pixels.

`manifest_sha256` excludes unselected `agent_page_crop` candidates and their page image IDs, retaining all original manifest data plus any selected crops. Without excluded crops it is the source manifest file hash; otherwise it hashes the same JSON serialization and line-ending style after exclusion. This keeps other cases sharing a source cache reusable when unrelated crops are added. Every selected image still requires its recorded file/hash to match before annotation.

`boxes` retains the original grounded coordinates. `display_bboxes` is a parallel list of normalized XYXY rectangles used in Word, color sampling and number placement. `spacing` is parallel per-box metadata: `status` (`no_matching_frame`, `spaced`, `reduced_gap`, `space_unavailable`), `requested_gap_pixels`, and, for detected frames, `frame_bbox_pixels` and `actual_gap_pixels`. Gaps are measured in source pixels, excluding half the new stroke width. Legacy metadata without displayed geometry uses grounded coordinates.

Button spacing also records `button_bbox_pixels`; `actual_gap_pixels` describes the successful requested/reduced source gap (minimum 2 for buttons). The displayed outline pads the union of the button and any matching existing colored frame, accounting for the actual Word stroke and minimum line width. Adjacent grounded targets reserve room for separate outlines; unavailable space blocks a button instead of merging its outline with another control. Unmarked non-button targets retain their existing behavior when no button targets are present.

Each `images` item contains original `path`, `sha256`, `source_image_sha256`, `width`, `height`, `image_id`, `page`, `step_id`, `annotation_mode` and normalized `boxes`. Optional `labels` contain `substep_id`, derived `sequence`, source-image `bbox_pixels` and `font_size_pixels`. No flattened annotation PNG is embedded. The separate `preview_annotations.py` helper generates diagnostic overlays in a source-check directory only; its manifest binds previews to the annotation manifest and source image hashes. It does not modify annotation metadata or the original source.

Each image also has `color` (`#RRGGBB`) and `color_selection`: selected `color`, `detected_line_hues` (degrees), `detected_red_frames` (outline bounds in the bounded-size detection image), `red_frame_override` (agent boolean or null), `reason` (`default_pure_red` or `existing_red_frame`), `hue_clearance_degrees`, `contrast_p20` (20th-percentile sampled contrast, also bounded by white number-box contrast), and `needs_visual_review`. The latter flags hue clearance under 35 degrees or contrast below 3:1; it does not itself authorize changing red. Only the existing-red-frame branch ranks vivid alternative colors. Detection is heuristic; see [annotation_rules.md](annotation_rules.md).

The DOCX receipt contains `annotation_mode`, `generator_version` and `figures` with expected independent native Word shape geometry and per-object color in EMU. Rectangles have transparent fill; child numbers are editable text boxes with white fill. Both use the figure's selected color. There is no grouping or locking. Legacy metadata without `color` uses the profile color when read directly; normal annotation runs regenerate it first.

Example for one parent containing two ordered actions:

```json
{
  "substeps": [
    {"id": "choose-ip", "instruction": "Select IP address.", "solution_evidence": "Select IP address."},
    {"id": "enter-ip", "instruction": "Enter the host address.", "solution_evidence": "Enter the host address."}
  ]
}
```

Corresponding boxes use `substep_id: "choose-ip"` or `substep_id: "enter-ip"`; tools produce 1 and 2. Omit `substeps` for an ordinary step and omit any order numbers.

## Run config (tool-generated)

DOCX receipts for layouts using explicit table border widths, indent, margins or vertical alignment also require `table_style_version: 1`. Generation will not reuse an older receipt that could have ignored those properties. Standalone validation checks the actual table XML against the reviewed profile. Per-region fonts remain explicit paragraph-style `font` settings; they are not inferred from the body font or a sample filename.

`source`, `parsed_output`, `manifest`, `plan`, `grounding`, `profile`, `template`, `annotations`, `document`, `review`, `validation_output`, `log`.

New cases add `validate` (default false; mirrored in request), `source_question`, `output_language` (default `en`), `pdf_required` (default true), `pdf` and `export_receipt`. Requests use `pdf_requested` for the same format choice and record input hashes and `python_executable`. Explicit `--language`/`--no-pdf` override defaults; `--pdf` remains accepted. Existing cases retain their settings.

New configs also record `request` (original request JSON), `solution` (snapshotted solution path), and `solution_sha256`. Before any template, annotation or output changes, `run.py` checks required plan/metadata fields and types, original question/language, solution hash and every parent/child evidence substring. When the original request exists, source/solution paths and hashes and question/language must match it. Older configs use a sibling `request.json` if present; legacy cases without a request still check config/plan consistency and the plan's solution hash/evidence. `--prepare-only` needs no plan and skips these production checks. Basic checks run even when `validate` is false and do not establish semantic completeness or visual correctness.

Configs live at `workspace/runs/CASE/run-config.json`. `manifest` starts null; `run.py CONFIG --prepare-only` fills it. Status `prepared` means inputs were parsed. Default builds return `generated` with validation `not_requested` and no quality report. `--validate` enables the review workflow; `--no-validate` disables it, including for saved cases. Missing `validate` means false. Validation-enabled generation returns phase `generation`, status `generated`, validation `awaiting_review` and a `next_action`; this stage result replaces any old validation_output pass and never runs final QA. Required PDF export failure returns `failed` / `blocked`. After actual inspection and a current review, `run.py CONFIG --finalize` writes phase `final_validation` and the real quality result, without regenerating artifacts. It enables validation and record retention; it rejects --prepare-only, --rebuild-source-cache and --no-validate combinations. Explicit standalone `validate.py CONFIG --output REPORT` remains a lower-level checker, used only after recording review.

## Review (optional, agent-authored after requested inspection)

- Current hashes: `document_sha256`, `plan_sha256`, `grounding_sha256`, `profile_sha256`.
- Gates: `solution_fidelity`, `target_accuracy`, `layout`, `template_fidelity`, `operation_fidelity`; new cases also require `language_fidelity`. Values: `pass` or `unresolved`, based on actual inspection.
- Required `operation_assessment`: `{solution_sha256, steps: [{step_id, operation_ids: [id, ...], classification: "single" | "ordered", rationale: "..."}, ...]}`. Bind to the actual solution hash, cover every parent in plan order and its complete operation ID list. Classify ordered when more than one operation belongs to that parent. Explain the independently reviewed action decomposition, evidence, grouping and actual target/number correspondence. For a single action with several boxes, explain why those boxes do not represent a hidden sequence. Missing assessment or rationale cannot pass, even if all gate strings say pass. An incomplete inventory disguised as one broad action is a semantic review failure and requires correction.
- `rendered_pages`: every reviewed `{page, path, sha256}`, exactly matching the render manifest's `pages`; physical `page` numbers are 1-based, ordered and complete. QA also opens the actual PDF to check page count and rejects duplicate image paths. Legacy complete lists without page fields remain accepted; partial/mixed numbering does not.
- `render_manifest`: render_pdf.py's manifest (`pdf_sha256`, `pages`).
- `export_receipt`: export_document.py's receipt (`document_sha256`, `pdf_sha256`, `pdf`, `renderer`).
- `notes`: findings and observed differences. A supported content/layout/annotation mismatch remains unresolved until corrected and visually rechecked; notes alone do not waive the gate. Non-passing run.py --finalize reports continuation_required: true plus next_action. The active Agent must continue supported repair/review work in the same task; the read-only checker itself does not regenerate. Missing review alone does not require recreating unchanged artifacts.

Review the delivered DOCX-derived PDF when required. Generated output is not a review pass. Changed artifacts invalidate receipts/review; uncertain results remain unresolved.

Case paths resolve from the user workspace. Bundled inputs are snapshotted into the case; templates are generated from the reviewed sample profile, never copied from fixed assets. A restored layout cache binds the case sample snapshot. Generation and standalone QA both verify recorded sample path/hash using the explicit request or the same sibling-request fallback. Installed Skill assets remain unchanged.

## Reviewed sample layout

Every PDF sample uses the mandatory reviewed v2 profile and content-addressed cache in [sample_layout.md](sample_layout.md). Information and procedure structure/styles follow that ordered block specification. No sample_matches_default field, copied bundled template or legacy-profile generation branch remains. Old outputs are retained; old profiles/cache versions require a new reviewed case. Procedural screenshots and annotation contracts above remain required.
