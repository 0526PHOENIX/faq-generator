"""Space overlays outside existing chromatic frames or agent-identified buttons."""
import math


def spaced_boxes(image, boxes, width_fraction, image_width_pt=None):
    rgb = image.convert('RGBA')
    width, height = rgb.size
    default_gap = max(6, min(10, round(width * .01)))
    half_line = max(.5, width * width_fraction / 2)
    if image_width_pt is not None and (isinstance(image_width_pt, bool)
            or not isinstance(image_width_pt, (int,float)) or not math.isfinite(image_width_pt) or image_width_pt <= 0):
        raise ValueError('Image width must be a positive finite number of points')
    button_half_line = max(half_line, width * .75 / image_width_pt / 2) if image_width_pt is not None else half_line
    originals = [[round(v * (width-1 if i % 2 == 0 else height-1))
                  for i, v in enumerate(box['bbox'])] for box in boxes]
    results, diagnostics, displayed_pixels = [], [], []
    def overlaps(a,b):
        return min(a[2],b[2]) > max(a[0],b[0]) and min(a[3],b[3]) > max(a[1],b[1])
    def padded(rect, amount):
        return [rect[0]-amount,rect[1]-amount,rect[2]+amount,rect[3]+amount]
    for index, target in enumerate(originals):
        box = boxes[index]
        if 'target_type' in box and box['target_type'] != 'button':
            raise ValueError('target_type must be button or omitted')
        button = box.get('target_type') == 'button'
        stroke_half = button_half_line if button else half_line
        desired = box.get('button_gap_pixels', default_gap)
        if 'button_gap_pixels' in box and (not button or type(desired) is not int or not 2 <= desired <= 20):
            raise ValueError('button_gap_pixels requires target_type button and an integer from 2 to 20')
        x0, y0, x1, y1 = target
        pad = max(12, round(min(x1-x0, y1-y0) * .2))
        left, top = max(0, x0-pad), max(0, y0-pad)
        right, bottom = min(width-1, x1+pad), min(height-1, y1+pad)
        pixels = rgb.load()
        mask = set()
        for y in range(top, bottom+1):
            for x in range(left, right+1):
                r, g, b, a = pixels[x, y]
                if a > 128 and max(r,g,b)-min(r,g,b) >= 55 and max(r,g,b) > 50:
                    mask.add((x,y))
        matches = []
        while mask:
            seed = mask.pop()
            component, pending = {seed}, [seed]
            while pending:
                x,y = pending.pop()
                for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1)):
                    p = (x+dx,y+dy)
                    if p in mask:
                        mask.remove(p); component.add(p); pending.append(p)
            if len(component) < 16:
                continue
            a,b = min(x for x,y in component), min(y for x,y in component)
            c,d = max(x for x,y in component), max(y for x,y in component)
            if c-a < 6 or d-b < 6:
                continue
            intersection = max(0,min(c,x1)-max(a,x0))*max(0,min(d,y1)-max(b,y0))
            union = (c-a)*(d-b)+(x1-x0)*(y1-y0)-intersection
            if not union or intersection/union < .45:
                continue
            band = max(2, round(min(c-a,d-b)*.08))
            coverage = [len({x for x,y in component if y <= b+band})/(c-a+1),
                        len({x for x,y in component if y >= d-band})/(c-a+1),
                        len({y for x,y in component if x <= a+band})/(d-b+1),
                        len({y for x,y in component if x >= c-band})/(d-b+1)]
            if min(coverage) >= .65:
                matches.append((intersection/union, [a,b,c,d]))
        display = list(target)
        detail = dict(status='no_matching_frame', requested_gap_pixels=desired)
        if matches or button:
            frame = max(matches, key=lambda m:m[0])[1] if matches else target
            # A colored frame can be inside the button. In that case padding
            # must surround the union, rather than just the smaller frame.
            reference = [min(x0,frame[0]),min(y0,frame[1]),max(x1,frame[2]),max(y1,frame[3])] if button else frame
            if matches:
                detail.update(frame_bbox_pixels=frame, status='space_unavailable', actual_gap_pixels=0)
            else:
                detail.update(status='space_unavailable', actual_gap_pixels=0)
            if button:
                detail['button_bbox_pixels'] = list(target)
            # Reduce spacing at boundaries or near other grounded controls.
            for gap in range(desired, 1 if button else 0, -1):
                margin = math.ceil(gap+stroke_half)
                candidate = [min(x0,reference[0]-margin), min(y0,reference[1]-margin),
                             max(x1,reference[2]+margin), max(y1,reference[3]+margin)]
                if candidate[0] < 0 or candidate[1] < 0 or candidate[2] >= width or candidate[3] >= height:
                    continue
                if any(j != index and not overlaps(target, other) and overlaps(candidate, other)
                       for j,other in enumerate(originals)):
                    continue
                if button and (candidate[0]-stroke_half < 0 or candidate[1]-stroke_half < 0
                               or candidate[2]+stroke_half > width-1 or candidate[3]+stroke_half > height-1):
                    continue
                # Protect expanded shapes, not only the underlying controls.
                # Reserve minimum padding for later button targets so the first
                # button does not consume all space between adjacent controls.
                blocked = False
                for j,other in enumerate(originals):
                    other_button = boxes[j].get('target_type') == 'button'
                    if j == index or overlaps(target,other) or not (button or other_button):
                        continue
                    other_half = button_half_line
                    if j < index:
                        obstacle = padded(displayed_pixels[j],other_half+1)
                    elif other_button:
                        obstacle = padded(other,math.ceil(2+other_half)+other_half+1)
                    else:
                        obstacle = padded(other,other_half+1)
                    if overlaps(padded(candidate,button_half_line),obstacle):
                        blocked = True
                        break
                if blocked:
                    continue
                display = candidate
                detail.update(status='spaced' if gap == desired else 'reduced_gap', actual_gap_pixels=gap)
                break
        displayed_pixels.append(display)
        results.append(list(boxes[index]['bbox']) if display == target else
                       [v/(width-1 if i % 2 == 0 else height-1) for i,v in enumerate(display)])
        diagnostics.append(detail)
    return results, diagnostics
