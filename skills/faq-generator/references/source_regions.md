# Source-page preview and crop fallback

Use only when extracted image candidates are absent or unsuitable. Do not render final FAQ pages or enable quality validation for this source-retrieval fallback.

1. Search source text/Markdown and inspect extracted candidate images first. Locate the relevant physical PDF page (1-based; printed labels may differ).
2. Render just that source page using the checked Skill interpreter:

   ```text
   PYTHON SKILL/scripts/source_region.py render MANIFEST --page 65
   ```

   The result gives a preview PNG `path` and JSON `receipt`. View the PNG with the host's image tool. Default rendering is 144 DPI; `--dpi` accepts 72–300 if another resolution is needed. This command does not add images to the source manifest.
3. The agent selects a rectangle after viewing the full page. Use normalized XYXY relative to the entire preview: `[x_min, y_min, x_max, y_max]`, between 0 and 1. Retain necessary UI labels and context; exclude unrelated panels. Do not ask users for coordinates unless the visual target is genuinely ambiguous.
4. Crop the exact inspected preview and record why extracted images were unsuitable and why this region was chosen:

   ```text
   PYTHON SKILL/scripts/source_region.py crop MANIFEST --preview PREVIEW_RECEIPT --bbox 0.10 0.20 0.90 0.80 --reason "Extracted candidates omit the panel; this region contains the controls required by the solution."
   ```

   Substitute actual paths, page, bounds and rationale; the numbers above are examples, not preset coordinates. Quote paths for the current shell. Paths resolve from the user workspace.
5. View the resulting crop, confirm that the required target and context remain visible, then use its returned `id` as the grounding `image_id`. Annotation boxes are normalized against the **crop**, not the full page. If unsuitable, select another region/page or record an unresolved target.

The helper adds a candidate to the existing source manifest and the corresponding page's `images` list. Search results can then return it through the normal retrieval path. Existing extracted images, Markdown and source PDF stay unchanged. Registered crops survive normal parser cache hits and legacy text-cache upgrades. Adding an unused crop does not rebuild another case's annotations/document. Missing or damaged optional crops do not block base-cache reuse; choosing such a crop still fails the selected-image checks. Render/crop again to restore it, or choose another image. Changed source PDFs or damaged original extraction/text caches still block reuse.

Provenance includes the source PDF hash, physical page/label, requested normalized rectangle, actual pixel crop bounds, page rectangle in PDF points, full-page preview path/hash/DPI/dimensions/rotation, crop dimensions/hash and selection rationale. For rotated pages, `bbox_pdf` is expressed in displayed page coordinates after rotation (`page.rect`); pixel bounds identify the exact crop of the preview. Rounded pixel edges are authoritative.

Cropping does not repaint UI, insert labels, improve blurry source detail or perform OCR. Preview/source changes invalidate cropping until the current page is rendered and inspected again. The helper checks the receipt and hashes; it cannot prove that the agent actually viewed the image or selected the right control.
