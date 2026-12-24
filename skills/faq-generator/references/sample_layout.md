# Unified reviewed sample layouts, version 2

Every PDF sample uses one workflow, including the bundled original. The Agent interprets the sample and creates a specification; helpers render it deterministically. No fixed information grid, document heading, procedure order, per-step page break, watermark, sample identity test or copied bundled DOCX controls production. Advantech product scope, authoritative solution order, original screenshots and editable annotation rules remain.

## Workflow and cache

For same-request edits versus a new request using this cache, follow [workspace_reuse.md](workspace_reuse.md). Retained case data, document/export receipts and visual approval have separate reuse conditions.

1. `prepare_case.py` validates `workspace/layout_specs/<sample-sha256>/layout-v2.json` before creating a case, then snapshots the request/solution and records hit/miss. All PDF samples take this path. A hit restores the profile against the case's actual sample snapshot, including when the input came from installed Skill assets. A corrupt cache fails without reserving an incomplete case. No profile/template is provided on a miss.
2. On a miss, inspect relevant sample pages visually and measure information **and procedural** blocks: text, table cells/merges, picture placement, step/substep order, typography, spacing, page/header/footer and watermark. Bind example values to plan fields. Preserve labels/branding only; never import the sample's author, contact, ID, dates, product facts or operational procedure as new FAQ facts. Record unsupported features instead of choosing another default layout.
3. Write a profile with `layout.version: 2`, run `sample_layout.py store PROFILE --cache workspace/layout_specs --rationale "Actual pages inspected and decisions"`, then `build_template.py PROFILE CASE_TEMPLATE`. Reuse with `sample_layout.py load SAMPLE --cache workspace/layout_specs --output PROFILE`. Cache digests protect stored structure/styles; source bytes/version changes require re-review. Identical renamed samples can share specifications. Case paths/business data/QA approvals are not cached.
4. Ground the supplied solution in real source evidence, prepare annotations and required source previews, then run the normal case pipeline. If validation was requested, inspect every page exported from the exact DOCX using Word, compare against sample/source, save fresh review receipts and validate.

Legacy/v1 profiles are deliberately rejected. Do not overwrite old cases/manual Word edits to migrate them. Create a new case, review the current sample and build a v2 profile. Old output files remain valid historical artifacts. Former bundled template assets are not read by production.

## Outer profile

`sample`, `page_size_pt: [width,height]`, `margins_pt: [top,bottom,left,right]`, `font`, `body_size_pt`, `image_width_pt`, `annotation`. `header: null` means no header image; optional `header: {page,bbox_pdf,width_pt}` crops reviewed branding from the actual sample. There is no outer one_step_per_page toggle; breaks belong to block structure. All procedural screenshots use image_width_pt so source gap/number geometry accounts for the actual Word stroke consistently.

Header optionally accepts `align: left|center|right|justify` (default left), applied to the header paragraph. Annotation settings require a six-digit `color`, finite `width_fraction` in [0.00001,0.1] and optional finite `label_size_fraction` in [0.001,0.2] (default 0.025); booleans are not numbers. The existing pure-red/source-red-frame policy still selects actual overlay colors. Full profile validation, cache store/load and standalone annotation-only calls share this style check; annotation-only callers need not provide page geometry.

A screenshot's proportional height plus 2pt of inline leading must fit the page height minus top/bottom margins. Too-tall screenshots block generation before replacing annotation/document artifacts. Choose a suitable source crop, or reduce image_width_pt in the case profile and rebuild annotations, source previews and template; check label legibility and button gaps at the new size. Do not silently distort, split or shrink just the image independently of its overlays.

Standalone generation also checks the actual template's header alignment before accepting a document cache hit. Standalone QA checks the actual DOCX header alignment and screenshot height, so an old receipt from before these guards cannot waive the checks. QA reports failure without changing the delivered document; reconstruction uses the normal case workflow and invalidates old exports/reviews as usual.

`layout` requires `version: 2`, `sample_sha256` and an ordered `blocks` list. Optional `styles` is a paragraph style registry; optional `footer`, `watermark`, `header_distance_pt`, `footer_distance_pt` reproduce reviewed sample details.

```json
{
  "version": 2,
  "sample_sha256": "ACTUAL_SAMPLE_SHA256",
  "styles": {
    "Title": {"size_pt": 18, "bold": true, "color": "005C5E"},
    "Step": {"size_pt": 12, "bold": true, "keep_with_next": true},
    "Caption": {"size_pt": 10}
  },
  "blocks": [
    {"type": "paragraph", "field": "question", "style": "Title"},
    {"type": "paragraph", "field": "description"},
    {"type": "page_break"},
    {"type": "paragraph", "text": "Procedure", "style": "Title"},
    {"type": "paragraph", "field": "summary"},
    {"type": "steps", "page_break_between": false, "blocks": [
      {"type": "paragraph", "format": "Step {number} - {instruction}", "style": "Step"},
      {"type": "screenshot"},
      {"type": "substeps", "style": "Normal", "numbering": "decimal"},
      {"type": "legend", "style": "Caption"},
      {"type": "paragraph", "field": "step.screenshot_note", "style": "Caption"}
    ]},
    {"type": "paragraph", "text": "Sources", "style": "Title"},
    {"type": "paragraph", "field": "reference"}
  ],
  "footer": {"text": "FAQ / ", "align": "left", "page_number": true, "size_pt": 9},
  "watermark": {"text": "ADVANTECH", "color": "DDDDDD", "opacity": 0.5, "rotation": 315}
}
```

The example is a grammar demonstration, not a fallback layout. The Agent must author the actual blocks/styles from the supplied sample. Screenshot and substep nodes may appear in either order, text can be in table cells, and global sections can be rearranged. Keep the authoritative procedure itself in plan order.

## Bindings and blocks

- **paragraph:** exactly one `field`, `text`, or step `format`; optional `label` prefix and `style`. Global fields are question, description, summary, reference and metadata.update_date/visibility/product/document_number/keywords/audience/software/author/reviewer/contact. Repeated steps additionally expose step.instruction, step.number and step.screenshot_note. Static text is reviewed structural wording, not copied sample facts. Step formats permit only `{number}` and `{instruction}`.
- **table:** widths_pt, rows, optional border_color/borders/row_min_height_pt. A cell is a paragraph binding (no type needed) or `{blocks:[...]}`; optional fill. Cells can use any reviewed paragraph style. `merges: [[r0,c0,r1,c1], ...]` uses zero-based inclusive bounds, requires null for covered cells, and rejects overlapping merges. Word rows grow to fit actual text. Procedural tables can contain instruction paragraphs or a screenshot if its container is wide enough; the screenshot keeps its original geometry/editability. Nested tables are unsupported.
- **image:** reviewed branding/decoration only: role, page, bbox_pdf, width_pt, optional align. Crops are bound to the exact sample hash and embedded bytes are checked. Never substitute sample product UI or a sample placeholder for real procedural evidence.
- **steps:** one ordered repeat over all planned steps, with blocks and optional page_break_between. Exactly one screenshot, substeps and legend node per step is required; step.instruction and step.screenshot_note must be rendered. The parent instruction must precede child instructions, matching the authoritative plan and QA contract; the screenshot can appear before or after child instructions. The substeps node outputs only declared children, supports decimal/none numbering, and never invents children. Legend emits the existing explanatory note only when overlays are non-red. Node order and text styles come from the sample.
- **screenshot:** optional align is left/center/right (default center), within the page or containing cell. Image and independent editable overlays move together. It does not accept a paragraph style: apply text styles to the neighboring instruction/caption/legend nodes instead. Picture paragraph metrics remain controlled to preserve overlay placement.
- **page_break:** explicit structural break only where the reviewed sample calls for it. Otherwise Word flows content naturally. New FAQ text length may change pagination; do not force a sample page count.

Question, description, summary and reference must be bound somewhere in the document. Metadata may display the subset/structure present in the sample while remaining complete in the plan. These content checks preserve generation/QA semantics while permitting different layouts.

Styles support font, size_pt, color, bold/italic/underline, align, before_pt/after_pt, line_spacing and keep_with_next. No forced title color or font remains. Footer supports reusable text, align, page_number, size_pt and color; watermark supports text/color/opacity/rotation/width_pt/height_pt and is a native Word header shape behind content.

## Correct actionable fidelity findings

A requested validation workflow must continue after supported fidelity findings; do not finish with only a list of missing branding or table mismatches. Reinspect the actual sample and PDF, preserve the draft, correct the case profile/template, regenerate/export and inspect all updated pages before a fresh review/finalization. Repeated branding must use profile.header rather than a single body image. Revision/contact structures must retain the reviewed grids/merges and per-region styles. A cache hit does not excuse a bad specification; update the reviewed sample cache after verifying the correction. A preview that appears to omit a logo needs actual header-pixel/crop or independent-renderer confirmation, not an inference from a displayed thumbnail alone.

## Verification and limits

Table blocks additionally support `border_width_pt` (0.25–12pt, default 0.5), `outer_border_width_pt` (same range; overrides four outside edges), `indent_pt` (-144–144pt), `cell_vertical_align` (`top`/`center`/`bottom`), and `cell_margins_pt` (nonempty object using top/bottom/left/right, values 0–72pt). A cell may override `vertical_align`. Defaults for unspecified left/right margins are Word's 5.4pt; explicit margins also determine the available screenshot width. Without these properties the previous rendering and cache behavior are preserved. Word quantizes borders to eighth-points and indent/margins to twentieth-points. Receipts using these properties require `table_style_version: 1`; standalone QA checks the actual border, margins, indent and cell alignment, not only the receipt.

Inspect sample cells separately from body text: use explicit `styles.<name>.font` when a label font differs from the body. Match table border color/width, cell paragraph spacing, vertical alignment, padding and physical left edge. Word's default table padding may place an outer border left of the body margin; use reviewed margins and indent rather than assuming default alignment has the same visible edge. Verify the actual Word export. Do not infer font or table style from a sample filename or reuse another sample's measurements. After correcting a reviewed profile, store the revised sample-only cache so new cases inherit the corrected specification; retain old case profiles and backups.

Generation requires a template receipt bound to this exact sample/profile/version. A mismatched or manually edited template is preserved and blocks replacement until a new path is chosen. Generation and standalone QA share the same sample request path/hash check, including a request beside the run config when no explicit request path is recorded. Document receipts record generator_version 5/layout_version 2; noncenter screenshot alignment is additionally bound in the receipt so an old, incorrectly centered output cannot be reused. Default-center valid outputs remain cache-compatible. Distinct FAQLayout-* and FAQSource-* picture identities preserve separate checks for decoration and real evidence, including steps rendered in tables.

Required source previews, pure-red-unless-source-has-red-frames, number avoidance, button outside gaps, source-page crop fallback, unchanged embedded originals and independent editable Word shapes are unchanged. QA remains opt-in; cache reuse never counts as visual approval for new content.

This version supports flow-based paragraphs, tables with rectangular merges, inline images and native watermark/header/footer, including table-based procedure blocks. Arbitrary floating multi-column page layouts, nested tables, per-run rich text, full DOCX sample analysis and pixel-identical PDF reconstruction remain unsupported. Report these limits explicitly. The original sample's multiple business methods are not copied into a new one-method solution; only its applicable structure/style is reused.
