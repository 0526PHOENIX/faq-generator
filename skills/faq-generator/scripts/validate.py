"""Mechanical checks plus explicit, artifact-bound visual review gates."""


"""
========================================================================================================================
Package
========================================================================================================================
"""
import argparse
import hashlib
from pathlib import Path
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from zipfile import BadZipFile
from lxml.etree import XMLSyntaxError
import pymupdf
from common import read, write, sha, bbox, check_generation_inputs, annotation_boxes, check_sample_request, source_pdf
from export_document import verify_export, WORD_RENDERERS
from operations import check_operation_inventory, check_operation_review
from editable_shapes import check_overlays, MODE, screenshot_images, check_screenshot_height
from table_properties import has_table_properties, table_style_errors, STYLE_VERSION


"""
========================================================================================================================
Check Inputs and Annotations
========================================================================================================================
"""
def _check_inputs(config, source, plan, grounding, annotations, errors, config_path=None):

    if annotations.get('annotation_mode') != MODE:
        errors.append('Expected editable Word annotation metadata')
    check_generation_inputs(config, config_path)
    check_operation_inventory(plan)
    check_sample_request(config, config_path)
    if config.get('pdf_required', False):
        errors.extend(verify_export(config['document'], config['pdf'], config['export_receipt']))

    # Solution/request consistency is checked by the production contract above.
    source_pdf(source, config['manifest'])
    if sha(config['source']) != source['source_sha256']:
        errors.append('Original source PDF changed')

    # Step Order and Annotation Provenance
    images = {im['id']: im for im in source['images']}
    step_ids = [s['id'] for s in plan['steps']]
    if [s['step_id'] for s in grounding['steps']] != step_ids or [s['step_id'] for s in annotations['images']] != step_ids:
        errors.append('Grounding/annotation step order differs from plan')
    if (
        annotations['source_sha256'] != source['source_sha256']
        or annotations['grounding_sha256'] != sha(config['grounding'])
        or annotations['style_sha256'] != sha(config['profile'])
        or annotations.get('plan_sha256') != sha(config['plan'])
    ):
        errors.append('Annotation inputs changed')
    for item, entry in zip(annotations['images'], grounding['steps']):
        step = next((s for s in plan['steps'] if s['id'] == entry['step_id']), {})
        expected_boxes = annotation_boxes(entry, step)
        image = images[item['image_id']]
        if item['image_id'] != entry['image_id'] or item['boxes'] != expected_boxes:
            errors.append('Grounding and annotation differ')
        if (
            sha(image['path']) != image['sha256']
            or image['sha256'] != item['source_image_sha256']
            or image['source_sha256'] != source['source_sha256']
        ):
            errors.append('Image provenance mismatch')
        if sha(item['path']) != item['sha256']:
            errors.append('Annotated image changed')
        if entry['status'] != 'grounded' or entry['coordinate_format'] != 'normalized_xyxy' or not entry['boxes']:
            errors.append('Unresolved grounding')
        if len(item.get('labels', [])) != sum('sequence' in box for box in expected_boxes):
            errors.append('Step number labels are missing')
        for box in entry['boxes']:
            bbox(box['bbox'])
    return step_ids


"""
========================================================================================================================
Check Generated Document
========================================================================================================================
"""
def _check_document(config, plan, annotations, step_ids, errors):

    # Document Language and Step Order
    try:
        doc = Document(config['document'])
    except (PackageNotFoundError, BadZipFile, XMLSyntaxError, KeyError, ValueError, OSError) as error:
        raise ValueError(f"Cannot read DOCX '{config['document']}': {error}. Restore a backup or regenerate the document.") from error
    from sample_layout import validate_profile
    validate_profile(read(config['profile']))
    if config.get('output_language') and doc.core_properties.language != config['output_language']:
        errors.append('DOCX language metadata differs from the requested language')
    text = '\n'.join(''.join(p.xpath('.//w:t/text()')) for p in doc.element.xpath('.//w:body//w:p'))
    actions = [action for step in plan['steps'] for action in [step, *step.get('substeps', [])]]
    # Search forward so a repeated instruction in another parent remains valid.
    positions, cursor = [], 0
    for action in actions:
        position = text.find(action['instruction'], cursor)
        positions.append(position)
        if position >= 0:
            cursor = position + len(action['instruction'])
    if any(p < 0 for p in positions) or positions != sorted(positions):
        errors.append('Document steps missing or out of order')
    profile=read(config['profile'])
    from sample_layout import header_alignment_matches
    if not header_alignment_matches(doc,profile):
        errors.append('Document header alignment differs from the reviewed sample')
    screenshots=screenshot_images(doc,profile)
    if len(screenshots) != len(step_ids):
        errors.append('Document screenshot count differs from plan')

    # Embedded Screenshot Hashes
    for shape, item in zip(screenshots, annotations['images']):
        check_screenshot_height(item['path'],profile)
        available=profile['page_size_pt'][1]-sum(profile['margins_pt'][:2])
        if shape.height.pt+2>available:
            errors.append('Document screenshot exceeds page content height')
        embed = shape._inline.graphic.graphicData.pic.blipFill.blip.embed
        if hashlib.sha256(doc.part.related_parts[embed].blob).hexdigest() != item['sha256']:
            errors.append('Embedded screenshot differs from original source')

    check_overlays(doc, annotations, read(config['profile']), errors)

    # Document Receipt and Page Size
    from records import record_path
    receipt = read(config.get('document_receipt') or record_path(config['document'], '.manifest.json'))
    if receipt.get('generator_version')!=5 or receipt.get('layout_version')!=2:errors.append('Document was not generated by the unified v2 sample renderer')
    if has_table_properties(profile):
        if receipt.get('table_style_version')!=STYLE_VERSION:
            errors.append('Table styling receipt is missing or stale')
        errors.extend(table_style_errors(doc,profile,len(step_ids)))
    if profile.get('layout') is not None:
        from sample_layout import validate_profile, decorative_assets, table_count, screenshot_alignment
        validate_profile(profile)
        if receipt.get('screenshot_alignment','center')!=screenshot_alignment(profile):errors.append('Screenshot alignment receipt differs from the reviewed sample layout')
        if receipt.get('sample_sha256')!=sha(profile['sample']):errors.append('Layout sample receipt changed')
        expected_assets=decorative_assets(profile)
        actual_assets={im._inline.docPr.get('name'):hashlib.sha256(doc.part.related_parts[im._inline.graphic.graphicData.pic.blipFill.blip.embed].blob).hexdigest()
                       for im in doc.inline_shapes if not im._inline.docPr.get('name','').startswith('FAQSource-')}
        if actual_assets!=expected_assets:errors.append('Sample layout decorative images changed')
        if len(doc.tables)!=table_count(profile['layout']['blocks'],len(plan['steps'])):errors.append('Sample layout table count changed')
    inputs = (
        ('plan', config['plan']),
        ('annotated_manifest', config['annotations']),
        ('profile', config['profile']),
        ('template', config['template']),
        ('output', config['document']),
    )
    for name, path in inputs:
        if receipt[name + '_sha256'] != sha(path):
            errors.append(f'Document input/output changed: {name}')
    profile = read(config['profile'])
    section = doc.sections[0]
    if any(abs(actual.pt - expected) > 0.1 for actual, expected in zip((section.page_width, section.page_height), profile['page_size_pt'])):
        errors.append('Page size differs from template profile')


"""
========================================================================================================================
Check Visual Review
========================================================================================================================
"""
def _check_review(config, errors, pending):

    # Visual and Content Review
    review_path = config.get('review')
    if not review_path or not Path(review_path).exists():
        pending.append('Codex visual/content review not recorded')
        return

    review = read(review_path)
    if not isinstance(review,dict):
        raise ValueError('Visual review must be an object')
    for key in ('document', 'plan', 'grounding', 'profile'):
        if review.get(key + '_sha256') != sha(config[key]):
            errors.append(f'Visual review is stale: {key}')
    gates = ['solution_fidelity', 'target_accuracy', 'layout', 'template_fidelity', 'operation_fidelity']
    if config.get('output_language'):
        gates.append('language_fidelity')
    for gate in gates:
        if review.get(gate) != 'pass':
            pending.append(f'Review gate not passed: {gate}')
    check_operation_review(read(config['plan']), review, errors, pending)
    if not review.get('rendered_pages'):
        pending.append('No rendered pages inspected')

    # Rendered Page Provenance
    render = read(review['render_manifest'])
    export = read(review['export_receipt'])
    if not isinstance(render,dict) or not isinstance(export,dict):
        raise ValueError('Render manifest and export receipt must be objects')
    errors.extend(verify_export(config['document'], export.get('pdf',''), review['export_receipt']))
    if (
        export.get('renderer') not in WORD_RENDERERS
        or export['document_sha256'] != sha(config['document'])
        or export['pdf_sha256'] != sha(export['pdf'])
        or render['pdf_sha256'] != export['pdf_sha256']
    ):
        errors.append('DOCX/PDF render receipt is stale')
    if config.get('pdf_required') and Path(config['pdf']).is_file() and render['pdf_sha256'] != sha(config['pdf']):
        errors.append('Delivered PDF differs from the visually reviewed DOCX export')
    if review['rendered_pages'] != render['pages']:
        errors.append('Not all rendered pages were reviewed')
    pages=render['pages']
    if not isinstance(pages,list) or any(not isinstance(p,dict) for p in pages):
        raise ValueError('Rendered pages must be a list of page records')
    try:
        with pymupdf.open(export['pdf']) as pdf:
            if not pdf.is_pdf:raise ValueError('Reviewed PDF is unreadable: expected PDF format')
            if pdf.needs_pass:raise ValueError('Reviewed PDF requires a password')
            actual_count=len(pdf)
    except (pymupdf.FileDataError,pymupdf.EmptyFileError) as error:
        raise ValueError('Reviewed PDF is unreadable: '+str(error)) from error
    if len(pages)!=actual_count or actual_count==0:
        errors.append('Rendered page count differs from the actual PDF')
    paths=[str(Path(p['path']).resolve()) for p in pages]
    if len(set(paths))!=len(paths):errors.append('Duplicate rendered page paths')
    if any('page' in p for p in pages) and (any(type(p.get('page')) is not int for p in pages)
            or [p.get('page') for p in pages]!=list(range(1,actual_count+1))):
        errors.append('Rendered physical page numbers are missing, duplicated or out of order')
    for page in review.get('rendered_pages', []):
        if not Path(page['path']).exists() or sha(page['path']) != page['sha256']:
            errors.append('Rendered page review is stale')


"""
========================================================================================================================
Validate FAQ Output
========================================================================================================================
"""
def validate(config, config_path=None):

    errors, pending, checks = [], [], []
    try:
        source, plan, grounding, annotations = [read(config[key]) for key in ('manifest', 'plan', 'grounding', 'annotations')]
        step_ids = _check_inputs(config, source, plan, grounding, annotations, errors, config_path)
        _check_document(config, plan, annotations, step_ids, errors)
        checks = ['solution evidence', 'operation decomposition and binding', 'step order', 'image provenance and hashes', 'normalized geometry', 'embedded image count', 'editable Word shapes', 'document receipt', 'page size']
        _check_review(config, errors, pending)
    except (KeyError, ValueError, OSError, TypeError) as error:
        errors.append(str(error))
    return dict(
        status  = 'failed' if errors else 'review_required' if pending else 'passed',
        checks  = checks,
        errors  = errors,
        pending = pending,
    )


"""
========================================================================================================================
Main Function
========================================================================================================================
"""
if __name__ == '__main__':

    cli = argparse.ArgumentParser(description = __doc__)
    cli.add_argument('config')
    cli.add_argument('--output', required = True)
    args = cli.parse_args()
    report = validate(read(args.config), args.config)
    write(args.output, report)
    print(report)
    raise SystemExit(0 if report['status'] == 'passed' else 2)
