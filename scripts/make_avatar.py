#!/usr/bin/env python3
"""Zülmət profile picture (square, safe in a round crop) from the approved entity art: head centred, strong contrast.
usage: make_avatar.py <out.png> [contrast 0..1]      (needs covers/up/char-head.jpg)"""
import sys
import numpy as np, cv2
from PIL import Image
import make_cover as mc
from ink import eye_glow
N = 1620; mc.W = mc.H = N
C = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
L = {"image": "covers/up/char-head.jpg", "char_box": [165, 75, 565, 525], "cut": True, "contrast": 1.25, "glow": 1.0}
WIDTH = 1.46
# head outline on the 768 px drawing -> put its middle on the middle of the picture
m, _ = mc.entity(); bx0, by0, bx1, by1 = L["char_box"]
h = m[by0:by1, bx0:bx1] > .5
rows = np.where(h.any(1))[0]; top = rows[0]
w = np.array([np.ptp(np.where(r)[0]) if r.any() else 0 for r in h])
wide = top + int(np.argmax(w[top:top + 190])); neck = wide + int(np.argmin(np.where(w[wide:wide + 160] > 0, w[wide:wide + 160], 9999)))
xs = np.where(h[top:neck].any(0))[0]; ex_ = np.mean([e[0] for e in _]) - bx0
hx, hy = ((xs[0] + xs[-1]) / 2 + ex_) / 2, (top + neck) / 2      # between the outline and the eyes: looks centred
k = WIDTH / (bx1 - bx0)
L["width"] = WIDTH; L["center"] = [.5 + ((bx1 - bx0) / 2 - hx) * k, .47 + ((by1 - by0) / 2 - hy) * k]
print("head box", xs[0], xs[-1], top, neck, "center", L["center"])
y, x = np.mgrid[0:N, 0:N].astype(np.float32)
can = np.zeros((N, N, 3), np.float32) + np.array([.012, .012, .018], np.float32); eyes = []
mc.layer(can, None, L, mc.ROOT, [.92, .92, .95], eyes)
g = can.max(2, keepdims=True); t = np.clip((g - .10) / .62, 0, 1); t = t * t * (3 - 2 * t)     # S-curve: black ink, bright lines
can = can * (1 - C) + C * (can / np.maximum(g, 1e-4)) * t * .95
r2 = np.sqrt((x - N / 2) ** 2 + (y - N / 2) ** 2) / (N / 2)
can *= (1 - .7 * np.clip((r2 - .70) / .35, 0, 1) ** 1.3)[..., None]
for ex, ey, r, kk, _ in eyes:
    can = eye_glow(can, [(ex, ey, r)], .55)
    if ex < N / 2: ex, r = ex + r * .07, r * 1.11       # the drawn left eye is a little wider to the right
    d = np.sqrt((x - ex) ** 2 + (y - ey) ** 2); R = r * 1.02
    a = np.clip((R - d) / 3, 0, 1)[..., None]; q = np.clip(d / R, 0, 1)[..., None] ** 2.5
    can = can * (1 - a) + a * (np.array([1, .98, .88], np.float32) * (1 - q) + np.array([1, .62, .16], np.float32) * q)
Image.fromarray((np.clip(can, 0, 1) * 255).astype(np.uint8)).resize((1080, 1080), Image.LANCZOS).save(sys.argv[1])
