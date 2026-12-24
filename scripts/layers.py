"""Cut-out layers for scene motion: each moving part is cut out with its own mask, the background behind
it is filled once, and only the part moves. Nothing around a moving hand or head bends any more."""
import math
import cv2
import numpy as np

LAYER_KINDS = {"breathe", "head_turn", "gesture", "sway", "fingers", "curtain", "tremble"}


def region_mask(shape, m):
    r = np.zeros(shape, np.uint8)
    if m.get("poly"):
        cv2.fillPoly(r, [np.array(m["poly"], np.int32)], 1)
    if m.get("ellipse"):
        cx, cy, rx, ry = m["ellipse"]
        cv2.ellipse(r, (int(cx), int(cy)), (int(rx), int(ry)), 0, 0, 360, 1, -1)
    return r


def segment(img_rgb, m, ring=18):
    """GrabCut inside the mover's region: keeps the drawn object, drops the background caught in the region."""
    H, W = img_rgb.shape[:2]
    reg = region_mask((H, W), m)
    if m.get("cut", "grabcut") == "region":
        return reg.astype(np.float32)
    gm = np.full((H, W), cv2.GC_BGD, np.uint8)
    near = cv2.dilate(reg, np.ones((2 * ring + 1, 2 * ring + 1), np.uint8))
    gm[near > 0] = cv2.GC_PR_BGD
    gm[reg > 0] = cv2.GC_PR_FGD
    core = cv2.erode(reg, np.ones((9, 9), np.uint8))
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)
    gm[(core > 0) & (gray < 90)] = cv2.GC_FGD                  # solid ink inside the region is the object
    ys, xs = np.nonzero(near)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    sub = gm[y0:y1, x0:x1].copy()
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(cv2.cvtColor(img_rgb[y0:y1, x0:x1], cv2.COLOR_RGB2BGR), sub, None, bgd, fgd, 6, cv2.GC_INIT_WITH_MASK)
    out = np.zeros((H, W), np.float32)
    out[y0:y1, x0:x1] = ((sub == cv2.GC_FGD) | (sub == cv2.GC_PR_FGD)).astype(np.float32)
    out *= reg                                                   # never outside the drawn region
    # tidy: keep the biggest pieces, close small gaps between ink strokes
    u8 = (out > 0.5).astype(np.uint8)
    u8 = cv2.morphologyEx(u8, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(u8)
    if n > 1:
        big = stats[1:, cv2.CC_STAT_AREA].max()
        keep = [k for k in range(1, n) if stats[k, cv2.CC_STAT_AREA] > 0.08 * big]
        u8 = np.isin(lab, keep).astype(np.uint8)
    return u8.astype(np.float32)


class SceneLayers:
    def __init__(self, base_rgb, hd_rgb, movers_base, k, fill_mode="both"):
        """movers_base: mover configs in base (768) coordinates; k: hd/base scale."""
        self.k = k; self.H, self.W = hd_rgb.shape[:2]
        names = [n for n, m in movers_base.items() if m["kind"] in LAYER_KINDS]
        masks = {}
        for n in names:
            mb = segment(base_rgb, movers_base[n])
            masks[n] = cv2.resize(mb, (self.W, self.H), interpolation=cv2.INTER_LINEAR)
        # a pixel belongs to one part only: later parts (higher z) win
        order = sorted(names, key=lambda n: movers_base[n].get("z", list(movers_base).index(n)))
        taken = np.zeros((self.H, self.W), np.float32)
        for n in reversed(order):
            masks[n] = np.clip(masks[n] - taken, 0, 1); taken = np.maximum(taken, masks[n])
        grow = np.ones((int(3 * k) | 1,) * 2, np.uint8)      # just the drawn outline: no background is carried along
        hole = (cv2.dilate((taken > 0.05).astype(np.uint8), grow) > 0).astype(np.uint8)
        self.plate = fill(hd_rgb, hole, fill_mode)
        self.layers = []
        for n in order:
            a = cv2.GaussianBlur(cv2.dilate(masks[n], np.ones((int(4 * k) | 1,) * 2, np.uint8)), (0, 0), 0.8 * k)   # covers its hole and outline
            m = movers_base[n]
            ys, xs = np.nonzero(a > 0.01)
            if len(ys) == 0:
                continue
            pad = int(60 * k)
            y0, y1 = max(0, ys.min() - pad), min(self.H, ys.max() + pad); x0, x1 = max(0, xs.min() - pad), min(self.W, xs.max() + pad)
            rgba = np.dstack([hd_rgb[y0:y1, x0:x1].astype(np.float32), a[y0:y1, x0:x1] * 255])
            self.layers.append(dict(name=n, rgba=rgba, box=(x0, y0, x1, y1), pivot=(m["pivot"][0] * k, m["pivot"][1] * k),
                                    parent=m.get("parent"), fix=m.get("fix", ["top"])))
        self.mask_union = taken

    def compose(self, params):
        """params: {name: {rot, sx, sy, wave}} -> RGB uint8 frame."""
        out = self.plate.astype(np.float32)
        mats = {}
        for L in self.layers:
            p = params.get(L["name"], {})
            px, py = L["pivot"]
            a = math.radians(-p.get("rot", 0.0)); sx, sy = p.get("sx", 1.0), p.get("sy", 1.0)
            c, s = math.cos(a), math.sin(a)
            M = np.array([[c * sx, -s * sy, 0], [s * sx, c * sy, 0], [0, 0, 1]], np.float64)
            T1 = np.array([[1, 0, -px], [0, 1, -py], [0, 0, 1]]); T2 = np.array([[1, 0, px], [0, 1, py], [0, 0, 1]])
            M = T2 @ M @ T1
            if L["parent"] and L["parent"] in mats:
                M = mats[L["parent"]] @ M
            mats[L["name"]] = M
            x0, y0, x1, y1 = L["box"]
            src = L["rgba"]
            if p.get("wave"):
                amp, lam, ph, _ = p["wave"]
                hh, ww = src.shape[:2]
                yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
                env = np.ones_like(yy)
                al0 = src[..., 3] > 8
                for edge in L.get("fix", ["top"]):             # edges that stay put (where the cloth meets the frame)
                    if edge == "top":    env *= np.clip(yy / (0.35 * hh), 0, 1)
                    if edge == "bottom": env *= np.clip((hh - 1 - yy) / (0.25 * hh), 0, 1)
                    if edge == "left":   env *= np.clip(xx / (0.3 * ww), 0, 1)
                    if edge == "right":  env *= np.clip((ww - 1 - xx) / (0.3 * ww), 0, 1)
                mx = (xx - amp * env * np.sin(2 * math.pi * (yy + y0) / lam + ph)).astype(np.float32)
                src = cv2.remap(src, mx, yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            # warp the crop into frame coordinates
            Mc = M @ np.array([[1, 0, x0], [0, 1, y0], [0, 0, 1]], np.float64)
            pts = Mc @ np.array([[0, src.shape[1], 0, src.shape[1]], [0, 0, src.shape[0], src.shape[0]], [1, 1, 1, 1]])
            X0, Y0 = int(max(0, pts[0].min() - 2)), int(max(0, pts[1].min() - 2))
            X1, Y1 = int(min(self.W, pts[0].max() + 2)), int(min(self.H, pts[1].max() + 2))
            if X1 <= X0 or Y1 <= Y0:
                continue
            Mo = np.array([[1, 0, -X0], [0, 1, -Y0], [0, 0, 1]]) @ Mc
            w = cv2.warpAffine(src, Mo[:2], (X1 - X0, Y1 - Y0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            al = w[..., 3:4] / 255
            out[Y0:Y1, X0:X1] = out[Y0:Y1, X0:X1] * (1 - al) + w[..., :3] * al
        return np.clip(out, 0, 255).astype(np.uint8)


def _interp_runs(img, hole):
    """Fill each column's hole runs by straight interpolation between the pixels above and below.
    Returns the filled image and, per pixel, the run length (shorter run = more trustworthy)."""
    out = img.astype(np.float32).copy(); H, W = hole.shape
    run = np.full((H, W), 1e9, np.float32)
    for x in range(W):
        col = hole[:, x]
        if not col.any():
            continue
        ys = np.nonzero(col)[0]
        starts = np.r_[ys[0], ys[1:][np.diff(ys) > 1]]; ends = np.r_[ys[:-1][np.diff(ys) > 1], ys[-1]]
        for y0, y1 in zip(starts, ends):
            a_, b_ = y0 - 1, y1 + 1
            if a_ < 0 and b_ >= H:
                continue
            top = out[max(0, a_ - 4):a_ + 1, x].mean(0) if a_ >= 0 else out[b_:b_ + 5, x].mean(0)
            bot = out[b_:b_ + 5, x].mean(0) if b_ < H else out[max(0, a_ - 4):a_ + 1, x].mean(0)
            n = y1 - y0 + 1; w = (np.arange(1, n + 1) / (n + 1))[:, None]
            out[y0:y1 + 1, x] = top * (1 - w) + bot * w
            run[y0:y1 + 1, x] = n
    return out, run


def fill(img_rgb, hole, mode="both"):
    """Fill the background behind the cut-out parts: straight lines (window bars, door edges, floor boards)
    are continued across the gap, vertically or horizontally, whichever gap is shorter at each pixel."""
    hb = hole.astype(bool)
    v, rv = _interp_runs(img_rgb, hb)
    ht, rh = _interp_runs(img_rgb.transpose(1, 0, 2), hb.T)
    h, rh = ht.transpose(1, 0, 2), rh.T
    wv = 1 / (rv ** 2 + 1); wh = 1 / (rh ** 2 + 1)
    if mode == "vertical": wh = wh * 1e-9
    if mode == "horizontal": wv = wv * 1e-9
    f = (v * wv[..., None] + h * wh[..., None]) / (wv + wh + 1e-12)[..., None]
    # a little paper grain so the filled part is not smoother than the drawing around it
    rng = np.random.default_rng(1)
    grain = cv2.GaussianBlur(rng.normal(0, 6, hole.shape).astype(np.float32), (0, 0), 0.8)[..., None]
    out = img_rgb.astype(np.float32).copy()
    out[hb] = np.clip(f + grain, 0, 255)[hb]
    return out.astype(np.uint8)
