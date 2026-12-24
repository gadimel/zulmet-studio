#!/usr/bin/env python3
"""Stand the approved entity (rigs/k1/char.png) in a scene picture. Needs only Pillow and numpy.
usage: place_entity.py <char image> <scene in> <scene out> <foot x> <foot y> <scale> [mirror]
Foot position and scale are written for the 768 px wide picture; both pictures may be the 2x versions.
Prints the eye positions (768 px) for an "ember_eyes" object: "spots": [[x, y, r], ...]."""
import sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
char, src, dst = sys.argv[1:4]; fx, fy, sc = map(float, sys.argv[4:7]); mirror = "mirror" in sys.argv
# outline of the figure on char.png (768 px): head, body, arms with claws, legs
OUT = [(300,136),(345,128),(395,136),(430,165),(450,215),(446,260),(420,292),(404,312),(440,318),(470,328),(482,365),(496,390),
       (490,430),(500,510),(524,625),(505,680),(486,735),(520,800),(512,900),(500,930),(470,880),(448,850),(430,780),(445,735),(470,715),(484,640),
       (470,540),(448,440),(440,500),(430,560),(434,700),(412,760),(408,900),(404,1060),(420,1100),(465,1138),(440,1148),(290,1150),(286,1138),(325,1105),
       (330,1080),(318,960),(312,880),(318,830),(298,800),(288,620),(300,560),(296,500),(278,440),(252,520),(240,600),(252,720),
       (276,770),(300,840),(296,905),(284,918),(258,950),(240,940),(214,850),(232,770),(226,690),(196,570),(222,510),(224,350),(240,326),
       (290,312),(306,296),(270,268),(252,225),(262,175)]
EYES = [(322, 245, 17), (406, 246, 16)]
c = Image.open(char).convert("L"); k = c.width / 768
g = np.asarray(c.filter(ImageFilter.GaussianBlur(1.6 * k))).astype(np.float32) / 255
pm = Image.new("L", c.size, 0); ImageDraw.Draw(pm).polygon([(x * k, y * k) for x, y in OUT], fill=255)
m = (np.asarray(pm) > 0) & (g < 0.62)
m = Image.fromarray((m * 255).astype(np.uint8)); n = int(2 * k) * 2 + 1
m = m.filter(ImageFilter.MaxFilter(n)).filter(ImageFilter.MinFilter(n))          # thin light strokes inside the body stay solid
d = ImageDraw.Draw(m)
for x, y, r in EYES: d.ellipse([(x - r * 1.5) * k, (y - r * 1.5) * k, (x + r * 1.5) * k, (y + r * 1.5) * k], fill=255)
m = m.filter(ImageFilter.GaussianBlur(0.7 * k))
fig = c.convert("RGB"); fig.putalpha(m); fig = fig.crop((int(150 * k), int(110 * k), int(560 * k), int(1160 * k)))
if mirror: fig = fig.transpose(Image.FLIP_LEFT_RIGHT)
bg = Image.open(src).convert("RGBA"); K = bg.width / 768
s = sc * K / k; fig = fig.resize((int(fig.width * s), int(fig.height * s)), Image.LANCZOS)
ax = (560 - 372) if mirror else (372 - 150)                                       # the feet's middle in the crop
px, py = fx * K - ax * sc * K, fy * K - (1145 - 110) * sc * K
# floor shadow, falling toward the viewer
sh = Image.new("RGBA", bg.size, (0, 0, 0, 0)); a = fig.getchannel("A").transpose(Image.FLIP_TOP_BOTTOM)
a = a.resize((fig.width, max(1, int(fig.height * 0.35)))).point(lambda v: int(v * 0.75))
sh.paste(Image.new("RGBA", a.size, (0, 0, 0, 255)), (int(px), int(fy * K - 4 * K)), a)
bg.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3 * K)))
lay = Image.new("RGBA", bg.size, (0, 0, 0, 0)); lay.paste(fig, (int(px), int(py))); bg.alpha_composite(lay)
bg.convert("RGB").save(dst)
ex = [((560 - x) if mirror else (x - 150), y, r) for x, y, r in EYES]
print(json.dumps([[round(px / K + x * sc, 1), round(py / K + (y - 110) * sc, 1), round(r * sc, 1)] for x, y, r in ex]))
