"""Choose a distinguishable, readable overlay color without changing source pixels."""
import colorsys
import re
from PIL import Image


def hue_distance(a, b):
    return min(abs(a - b), 360 - abs(a - b))


def luminance(rgb):
    values = [v / 255 for v in rgb]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
    return sum(v * w for v, w in zip(linear, (.2126, .7152, .0722)))


def line_hues(image):
    """Find saturated horizontal/vertical runs, ignoring broad solid interiors.

    This is a conservative line heuristic, not semantic rectangle recognition.
    Grayscale UI borders are excluded; nearby chromatic hues are excluded later.
    """
    width, height = image.size
    lookup = {}
    bins = []
    for pixel in image.get_flattened_data():
        key = tuple(v // 8 for v in pixel)
        if key not in lookup:
            h, s, v = colorsys.rgb_to_hsv(*(c / 31 for c in key))
            lookup[key] = int(h * 24) % 24 if s >= .35 and v >= .2 and max(key)-min(key) >= 6 else -1
        bins.append(lookup[key])
    found = set()
    for vertical in (False, True):
        length, count = (height, width) if vertical else (width, height)
        minimum = max(6, round(length * .012))
        probe = max(4, round(min(width, height) * .015))

        def at(along, across):
            if not 0 <= across < count:
                return -1
            return bins[along * width + across] if vertical else bins[across * width + along]

        for across in range(count):
            start = 0
            while start < length:
                color = at(start, across)
                end = start + 1
                while end < length and at(end, across) == color:
                    end += 1
                if color >= 0 and end-start >= minimum:
                    middle = (start+end-1) // 2
                    # A thin line differs from its background on at least one side.
                    neighbors = [p for p in (across-probe, across+probe) if 0 <= p < count]
                    if any(at(middle, p) != color for p in neighbors):
                        found.add(color)
                start = end
    return sorted(b * 15 + 7.5 for b in found)


def red_frames(image):
    """Find connected red outline candidates, excluding solid fills and short text."""
    width, height = image.size
    # Detect red before reducing the image. NEAREST RGB downsampling can erase
    # a one-pixel outline entirely depending on its even/odd pixel position.
    bitmap = Image.frombytes('L',(width,height),bytes(
        255 if r >= 100 and r-max(g,b) >= 65 and r >= max(g,b)*1.4 else 0
        for r,g,b in image.get_flattened_data()))
    bitmap.thumbnail((1000,1000),Image.Resampling.BOX)
    width,height = bitmap.size
    mask = {(index%width,index//width) for index,value in enumerate(bitmap.get_flattened_data()) if value}
    frames = []
    while mask:
        seed = mask.pop()
        component, pending = {seed}, [seed]
        while pending:
            x,y = pending.pop()
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1)):
                point = x+dx,y+dy
                if point in mask:
                    mask.remove(point);component.add(point);pending.append(point)
        left,top = min(x for x,y in component),min(y for x,y in component)
        right,bottom = max(x for x,y in component),max(y for x,y in component)
        w,h = right-left+1,bottom-top+1
        if w < 10 or h < 8 or len(component)/(w*h) > .6:
            continue
        band = max(1,round(min(w,h)*.08))
        coverage = [len({x for x,y in component if y<=top+band})/w,
                    len({x for x,y in component if y>=bottom-band})/w,
                    len({y for x,y in component if x<=left+band})/h,
                    len({y for x,y in component if x>=right-band})/h]
        if min(coverage) >= .65:
            frames.append([left,top,right,bottom])
    return sorted(frames)


def select_color(source, boxes, labels, preferred, has_existing_red_frame=None):
    """Return color plus auditable detection/contrast diagnostics for one figure."""
    if not isinstance(preferred, str) or not re.fullmatch(r'#?[0-9a-fA-F]{6}', preferred):
        raise ValueError('Expected a six-digit annotation color')
    if has_existing_red_frame is not None and not isinstance(has_existing_red_frame, bool):
        raise ValueError('has_existing_red_frame must be a boolean or omitted')
    rgba = source.convert('RGBA')
    image = Image.new('RGBA', rgba.size, 'white')
    image.alpha_composite(rgba)
    image = image.convert('RGB')
    original_width, original_height = image.size
    frames = red_frames(image)
    image.thumbnail((1000, 1000), Image.Resampling.NEAREST)
    detected = line_hues(image)
    red_present = bool(frames) if has_existing_red_frame is None else has_existing_red_frame
    width, height = image.size
    samples = []
    for box in boxes:
        x0, y0, x1, y1 = box['bbox']
        for i in range(25):
            t = i / 24
            for x, y in ((x0+(x1-x0)*t, y0), (x0+(x1-x0)*t, y1),
                         (x0, y0+(y1-y0)*t), (x1, y0+(y1-y0)*t)):
                samples.append(image.getpixel((min(width-1, round(x*(width-1))), min(height-1, round(y*(height-1))))))
    for label in labels:
        x0, y0, x1, y1 = label['bbox_pixels']
        for fx in (.2, .5, .8):
            for fy in (.2, .5, .8):
                samples.append(image.getpixel((min(width-1, int((x0+(x1-x0)*fx)*width/original_width)),
                                                min(height-1, int((y0+(y1-y0)*fy)*height/original_height)))))
    backgrounds = [luminance(pixel) for pixel in samples]
    # The profile argument is retained for caller compatibility. The default
    # policy is exact pure red, not a competition for maximum contrast.
    candidates = ['FF0000','0066FF','00A65A','B000FF','FF8C00','00A6B2','C00080']
    ranked = []
    for color in dict.fromkeys(candidates):
        rgb = tuple(int(color[i:i+2], 16) for i in (0, 2, 4))
        hue = colorsys.rgb_to_hsv(*(v/255 for v in rgb))[0] * 360
        clearance = min((hue_distance(hue, h) for h in detected), default=180)
        light = luminance(rgb)
        contrasts = sorted((max(light, bg)+.05)/(min(light, bg)+.05) for bg in backgrounds)
        contrast = contrasts[len(contrasts)//5] if contrasts else 1
        if labels:
            # Word number text boxes have an opaque white fill.
            contrast = min(contrast, 1.05/(light+.05))
        ranked.append((color, clearance, contrast))
    alternatives = ranked[1:]
    safe = [entry for entry in alternatives if entry[1] >= 35]
    if not safe:
        farthest = max(entry[1] for entry in alternatives)
        safe = [entry for entry in alternatives if entry[1] >= farthest-1]
    chosen = (max(safe, key=lambda entry:(min(entry[2],4.5),entry[0]=='0066FF',entry[2]))
              if red_present else ranked[0])
    return dict(color='#'+chosen[0], detected_line_hues=detected,
                detected_red_frames=frames, red_frame_override=has_existing_red_frame,
                reason='existing_red_frame' if red_present else 'default_pure_red',
                hue_clearance_degrees=round(chosen[1], 1), contrast_p20=round(chosen[2], 2),
                needs_visual_review=chosen[1] < 35 or chosen[2] < 3)
