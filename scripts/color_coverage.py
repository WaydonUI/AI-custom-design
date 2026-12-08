"""Conservative blue-area check on isolated icons with a neutral/transparent ground.

RGB cannot distinguish white paint from white specular highlights on silver.
This check therefore verifies saturated blue only; material partitions still need vision.
"""
import colorsys
from collections import deque
from PIL import Image


def blue_coverage(path):
    with Image.open(path) as opened:
        image = opened.convert('RGBA'); image.thumbnail((256,256))
    width, height = image.size; pixels = list(image.get_flattened_data() if hasattr(image, 'get_flattened_data') else image.getdata())
    border = [pixels[x] for x in range(width)] + [pixels[(height-1)*width+x] for x in range(width)]
    border += [pixels[y*width] for y in range(height)] + [pixels[y*width+width-1] for y in range(height)]
    transparent = sum(pixel[3] < 20 for pixel in border) >= len(border)*.9
    neutral = sum(min(pixel[:3]) >= 240 and max(pixel[:3])-min(pixel[:3]) < 20 for pixel in border) >= len(border)*.9
    if not transparent and not neutral: return {'supported': False, 'reason': '背景并非透明或近白中性底，不能直接估算蓝色面积'}
    background = set()
    if not transparent:
        queue = deque([x for x in range(width)] + [(height-1)*width+x for x in range(width)]
            + [y*width for y in range(height)] + [y*width+width-1 for y in range(height)])
        seen = set()
        while queue:
            index = queue.popleft()
            if index in seen: continue
            seen.add(index); r,g,b,a = pixels[index]
            if min(r,g,b) < 240 or max(r,g,b)-min(r,g,b) >= 20: continue
            background.add(index); x,y = index%width,index//width
            if x: queue.append(index-1)
            if x+1 < width: queue.append(index+1)
            if y: queue.append(index-width)
            if y+1 < height: queue.append(index+width)
    foreground = [(r,g,b) for i,(r,g,b,a) in enumerate(pixels) if a >= 128 and i not in background]
    if not foreground: return {'supported': False, 'reason': '没有可辨识主体'}
    blue = 0
    for r,g,b in foreground:
        hue,saturation,value = colorsys.rgb_to_hsv(r/255,g/255,b/255)
        if 175 <= hue*360 <= 255 and saturation >= .25 and value >= .25: blue += 1
    return {'supported': True, 'bluePercent': round(100*blue/len(foreground),2),
        'basis': '主体投影像素的高饱和蓝色面积估计；排除连通中性背景；阴影及反射可能带来偏差',
        'foregroundPixels': len(foreground), 'bluePixels': blue}
