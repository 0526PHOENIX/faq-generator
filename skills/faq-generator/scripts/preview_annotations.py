"""Draw source-check previews only; never embed these raster overlays in the FAQ."""
import argparse
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFont
from docx.shared import Pt
from common import read, write, sha
from editable_shapes import MODE, specs


def preview(annotations_path, profile_path, output):
    annotations = read(annotations_path)
    if annotations.get('annotation_mode') != MODE:
        raise ValueError('Expected editable Word annotation metadata')
    profile = read(profile_path)
    if annotations['style_sha256'] != sha(profile_path):
        raise ValueError('Annotation profile changed; rerun annotate before previewing')
    output = Path(output)
    # Keep diagnostics separate from the annotation manifest and source assets.
    protected = [annotations_path, profile_path, *[item['path'] for item in annotations['images']]]
    if output.resolve() in {Path(path).resolve().parent for path in protected}:
        raise ValueError('Choose a separate source-check preview directory')
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for index, item in enumerate(annotations['images'], 1):
        if sha(item['path']) != item['sha256']:
            raise ValueError('Source image hash mismatch')
        with Image.open(item['path']) as original:
            image = original.convert('RGB')
        width, height = image.size
        if (width, height) != (item['width'], item['height']):
            raise ValueError('Source image dimensions changed')
        draw = ImageDraw.Draw(image)
        figure_width = int(Pt(profile['image_width_pt']))
        figure_height = max(1, round(figure_width * height / width))
        scale_x, scale_y = width / figure_width, height / figure_height
        # Use the same EMU shape specifications as DOCX generation. In
        # particular Word uses width/height, not the pixel-index width-1.
        for spec in specs(item, figure_width, figure_height, profile['annotation']):
            rect = [round(spec['x']*scale_x),round(spec['y']*scale_y),
                    round((spec['x']+spec['cx'])*scale_x),round((spec['y']+spec['cy'])*scale_y)]
            color = '#' + spec['color']
            if spec['kind'] == 'box':
                line = max(1, round(spec['line']*scale_x))
                pixels = [v + (-(line//2) if i < 2 else line//2) for i,v in enumerate(rect)]
                draw.rectangle(pixels, outline=color, width=line)
                continue
            # PIL's right/bottom are inclusive; Word white-box sizes are not.
            rect[2] -= 1
            rect[3] -= 1
            draw.rectangle(rect, fill='white')
            font = ImageFont.load_default(size=max(1,round(spec['font_halfpoints']*6350*scale_x)))
            text = spec['text']
            ink = draw.textbbox((0,0), text, font=font)
            x = (rect[0]+rect[2]-(ink[2]-ink[0]))/2 - ink[0]
            y = (rect[1]+rect[3]-(ink[3]-ink[1]))/2 - ink[1]
            draw.text((x,y), text, font=font, fill=color)
        path = output / f'figure-{index:03d}.png'
        if path.resolve() == Path(item['path']).resolve():
            raise ValueError('Preview must not overwrite a source image')
        image.save(path)
        records.append(dict(step_id=item['step_id'], image_id=item['image_id'],
                            source=item['path'], source_sha256=item['sha256'],
                            path=path.as_posix(), sha256=sha(path),
                            has_numbers=bool(item.get('labels')),
                            has_buttons=any(box.get('target_type') == 'button' for box in item['boxes'])))
    manifest = output / 'manifest.json'
    write(manifest, dict(purpose='source_annotation_inspection_only',
                         annotations_sha256=sha(annotations_path), images=records,
                         note='Inspect all number white boxes and button gaps against source text/controls. Word font rendering may differ.'))
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('annotations')
    parser.add_argument('--profile', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        print(preview(args.annotations, args.profile, args.output))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
