#!/usr/bin/env python3
"""Puppet-warp for still illustrations: moves regions (a head, an arm, a chest) by smoothly bending
the picture instead of cutting it out, so nothing tears, no holes and no white slivers appear.

Each mover has a soft weight map (polygon or ellipse, feathered) and a transform per frame:
  rotate (deg around pivot), scale (sx, sy around pivot), shift (dx, dy), wave (amplitude, wavelength, phase)
warp(img, movers, params) -> warped image (cv2.remap, inverse mapping; fine for small motions).
"""
import math
import cv2
import numpy as np


class Mover:
    def __init__(self, shape, H, W, feather=12, poly=None, ellipse=None, limit_mask=None, pivot=(0, 0)):
        m = np.zeros((H, W), np.float32)
        if poly is not None:
            cv2.fillPoly(m, [np.array(poly, np.int32)], 1.0)
        if ellipse is not None:
            (cx, cy), (ax, ay) = ellipse[:2], ellipse[2:]
            cv2.ellipse(m, (int(cx), int(cy)), (int(ax), int(ay)), 0, 0, 360, 1.0, -1)
        if limit_mask is not None:
            m = m * limit_mask
        self.w = cv2.GaussianBlur(m, (0, 0), feather) if feather else m
        self.pivot = pivot
        self.kind = shape
        ys, xs = np.where(self.w > 0.01)
        self.box = (max(0, ys.min() - 2), min(H, ys.max() + 3), max(0, xs.min() - 2), min(W, xs.max() + 3)) if len(ys) else None


class Warper:
    def __init__(self, H, W):
        self.H, self.W = H, W
        self.Y, self.X = np.mgrid[0:H, 0:W].astype(np.float32)

    def warp(self, img, moves):
        """moves: list of (Mover, dict) with keys rot, sx, sy, dx, dy, wave=(amp, wavelen_px, phase, axis)"""
        mx = self.X.copy(); my = self.Y.copy()
        for mv, p in moves:
            if mv.box is None:
                continue
            y0, y1, x0, x1 = mv.box
            X = self.X[y0:y1, x0:x1]; Y = self.Y[y0:y1, x0:x1]; w = mv.w[y0:y1, x0:x1]
            px, py = mv.pivot
            sx, sy = X, Y
            if p.get("rot"):
                a = math.radians(p["rot"])           # inverse map: rotate back
                c, s = math.cos(a), math.sin(a)
                dxp, dyp = X - px, Y - py
                sx = px + c * dxp - s * dyp
                sy = py + s * dxp + c * dyp
            if p.get("sx", 1) != 1 or p.get("sy", 1) != 1:
                sx = px + (sx - px) / p.get("sx", 1)
                sy = py + (sy - py) / p.get("sy", 1)
            sx = sx - p.get("dx", 0); sy = sy - p.get("dy", 0)
            if p.get("wave"):
                amp, lam, ph, axis = p["wave"]
                if axis == "x":
                    sx = sx + amp * np.sin(2 * np.pi * Y / lam + ph)
                else:
                    sy = sy + amp * np.sin(2 * np.pi * X / lam + ph)
            mx[y0:y1, x0:x1] += w * (sx - X)
            my[y0:y1, x0:x1] += w * (sy - Y)
        return cv2.remap(img, mx, my, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def forward_point(pt, moves):
    """Approximate where a source point ends up (for eye glows that follow the head)."""
    x, y = pt
    for mv, p in moves:
        if mv.box is None:
            continue
        w = float(mv.w[int(min(max(y, 0), mv.w.shape[0] - 1)), int(min(max(x, 0), mv.w.shape[1] - 1))])
        if w <= 0:
            continue
        px, py = mv.pivot
        nx, ny = x, y
        if p.get("rot"):
            a = -math.radians(p["rot"])
            c, s = math.cos(a), math.sin(a)
            nx, ny = px + c * (x - px) - s * (y - py), py + s * (x - px) + c * (y - py)
        nx = px + (nx - px) * p.get("sx", 1) + p.get("dx", 0)
        ny = py + (ny - py) * p.get("sy", 1) + p.get("dy", 0)
        x, y = x + w * (nx - x), y + w * (ny - y)
    return x, y
