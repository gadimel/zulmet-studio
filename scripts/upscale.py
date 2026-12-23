#!/usr/bin/env python3
"""Upscale drawings 2x with Real-ESRGAN x4plus (run at 4x, then Lanczos down to 2x for clean lines).
usage: upscale.py <in.png> <out.png> <weights.pth> [final scale: 2 (default) or 4]"""
import sys, torch, numpy as np
from PIL import Image
from spandrel import ModelLoader
src, dst, w = sys.argv[1:4]; FS = int(sys.argv[4]) if len(sys.argv) > 4 else 2
torch.set_num_threads(4)
model = ModelLoader().load_from_file(w).model.eval()
img = np.asarray(Image.open(src).convert("RGB")).astype(np.float32) / 255
H, W = img.shape[:2]; S = 4; T = 192; P = 16
out = np.zeros((H * S, W * S, 3), np.float32)
x = torch.from_numpy(img).permute(2, 0, 1)[None]
with torch.no_grad():
    for y0 in range(0, H, T):
        for x0 in range(0, W, T):
            ya, xa = max(0, y0 - P), max(0, x0 - P); yb, xb = min(H, y0 + T + P), min(W, x0 + T + P)
            o = model(x[:, :, ya:yb, xa:xb]).clamp(0, 1)[0].permute(1, 2, 0).numpy()
            oy, ox = (y0 - ya) * S, (x0 - xa) * S
            hh, ww = (min(H, y0 + T) - y0) * S, (min(W, x0 + T) - x0) * S
            out[y0 * S:y0 * S + hh, x0 * S:x0 * S + ww] = o[oy:oy + hh, ox:ox + ww]
    print(src, flush=True)
im = Image.fromarray((out * 255 + 0.5).astype(np.uint8))
if FS != 4: im = im.resize((W * FS, H * FS), Image.LANCZOS)
im.save(dst)
