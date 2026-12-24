# Grounding and editable annotation

View the actual selected image (extracted candidate or registered source-page crop) and normalize XYXY against that image's full width/height. Match target labels/context to the authoritative solution. Use small margins and separate boxes for separate controls. Uncertain targets remain unresolved; never invent UI or completed states.

Coordinates must be finite and satisfy `0 <= x_min < x_max <= 1`, `0 <= y_min < y_max <= 1`. Pixel-resolution collapse is rejected. Source pixels/hashes remain unchanged; document generation inserts the original screenshot and separate, unlocked colored Word rectangles. Delivered screenshots are never rasterized with annotations, and no grouped objects are used.

New annotation rectangles and child numbers default to exact pure red `#FF0000`. Change to another vivid color only when the unannotated source image already contains red frames. Other frame colors, a higher contrast score or a dark background alone must not change this default. Inspect the original source, not an overlay preview containing the newly added red rectangles.

The helper detects connected red outline candidates (excluding broad solid fills and most short text). It identifies red pixels before reducing large images, preserving thin outlines that RGB nearest-neighbor resizing can erase. Only when a red frame exists does it choose a vivid alternative such as `#0066FF`, avoiding existing line hues where possible and checking readability. Rectangles and child numbers share the same color. Detection is heuristic: after viewing the source, the agent may set the grounding entry's `has_existing_red_frame` boolean to correct a missed/false detection; a nonempty original-source visual reason in `rationale` is required. This judgement applies to every use of the same source-image bytes; conflicting judgements are rejected. Inspect the unannotated source, not newly generated overlays. Low contrast without an existing red frame requests source review or another suitable crop/image, not an automatic color change.

For non-red overlays, the generator adds a short textual legend below each screenshot naming the selected color and distinguishing added annotations from retained source markings. English is the default; Chinese output uses Chinese legend text. Red hues do not receive this extra note. The legend does not modify the original screenshot or its existing annotations.

During source selection, inspect existing annotations as well as target controls. Color detection is heuristic: grayscale UI borders are ignored; thick, diagonal, low-saturation or downsampled lines can be missed, and colored UI elements can be conservatively treated as lines. When `color_selection.needs_visual_review` or `annotation_color_review_needed` is reported, inspect the source image against the recorded chosen color. If the distinction remains unclear, choose another supported source image/crop or report the limitation. Do not claim automatic detection guarantees an unused color. This source check does not enable final-page validation.

Show rectangles without order numbers for a genuine single-operation step, even when several boxes explain that same action. Separate field inputs required in sequence are distinct operations and need ordered children when grouped. Main `Step N` headings remain in the document. Only a parent with at least two explicitly declared `substeps` gets screenshot numbers. Identify child targets with `substep_id`; order comes from that parent's substep list, not box position, main-step index or arbitrary `sequence` values. Several boxes for one child share its number. Each parent restarts at 1.

Do not invent substeps solely to produce labels, and do not omit genuine ordered actions to avoid labels. First inventory atomic operations from the original solution. Separate mode selection, field inputs or button clicks must become ordered children when grouped under one parent. Absent, empty or single-child lists receive no screenshot order numbers, even when old grounding contains sequence values, but an omitted multi-operation sequence now fails the inventory/semantic-review contract. A single action with several boxes remains unnumbered only when the independent operation assessment justifies that classification.

Numbers are independent editable text boxes with white fill. Use `label_position` only for numbered child targets. Default placement avoids annotation rectangles including their actual Word strokes, other number boxes and image boundaries; it does not recognize all original text or controls. A position outside the target rectangle can still hide another tab label, button or field. Inspect the complete white text-box area, not just the digit. When quality validation is requested, also inspect actual final pages for overlap, clipping and legibility.

## Required source check for numbers and buttons

This is part of source grounding, including `validate: false` and DOCX-only requests. It does not export a DOCX preview or inspect final FAQ pages.

1. Visually identify every button target, including gray/native-looking buttons. Add `target_type: "button"` to that grounding box; its `bbox` should tightly enclose the actual button boundary. Do not expand this target box manually merely to create padding: the helper derives a separate displayed rectangle.
2. Prepare annotation metadata before document generation, using the paths in the case config:

   ```text
   PYTHON SKILL/scripts/annotate.py --manifest MANIFEST --grounding GROUNDING --style PROFILE --plan PLAN --output ANNOTATION_DIRECTORY
   PYTHON SKILL/scripts/preview_annotations.py ANNOTATIONS --profile PROFILE --output CASE/source-check
   ```

   `ANNOTATIONS` is the JSON manifest returned by annotate; `ANNOTATION_DIRECTORY` is its parent directory. Use a separate preview directory outside source/annotation assets. The second command returns a preview manifest with per-figure PNG paths; view the images using the host image tool.
3. Check each figure with numbers/buttons against the source. Number white boxes must not cover original text, controls, their borders, existing markings or other labels. Prefer nearby empty space where the association with the target remains clear. Inspect neighboring UI as well as the highlighted targets.
4. If a number obstructs anything, set or revise its grounding `label_position` (normalized top-left XY relative to the selected image/crop), then rerun annotate and preview. Choose the side with available space; do not reuse coordinates from another figure. For example, the RTC Cloud tab's left-side number can hide the neighboring Modbus Address label, so place it in verified empty space on the right instead. If automatic placement fails before a preview exists, view the source and supply an explicit empty position first; if no location fits, select a wider source region or report the unresolved target instead of disabling numbers.
5. A button's new outline must sit visibly outside its original border, so it cannot be mistaken for the button's native edge. The helper normally requests 6–10 source pixels of clear gap plus half the new stroke width, even if the button is gray and no colored frame is detected. When this would obstruct adjacent controls, use `button_gap_pixels` (integer 2–20) to choose a smaller, still visibly separate gap, then inspect again at the intended figure size. If a nearby existing colored frame is detected, leave the gap outside both that frame and the button.
6. Read `spacing` diagnostics. Inspect every reduced gap; a button with no available outside gap blocks annotation. Select a larger source crop or another suitable image, or revise inaccurate grounding. If no clear layout is possible, report the unresolved target instead of silently drawing on its border or hiding source content. Rerun previews after any position/spacing/source change and finish only after the source check is clear.

Button padding surrounds the union of the button and a matching colored frame, including frames drawn inside the button. It accounts for the actual Word stroke (including its minimum width) and keeps separate grounded targets' expanded outlines apart. The helper only knows grounded controls/outlines; the agent must still inspect other neighboring UI.

Previews share the Word generator's shape geometry, including rectangle strokes and number white-box extents. They are diagnostic rasters, not FAQ images; Word font rendering and raster rounding can differ. Never embed these PNGs, paint over the original, group the objects or disable required substep numbers to bypass an overlap. The DOCX still embeds the unchanged source screenshot/crop with independent native Word shapes.

For a nearby connected chromatic rectangle matching the grounded target, new outlines expand outside the existing frame. The requested clear gap is 1% of source width, bounded to 6–10 pixels, plus half the new stroke width. Spacing shrinks near image edges or another non-overlapping grounded control. For non-button targets, if no positive gap fits, retain the grounded box and record `space_unavailable`; no detected match leaves geometry unchanged. Buttons follow the required gap/blocking rules above. Number placement and color contrast use displayed geometry. Grounding coordinates and source pixels remain unchanged.

Frame detection checks connected colored pixels, rectangular side coverage and overlap with the target. It can miss broken, low-saturation or diagonal frames; it does not recognize every unrelated UI control. Inspect the source for `reduced_gap` or `space_unavailable` and adjust grounding/source selection or report limited space. Do not expand a target manually so far that it includes unrelated controls. Pixel gaps scale with the screenshot in Word.

Users can adjust rectangles/numbers through Word's Selection Pane. Image movement/resizing does not promise that separate annotations will follow. Manual edits do not synchronize to grounding; the user may export the edited Word file to PDF, and regeneration may overwrite the edits.

## Caption content and provenance

Below screenshots, retain only necessary operational or screen-state explanations and the required non-red annotation-color legend. Do not repeat the manual's PDF/printed page numbers, source filename, image ID/hash or QA/audit details. Put the manual title, relevant section and source page references together in Reference / Sources; preserve detailed page labels, source provenance, coordinates and evidence in workspace manifests/grounding. Explain unchanged source states rather than editing the source pixels or implying the requested input/action has already happened.

## Object editing and compatibility

Users can select `FAQ-<step>-box-<n>` or `FAQ-<step>-number-<n>` in Word's Selection Pane to move, resize or delete objects and edit number text. Keep screenshots, rectangles and numbers independent, unlocked and ungrouped. Existing outputs and manual edits remain untouched until regeneration is requested.

`run.py` passes the plan to `annotate.py`; standalone use must also provide `--plan`. Annotation metadata uses source image hashes and geometry. Old raster-annotation manifests must be regenerated. Document validation checks embedded pixels and native shape positions, style and text.
