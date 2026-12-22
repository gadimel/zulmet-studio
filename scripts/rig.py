#!/usr/bin/env python3
"""Cut-out rig for a character drawn on a still: separates the figure from its background and moves
head, torso, each arm and each leg on its own, like a paper puppet.

Rig file (JSON, in source pixel coords):
{"rect": [x,y,w,h],                       # box around the figure for GrabCut
 "parts": {"name": {"poly": [[x,y],...], "pivot": [x,y], "z": n}},
 "eyes": [[x,y,r], ...]}
"""
import json, math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def figure_mask(img_bgr, rect, dark=110, extra=None, hands=None):
    mask = np.zeros(img_bgr.shape[:2], np.uint8)
    bg = np.zeros((1, 65), np.float64); fg = np.zeros((1, 65), np.float64)
    cv2.grabCut(img_bgr, mask, tuple(rect), bg, fg, 6, cv2.GC_INIT_WITH_RECT)
    g = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    m = np.where((mask == 1) | (mask == 3), 1, 0).astype(np.uint8)
    m = (m & (g < dark)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    k = 1 + np.argmax(st[1:, 4]); m = (lab == k).astype(np.uint8)
    h = m.copy(); ff = np.zeros((h.shape[0] + 2, h.shape[1] + 2), np.uint8)
    cv2.floodFill(h, ff, (0, 0), 1)
    m = m | (1 - h)
    # thin parts (fingers, claws) that GrabCut drops: dark pixels close to the body
    near = cv2.dilate(m, np.ones((45, 45), np.uint8))
    x, y, w, hh = rect
    box = np.zeros_like(m); box[y:y + hh, x:x + w] = 1
    thin = ((g < 80) & (near > 0) & (box > 0)).astype(np.uint8)
    thin = cv2.morphologyEx(thin, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    m = m | thin
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    k = 1 + np.argmax(st[1:, 4])
    m = (lab == k).astype(np.uint8)
    # large light areas inside the outline (floor seen between the legs) are not the figure
    light = cv2.morphologyEx(((g > 165) & (m > 0)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, lab, st, cen = cv2.connectedComponentsWithStats(light)
    drop = np.zeros_like(m)
    for i in range(1, n):
        if st[i, 4] > 1500 and cen[i][1] > y + 0.2 * hh:   # big light patch below the head (not the eyes)
            drop[lab == i] = 1
    drop = cv2.dilate(drop, np.ones((5, 5), np.uint8))
    m = (m & (1 - drop)).astype(np.uint8)
    for bx, by, bw, bh, thr in extra or []:          # hands, claws: dark strokes in these boxes joined to the body
        sub = np.zeros_like(m); sub[by:by + bh, bx:bx + bw] = (g[by:by + bh, bx:bx + bw] < thr)
        sub = cv2.dilate(sub, np.ones((3, 3), np.uint8))
        for _ in range(6):                             # grow from the body through connected strokes
            n, lab, st, _ = cv2.connectedComponentsWithStats(sub)
            touch = np.unique(lab[(cv2.dilate(m, np.ones((5, 5), np.uint8)) > 0) & (sub > 0)])
            add = np.isin(lab, touch[touch > 0]) & (st[lab, 4] < 6000)
            m = m | add.astype(np.uint8)
    for bx, by, bw, bh, thr in hands or []:           # very dark strokes inside tight hand boxes
        sub = (g[by:by + bh, bx:bx + bw] < thr).astype(np.uint8)
        m[by:by + bh, bx:bx + bw] |= cv2.dilate(sub, np.ones((3, 3), np.uint8))
    return m


def clean_plate(img_bgr, mask, mirror_x=None, extra_boxes=None):
    """Background without the figure. Holes are filled first from the picture mirrored around
    mirror_x (corridors and rooms are roughly symmetric), then inpainted."""
    big = cv2.dilate(mask, np.ones((25, 25), np.uint8))
    for bx, by, bw, bh, *_ in extra_boxes or []:
        big[by:by + bh, bx:bx + bw] |= cv2.dilate(mask[by:by + bh, bx:bx + bw], np.ones((41, 41), np.uint8))
    plate = img_bgr.copy()
    if mirror_x is not None:
        H, W = mask.shape
        mapx = (2 * mirror_x - np.arange(W, dtype=np.float32))[None, :].repeat(H, 0)
        mapy = np.arange(H, dtype=np.float32)[:, None].repeat(W, 1)
        mir = cv2.remap(img_bgr, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        mir_hole = cv2.remap(big, mapx, mapy, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=1)
        ok = (big > 0) & (mir_hole == 0)
        plate[ok] = mir[ok]
        big = ((big > 0) & ~ok).astype(np.uint8)
        # soften the seam between original and mirrored pixels
        seam = cv2.dilate(ok.astype(np.uint8), np.ones((3, 3), np.uint8)) - cv2.erode(ok.astype(np.uint8), np.ones((3, 3), np.uint8))
        plate = np.where(seam[..., None] > 0, cv2.GaussianBlur(plate, (5, 5), 0), plate)
    if big.any():
        plate = cv2.inpaint(plate, big * 255, 12, cv2.INPAINT_TELEA)
    return plate


class Rig:
    def __init__(self, img_rgb, mask, cfg):
        self.H, self.W = mask.shape
        soft = cv2.GaussianBlur(mask.astype(np.float32), (5, 5), 0)
        self.parts = []
        gray = img_rgb.astype(np.float32).mean(axis=2)
        dark_alpha = np.clip((205 - gray) / 60, 0, 1)            # light specks inside the outline stay behind
        for name, p in sorted(cfg["parts"].items(), key=lambda kv: kv[1].get("z", 0)):
            pm = np.zeros_like(mask, np.uint8)
            cv2.fillPoly(pm, [np.array(p["poly"], np.int32)], 1)
            pm = cv2.GaussianBlur(pm.astype(np.float32), (9, 9), 0) * soft
            if name != cfg.get("head_part"):
                pm = pm * dark_alpha
            rgba = np.dstack([img_rgb, (pm * 255).astype(np.uint8)])
            self.parts.append((name, Image.fromarray(rgba, "RGBA"), tuple(p["pivot"])))

    def pose(self, angles, offsets=None, scales=None):
        """angles: {part: degrees}, offsets: {part: (dx,dy)}, scales: {part: (sx,sy)} -> RGBA figure layer"""
        offsets = offsets or {}; scales = scales or {}
        out = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        for name, im, piv in self.parts:
            a = angles.get(name, 0.0); dx, dy = offsets.get(name, (0, 0)); sx, sy = scales.get(name, (1, 1))
            if sx != 1 or sy != 1:
                # scale around the pivot
                M = np.array([[sx, 0, piv[0] * (1 - sx)], [0, sy, piv[1] * (1 - sy)]], np.float32)
                arr = cv2.warpAffine(np.asarray(im), M, (self.W, self.H), flags=cv2.INTER_LINEAR)
                im = Image.fromarray(arr, "RGBA")
            if a:
                im = im.rotate(a, resample=Image.BICUBIC, center=piv)
            out.alpha_composite(im, (int(round(dx)), int(round(dy))))
        return out
