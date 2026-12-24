"""Independent Word rectangles/text boxes over an inline, unmodified screenshot.

Shapes are anchored to the picture paragraph and positioned from its text column.
They deliberately have no group, canvas, or locks tying them to the image.
"""
import re
from lxml import etree
from docx.shared import Pt
from common import bbox
from PIL import Image

NS = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'wp': 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'wps': 'http://schemas.microsoft.com/office/word/2010/wordprocessingShape',
}
MODE = 'editable_word_shapes'


def check_screenshot_height(path, profile):
    """Reject a too-tall inline object before changing annotations or outputs."""
    with Image.open(path) as image:
        height_pt=profile['image_width_pt']*image.height/image.width
    available=profile['page_size_pt'][1]-sum(profile['margins_pt'][:2])
    if height_pt+2>available:
        raise ValueError('Screenshot exceeds page content height; select a suitable source crop or reduce image_width_pt and regenerate annotations/previews')


def element(tag, parent=None, **attributes):
    prefix, local = tag.split(':')
    node = etree.Element(f'{{{NS[prefix]}}}{local}', nsmap=NS if parent is None else None)
    for key, value in attributes.items():
        if ':' in key:
            p, attr = key.split(':')
            key = f'{{{NS[p]}}}{attr}'
        node.set(key, str(value))
    if parent is not None:
        parent.append(node)
    return node


def specs(item, width, height, annotation):
    """Return image-local geometry in EMU, independent of Word page layout."""
    result = []
    color = item.get('color', annotation['color']).lstrip('#').upper()
    if not re.fullmatch('[0-9A-F]{6}', color):
        raise ValueError('Expected a six-digit annotation color')
    line = max(int(Pt(.75)), round(width * annotation['width_fraction']))
    for index, box in enumerate(item['boxes'], 1):
        x0, y0, x1, y1 = bbox(item.get('display_bboxes', [b['bbox'] for b in item['boxes']])[index-1])
        result.append(dict(name=f'FAQ-{item["step_id"]}-box-{index}', kind='box',
                           x=round(x0 * width), y=round(y0 * height),
                           cx=max(1, round((x1-x0) * width)), cy=max(1, round((y1-y0) * height)),
                           color=color, line=line, description=box['target_description']))
    source_width, source_height = item['width'], item['height']
    for index, label in enumerate(item.get('labels', []), 1):
        x0, y0, x1, y1 = label['bbox_pixels']
        result.append(dict(name=f'FAQ-{item["step_id"]}-number-{index}', kind='number',
                           x=round(x0 / source_width * width), y=round(y0 / source_height * height),
                           cx=max(1, round((x1-x0+1) / source_width * width)),
                           cy=max(1, round((y1-y0+1) / source_height * height)),
                           color=color, line=0, text=str(label['sequence']),
                           font_halfpoints=max(2, round(label['font_size_pixels'] * width / source_width / 6350)),
                           description=f'Substep {label["sequence"]}: {label["substep_id"]}'))
    return result


def anchor_shape(spec, drawing_id, left):
    drawing = element('w:drawing')
    anchor = element('wp:anchor', drawing, distT=0, distB=0, distL=0, distR=0,
                     simplePos=0, relativeHeight=251658240+drawing_id,
                     behindDoc=0, locked=0, layoutInCell=1, allowOverlap=1)
    element('wp:simplePos', anchor, x=0, y=0)
    horizontal = element('wp:positionH', anchor, relativeFrom='column')
    element('wp:posOffset', horizontal).text = str(left + spec['x'])
    vertical = element('wp:positionV', anchor, relativeFrom='paragraph')
    element('wp:posOffset', vertical).text = str(spec['y'])
    element('wp:extent', anchor, cx=spec['cx'], cy=spec['cy'])
    element('wp:effectExtent', anchor, l=0, t=0, r=0, b=0)
    element('wp:wrapNone', anchor)
    element('wp:docPr', anchor, id=drawing_id, name=spec['name'], descr=spec['description'])
    element('wp:cNvGraphicFramePr', anchor)
    graphic = element('a:graphic', anchor)
    data = element('a:graphicData', graphic, uri=NS['wps'])
    shape = element('wps:wsp', data)
    element('wps:cNvSpPr', shape, **({'txBox': 1} if spec['kind'] == 'number' else {}))
    properties = element('wps:spPr', shape)
    transform = element('a:xfrm', properties)
    element('a:off', transform, x=0, y=0)
    element('a:ext', transform, cx=spec['cx'], cy=spec['cy'])
    geometry = element('a:prstGeom', properties, prst='rect')
    element('a:avLst', geometry)
    if spec['kind'] == 'number':
        element('a:srgbClr', element('a:solidFill', properties), val='FFFFFF')
        element('a:noFill', element('a:ln', properties))
        content = element('w:txbxContent', element('wps:txbx', shape))
        para = element('w:p', content)
        ppr = element('w:pPr', para)
        element('w:spacing', ppr, **{'w:before': 0, 'w:after': 0})
        element('w:jc', ppr, **{'w:val': 'center'})
        run = element('w:r', para)
        rpr = element('w:rPr', run)
        element('w:rFonts', rpr, **{'w:ascii': 'Arial', 'w:hAnsi': 'Arial'})
        element('w:b', rpr)
        element('w:color', rpr, **{'w:val': spec['color']})
        element('w:sz', rpr, **{'w:val': spec['font_halfpoints']})
        element('w:t', run).text = spec['text']
    else:
        element('a:noFill', properties)
        line = element('a:ln', properties, w=spec['line'])
        element('a:srgbClr', element('a:solidFill', line), val=spec['color'])
        element('a:prstDash', line, val='solid')
    body = element('wps:bodyPr', shape, rot=0, vert='horz', wrap='none',
                   lIns=0, tIns=0, rIns=0, bIns=0, anchor='ctr')
    element('a:noAutofit', body)
    return drawing


def add_screenshot(doc, paragraph, item, profile):
    """Insert original pixels and separate editable overlays; return geometry receipt."""
    if item.get('annotation_mode') != MODE:
        raise ValueError('This Skill requires editable annotation metadata')
    section = doc.sections[-1]
    check_screenshot_height(item['path'],profile)
    image = paragraph.add_run().add_picture(item['path'], width=Pt(profile['image_width_pt']))
    if profile.get('layout') is not None:
        image._inline.docPr.set('name','FAQSource-'+item['step_id'])
    section = doc.sections[-1]
    available = (Pt(profile['_container_width_pt']) if '_container_width_pt' in profile
                 else section.page_width - section.left_margin - section.right_margin)
    alignment=profile.get('_screenshot_align','center')
    left = (max(0,available-image.width) if alignment=='right'
            else 0 if alignment=='left' else max(0,(available-image.width)//2))
    paragraph.alignment = 0
    paragraph.paragraph_format.left_indent = left
    paragraph.paragraph_format.right_indent = 0
    paragraph.paragraph_format.space_before = 0
    paragraph.paragraph_format.space_after = 0
    paragraph.paragraph_format.line_spacing = 1
    # A small paragraph font avoids extra leading above the inline picture.
    paragraph.runs[0].font.size = Pt(1)
    overlays = specs(item, image.width, image.height, profile['annotation'])
    for spec in overlays:
        drawing_id = doc.part.next_id
        paragraph.add_run()._r.append(anchor_shape(spec, drawing_id, left))
    return dict(step_id=item['step_id'], width=image.width, height=image.height,
                left=left, shapes=overlays)


def check_overlays(doc, annotations, profile, errors):
    """Check separate native objects, their placement, style and editable number text."""
    anchors = doc.element.xpath('.//wp:anchor')
    anchors = [a for a in anchors if a.find('wp:docPr', NS).get('name', '').startswith('FAQ-')]
    actual = {a.find('wp:docPr', NS).get('name'): a for a in anchors}
    expected_names = []
    for image, item in zip(screenshot_images(doc,profile), annotations['images']):
        paragraph = image._inline.getparent().getparent().getparent()
        # wp:inline -> w:drawing -> w:r -> w:p
        indent = paragraph.find('w:pPr/w:ind', NS)
        left = int(indent.get(f'{{{NS["w"]}}}left', 0)) * 635 if indent is not None else 0
        for spec in specs(item, image.width, image.height, profile['annotation']):
            name = spec['name']
            expected_names.append(name)
            anchor = actual.get(name)
            if anchor is None:
                errors.append(f'Editable annotation missing: {name}')
                continue
            placement = (int(anchor.findtext('wp:positionH/wp:posOffset', namespaces=NS)),
                         int(anchor.findtext('wp:positionV/wp:posOffset', namespaces=NS)),
                         int(anchor.find('wp:extent', NS).get('cx')),
                         int(anchor.find('wp:extent', NS).get('cy')))
            if abs(placement[0] - left - spec['x']) > 635 or placement[1:] != (spec['y'], spec['cx'], spec['cy']):
                errors.append(f'Editable annotation position changed: {name}')
            if anchor.getparent().getparent().getparent() is not paragraph:
                errors.append(f'Editable annotation anchor changed: {name}')
            shape = anchor.find('.//wps:wsp', NS)
            if shape is None or anchor.get('locked') != '0':
                errors.append(f'Annotation is not an unlocked Word shape: {name}')
                continue
            if spec['kind'] == 'number':
                text = ''.join(node.text or '' for node in shape.findall('.//w:txbxContent//w:t', NS))
                if text != spec['text']:
                    errors.append(f'Editable step number changed: {name}')
                colors = shape.findall('.//w:txbxContent//w:rPr/w:color', NS)
                if not colors or any(node.get('{'+NS['w']+'}val') != spec['color'] for node in colors):
                    errors.append(f'Editable step number color changed: {name}')
            else:
                color = shape.find('wps:spPr/a:ln/a:solidFill/a:srgbClr', NS)
                line = shape.find('wps:spPr/a:ln', NS)
                if color is None or color.get('val') != spec['color'] or int(line.get('w', 0)) != spec['line']:
                    errors.append(f'Editable rectangle style changed: {name}')
    if len(anchors) != len(expected_names) or set(actual) != set(expected_names):
        errors.append('Editable annotation count or identities differ from plan')


def screenshot_images(doc,profile):
    if profile.get('layout') is None:return list(doc.inline_shapes)
    return [im for im in doc.inline_shapes if im._inline.docPr.get('name','').startswith('FAQSource-')]
