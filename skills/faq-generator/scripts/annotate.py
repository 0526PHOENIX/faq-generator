"""Prepare unchanged screenshots and editable Word geometry; number explicit substeps only."""
import argparse
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from common import read, write, sha, bbox, log, check_plan, annotation_boxes, source_manifest_sha
from editable_shapes import MODE, check_screenshot_height
from annotation_colors import select_color
from annotation_spacing import spaced_boxes
from sample_layout import validate_annotation_settings


def intersects(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def number_labels(width, height, boxes, rectangles, style, image_width_pt=None):
    """Measure text-box positions without altering or saving screenshot pixels."""
    font_pixels = max(12, round(width * style.get('label_size_fraction', .025)))
    font = ImageFont.load_default(size=font_pixels)
    draw = ImageDraw.Draw(Image.new('RGB', (width, height)))
    gap = max(2, max(1, round(style['width_fraction'] * width)) * 2)
    stroke_half = max(.5,width*style['width_fraction']/2,
                      width*.75/image_width_pt/2 if image_width_pt is not None else .5)
    gap = max(gap,math.ceil(stroke_half))
    pad = math.ceil(stroke_half)
    occupied = [(rect[0]-pad,rect[1]-pad,rect[2]+pad,rect[3]+pad) for rect in rectangles]
    labels = []
    for box, rect in zip(boxes, rectangles):
        if 'sequence' not in box:
            continue
        ink = draw.textbbox((0, 0), str(box['sequence']), font=font)
        w = max(ink[2] - ink[0] + 8, round(font_pixels * .9))
        h = max(ink[3] - ink[1] + 4, math.ceil(font_pixels * 1.6))
        anchor = box.get('label_position')
        if anchor is not None:
            if (not isinstance(anchor, list) or len(anchor) != 2
                    or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1 for v in anchor)):
                raise ValueError('label_position must be a normalized XY pair')
            candidates = [(round(anchor[0] * (width-1)), round(anchor[1] * (height-1)))]
        else:
            candidates = [(rect[0]-w-gap, rect[1]), (rect[2]+gap, rect[1]),
                          (rect[0], rect[1]-h-gap), (rect[0], rect[3]+gap)]
        for x, y in candidates:
            badge = (x, y, x+w-1, y+h-1)
            if (x >= 0 and y >= 0 and badge[2] < width and badge[3] < height
                    and not any(intersects(badge, other) for other in occupied)):
                break
        else:
            raise ValueError('No clear space for substep number; provide a label_position or revise the source crop')
        occupied.append(badge)
        labels.append(dict(sequence=box['sequence'], substep_id=box['substep_id'],
                           bbox_pixels=list(badge), font_size_pixels=font_pixels))
    return labels


def annotate(manifest_path, grounding_path, style_path, output, plan_path=None):
    manifest, grounding, profile = read(manifest_path), read(grounding_path), read(style_path)
    validate_annotation_settings(profile.get('annotation'))
    plan = check_plan(read(plan_path)) if plan_path else None
    steps = {step['id']: step for step in plan['steps']} if plan else {}
    if plan and [entry['step_id'] for entry in grounding['steps']] != list(steps):
        raise ValueError('Grounding steps must match plan order')
    images = {image['id']: image for image in manifest['images']}
    # A source image either has pre-existing red frames or it does not. A
    # reviewed correction applies to every use of those same source bytes.
    red_frame_overrides = {}
    for entry in grounding['steps']:
        if 'has_existing_red_frame' not in entry:
            continue
        judgement = entry['has_existing_red_frame']
        if not isinstance(judgement,bool):
            raise ValueError('has_existing_red_frame must be a boolean or omitted')
        if not isinstance(entry.get('rationale'),str) or not entry['rationale'].strip():
            raise ValueError('A red-frame override requires a visual rationale based on the original source')
        key = images[entry['image_id']]['sha256']
        if key in red_frame_overrides and red_frame_overrides[key] != judgement:
            raise ValueError('Conflicting red-frame judgements for the same source image')
        red_frame_overrides[key] = judgement
    output = Path(output)
    destination = output / 'manifest.json'
    payload = dict(schema_version=1, annotator_version=4, annotation_mode=MODE,
                   source_sha256=manifest['source_sha256'],
                   manifest_sha256=source_manifest_sha(manifest_path, {entry['image_id'] for entry in grounding['steps']}),
                   grounding_sha256=sha(grounding_path), style_sha256=sha(style_path),
                   plan_sha256=sha(plan_path) if plan_path else None, images=[])
    seen = set()
    for entry in grounding['steps']:
        if entry['step_id'] in seen:
            raise ValueError('Duplicate grounding step')
        seen.add(entry['step_id'])
        if entry.get('status') != 'grounded' or entry.get('coordinate_format') != 'normalized_xyxy' or not entry.get('boxes'):
            raise ValueError('Unresolved or unsupported grounding')
        source = images[entry['image_id']]
        # Standalone annotation-only callers may supply just annotation style.
        # Production requires the complete v2 profile and always preflights.
        if all(key in profile for key in ('image_width_pt','page_size_pt','margins_pt')):
            check_screenshot_height(source['path'],profile)
        if sha(source['path']) != source['sha256']:
            raise ValueError('Source image hash mismatch')
        with Image.open(source['path']) as image:
            width, height = image.size
        boxes = annotation_boxes(entry, steps.get(entry['step_id']))
        rectangles = []
        for box in boxes:
            x0, y0, x1, y1 = bbox(box['bbox'])
            if not box.get('target_description'):
                raise ValueError('Target description required')
            pixels = [round(x0*(width-1)), round(y0*(height-1)), round(x1*(width-1)), round(y1*(height-1))]
            if pixels[0] >= pixels[2] or pixels[1] >= pixels[3]:
                raise ValueError('Box collapses at this image resolution')
            rectangles.append(pixels)
        item = dict(step_id=entry['step_id'], image_id=source['id'], annotation_mode=MODE,
                    path=source['path'], sha256=source['sha256'], source_image_sha256=source['sha256'],
                    width=width, height=height, page=source['page'], boxes=boxes)
        with Image.open(source['path']) as image:
            item['display_bboxes'], item['spacing'] = spaced_boxes(image, boxes, profile['annotation']['width_fraction'], profile.get('image_width_pt'))
        if any(box.get('target_type') == 'button' and detail['status'] == 'space_unavailable'
               for box, detail in zip(boxes, item['spacing'])):
            raise ValueError('No outside gap for button annotation; choose a larger source crop or revise grounding')
        rectangles = [[round(v*(width-1 if i%2 == 0 else height-1)) for i,v in enumerate(rect)]
                      for rect in item['display_bboxes']]
        if any('sequence' in box for box in boxes):
            item['labels'] = number_labels(width, height, boxes, rectangles, profile['annotation'], profile.get('image_width_pt'))
        with Image.open(source['path']) as image:
            displayed = [dict(box, bbox=rect) for box,rect in zip(boxes,item['display_bboxes'])]
            item['color_selection'] = select_color(image, displayed, item.get('labels', []), profile['annotation']['color'], red_frame_overrides.get(source['sha256']))
        item['color'] = item['color_selection']['color']
        if item['color_selection']['needs_visual_review']:
            log(output / 'events.jsonl', 'annotation_color_review_needed',
                image_id=source['id'], step_id=entry['step_id'], **item['color_selection'])
        payload['images'].append(item)
    try:
        cached = read(destination)
    except (OSError, ValueError):
        cached = None
    if cached == payload:
        log(output / 'events.jsonl', 'annotation_cache_hit', manifest=str(destination))
        return destination
    write(destination, payload)
    log(output / 'events.jsonl', 'annotate_complete', images=len(payload['images']))
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ('manifest', 'grounding', 'style', 'plan'):
        parser.add_argument('--' + argument, required=True)
    parser.add_argument('--output', default='workspace/annotations')
    args = parser.parse_args()
    print(annotate(args.manifest, args.grounding, args.style, args.output, args.plan))
