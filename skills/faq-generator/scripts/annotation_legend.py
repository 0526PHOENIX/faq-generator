"""Annotation color descriptions, independent of Word generation and layout."""
import colorsys


def annotation_legend(color, language='en'):
    rgb = tuple(int(color.lstrip('#')[i:i+2], 16) / 255 for i in (0, 2, 4))
    hue, saturation, value = colorsys.rgb_to_hsv(*rgb)
    hue *= 360
    if saturation >= .35 and (hue <= 15 or hue >= 345):
        return None
    names = [(0, 'red', '紅'), (25, 'orange', '橘'), (55, 'yellow', '黃'),
             (145, 'green', '綠'), (185, 'cyan', '青'), (220, 'blue', '藍'),
             (285, 'purple', '紫')]
    _, english, chinese = min(names, key=lambda item: min(abs(item[0]-hue), 360-abs(item[0]-hue)))
    if saturation < .15:
        english, chinese = ('black', '黑') if value < .3 else ('gray', '灰')
    elif value < .5:
        english, chinese = 'dark ' + english, '深' + chinese
    if language.lower().startswith('zh'):
        return f'本文件新增標註使用{chinese}色；圖片原有標註保留。'
    return f'Added FAQ annotations use {english}; existing markings are retained from the source image.'
