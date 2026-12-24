"""Render a source page for agent inspection, then register an agent-selected crop."""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import pymupdf
from PIL import Image
from common import bbox, read, write, sha, log, source_pdf


def check_preview(data):
    """Reject incomplete/corrupted geometry before writing any crop pixels."""
    if not isinstance(data, dict):
        raise ValueError('Source page preview receipt must be an object')
    for key in ('path', 'sha256', 'source_sha256'):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f'Invalid source page preview {key}')
    for key in ('page', 'dpi', 'width', 'height'):
        if type(data.get(key)) is not int or data[key] <= 0:
            raise ValueError(f'Invalid source page preview {key}')
    if not 72 <= data['dpi'] <= 300 or type(data.get('rotation')) is not int or data['rotation'] not in (0,90,180,270):
        raise ValueError('Invalid source page preview DPI/rotation')
    rect = data.get('page_rect_pt')
    if (not isinstance(rect, list) or len(rect) != 4
            or any(isinstance(v, bool) or not isinstance(v, (int,float)) or not math.isfinite(v) for v in rect)
            or rect[0] >= rect[2] or rect[1] >= rect[3]):
        raise ValueError('Invalid source page preview rectangle')
    return data


def source_page(manifest_path, number):
    manifest = read(manifest_path)
    if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= len(manifest['pages']):
        raise ValueError('Page must be a physical PDF page number starting at 1')
    source_pdf(manifest, manifest_path)
    return manifest, manifest['pages'][number - 1]


def render_page(manifest_path, number, dpi=144):
    manifest, page_info = source_page(manifest_path, number)
    if isinstance(dpi, bool) or not isinstance(dpi, int) or not 72 <= dpi <= 300:
        raise ValueError('DPI must be an integer from 72 to 300')
    folder = Path(manifest_path).parent / 'page_previews'
    path = folder / f'page-{number:04d}-{dpi}.png'
    receipt = path.with_suffix('.json')
    expected = dict(source_sha256=manifest['source_sha256'], page=number, dpi=dpi)
    if path.is_file() and receipt.is_file():
        try:
            saved = check_preview(read(receipt))
        except (OSError, ValueError):
            saved = {}
        required = ('path', 'sha256', 'page_label', 'width', 'height', 'page_rect_pt', 'rotation')
        if (isinstance(saved, dict) and all(key in saved for key in required)
                and isinstance(saved['path'], str)
                and all(saved.get(k) == v for k, v in expected.items())
                and Path(saved['path']).resolve() == path.resolve() and saved['sha256'] == sha(path)):
            with Image.open(path) as image:
                if image.size == (saved['width'], saved['height']):
                    return receipt
    folder.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(source_pdf(manifest, manifest_path)) as doc:
        page = doc[number - 1]
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        pix.save(path)
        data = dict(**expected, path=path.as_posix(), sha256=sha(path),
                    page_label=page_info['page_label'], width=pix.width, height=pix.height,
                    page_rect_pt=list(page.rect), rotation=page.rotation)
    write(receipt, data)
    log(folder / 'events.jsonl', 'source_page_rendered', preview=data)
    return receipt


def crop_region(manifest_path, preview_path, region, reason):
    """Crop the exact preview the agent viewed; keep the base extraction unchanged."""
    region = bbox(region)
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError('Record why extracted candidates were unsuitable and why this region was selected')
    preview = check_preview(read(preview_path))
    manifest, page_info = source_page(manifest_path, preview['page'])
    if preview['source_sha256'] != manifest['source_sha256'] or sha(preview['path']) != preview['sha256']:
        raise ValueError('Source page preview is stale or changed; render and inspect it again')
    with Image.open(preview['path']) as image:
        if list(image.size) != [preview['width'], preview['height']]:
            raise ValueError('Source page preview dimensions changed')
        width, height = image.size
        # PIL bounds are exclusive at the right/bottom; use this same recorded
        # pixel box for provenance and output so there is no second rendering.
        pixels = [round(v * (width if i % 2 == 0 else height)) for i, v in enumerate(region)]
        if pixels[0] >= pixels[2] or pixels[1] >= pixels[3]:
            raise ValueError('Crop collapses at this preview resolution')
        token = hashlib.sha256(json.dumps([preview['sha256'], pixels]).encode('ascii')).hexdigest()[:16]
        image_id = f'p{preview["page"]:04d}-crop-{token}'
        path = Path(manifest_path).parent / 'images' / f'{image_id}.png'
        path.parent.mkdir(parents=True, exist_ok=True)
        image.crop(pixels).save(path)
    page_rect = preview['page_rect_pt']
    page_width, page_height = page_rect[2] - page_rect[0], page_rect[3] - page_rect[1]
    effective = [v / (width if i % 2 == 0 else height) for i, v in enumerate(pixels)]
    item = dict(id=image_id, path=path.as_posix(), page=preview['page'], page_label=page_info['page_label'],
                bbox_pdf=[page_rect[i % 2] + v * (page_width if i % 2 == 0 else page_height) for i, v in enumerate(effective)],
                width=pixels[2] - pixels[0], height=pixels[3] - pixels[1], sha256=sha(path),
                source_sha256=manifest['source_sha256'], extraction='agent_page_crop',
                crop_bbox_normalized=region, crop_bbox_pixels=pixels,
                preview=dict(path=preview['path'], sha256=preview['sha256'], dpi=preview['dpi'],
                             width=width, height=height, rotation=preview['rotation']),
                selection_rationale=reason.strip())
    # A crop is an additional candidate, not a replacement for existing images
    # or Markdown. Existing retrieval and cache behavior remain unchanged.
    prior = next((im for im in manifest['images'] if im['id'] == image_id), None)
    if prior != item:
        manifest['images'] = [im for im in manifest['images'] if im['id'] != image_id] + [item]
        if image_id not in page_info['images']:
            page_info['images'].append(image_id)
        write(manifest_path, manifest)
        log(Path(manifest_path).parent / 'events.jsonl', 'source_region_registered', image=item)
    return item


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    render = actions.add_parser('render', help='Render a physical source page for agent inspection')
    render.add_argument('manifest')
    render.add_argument('--page', type=int, required=True)
    render.add_argument('--dpi', type=int, default=144)
    crop = actions.add_parser('crop', help='Crop an inspected preview and register it as a source candidate')
    crop.add_argument('manifest')
    crop.add_argument('--preview', required=True, help='JSON receipt returned by render')
    crop.add_argument('--bbox', type=float, nargs=4, required=True, metavar=('X0', 'Y0', 'X1', 'Y1'))
    crop.add_argument('--reason', required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == 'render':
            receipt = render_page(args.manifest, args.page, args.dpi)
            print(json.dumps(dict(receipt=receipt.as_posix(), **read(receipt)), ensure_ascii=False))
        else:
            print(json.dumps(crop_region(args.manifest, args.preview, args.bbox, args.reason), ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
