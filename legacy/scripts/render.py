#!/usr/bin/env python3
"""Render a Zülmət episode to MP4 (1080x1920, 30 fps, H.264 + AAC).

usage: render.py <episode.json> <workdir> <out.mp4>
Needs workdir/{mix.wav,timing.json,env.json} from voice.py and sound.py.
"""
import json, math, subprocess, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from still import make_renderer  # noqa: E402

FONT_DIRS = [ROOT / "assets" / "fonts", Path("/usr/share/fonts/truetype/noto")]


def font(name, size):
    for d in FONT_DIRS:
        if (d / name).exists():
            return ImageFont.truetype(str(d / name), size)
    raise FileNotFoundError(name)


def smoothstep(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def chunks(words, maxw):
    n = len(words)
    k = math.ceil(n / maxw)
    size = math.ceil(n / k)
    return [words[i:i + size] for i in range(0, n, size)]


class Captions:
    def __init__(self, style, ep, timing, W, H):
        c = style["captions"]
        self.c, self.W, self.H = c, W, H
        self.f = font(c["font"], c["size"])
        self.fe = font(c["font_emph"], c["size"])
        self.fh1 = font("NotoSerifDisplay-Light.ttf", 46)
        self.fh2 = font("NotoSerifDisplay-SemiBold.ttf", 40)
        self.emph = {e.lower() for e in ep.get("emphasis", [])}
        self.ep = ep
        self.groups = []
        lines = timing["lines"]
        for li, ln in enumerate(lines):
            gs = chunks(ln["words"], c["max_words_on_screen"])
            for gi, g in enumerate(gs):
                start = g[0]["t0"] - 0.06
                if gi + 1 < len(gs):
                    end = gs[gi + 1][0]["t0"] - 0.06
                else:
                    nxt = lines[li + 1]["t0"] - 0.1 if li + 1 < len(lines) else ln["t1"] + 1.2
                    end = min(ln["t1"] + 0.9, nxt)
                self.groups.append((start, end, g))
        self.cache = {}

    def is_emph(self, w):
        return w.lower().strip(".,!?:;\"'") in self.emph

    def header(self, img, alpha):
        if alpha <= 0:
            return
        layer = Image.new("RGBA", (self.W, 300), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        name = "  ".join("ZÜLMƏT")
        w = d.textlength(name, font=self.fh1)
        d.text(((self.W - w) / 2, 150), name, font=self.fh1, fill=(225, 220, 212, int(200 * alpha)))
        sub = self.ep.get("title", "")
        w2 = d.textlength(sub, font=self.fh2)
        d.text(((self.W - w2) / 2, 212), sub, font=self.fh2, fill=(*self.c["emph_color"], int(235 * alpha)))
        img.alpha_composite(layer, (0, 0))

    def draw(self, img, t):
        for (s, e, g) in self.groups:
            if s <= t < e:
                break
        else:
            return
        fade_out = 1.0 - smoothstep(e - 0.18, e, t)
        # layout the chunk centered on one or two rows
        words = [w["w"] for w in g]
        fonts = [self.fe if self.is_emph(w) else self.f for w in words]
        sp = self.c["size"] * 0.28
        widths = [ImageDraw.Draw(img).textlength(w, font=f) for w, f in zip(words, fonts)]
        rows, cur, cw = [], [], 0
        maxw = self.W * 0.80
        for i, wd in enumerate(widths):
            if cur and cw + sp + wd > maxw:
                rows.append(cur); cur, cw = [], 0
            cur.append(i); cw += (sp if len(cur) > 1 else 0) + wd
        rows.append(cur)
        lh = self.c["size"] * 1.22
        y0 = self.H * self.c["y"] - lh * len(rows) / 2
        text = Image.new("RGBA", img.size, (0, 0, 0, 0))
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dt, dg = ImageDraw.Draw(text), ImageDraw.Draw(glow)
        for r, row in enumerate(rows):
            rw = sum(widths[i] for i in row) + sp * (len(row) - 1)
            x = (self.W - rw) / 2
            y = y0 + r * lh
            for i in row:
                w0, w1 = g[i]["t0"], g[i]["t1"]
                a = smoothstep(w0 - 0.05, w0 + 0.10, t) * fade_out
                if a <= 0:
                    x += widths[i] + sp
                    continue
                speaking = w0 - 0.05 <= t <= w1 + 0.08
                em = self.is_emph(words[i])
                col = self.c["emph_color"] if em else self.c["color"]
                rise = (1 - smoothstep(w0 - 0.05, w0 + 0.12, t)) * 14
                dt.text((x, y + rise), words[i], font=fonts[i], fill=(*col, int(255 * a)))
                ga = (0.85 if speaking else 0.35) * a * (1.3 if em else 1.0)
                dg.text((x, y + rise), words[i], font=fonts[i], fill=(*self.c["glow"], int(min(255, 255 * ga))))
                x += widths[i] + sp
        glow = glow.filter(ImageFilter.GaussianBlur(14))
        shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        shadow.paste((0, 0, 0, 255), mask=text.getchannel("A").filter(ImageFilter.GaussianBlur(5)))
        img.alpha_composite(shadow)
        img.alpha_composite(glow)
        img.alpha_composite(text)


def main():
    ep_path, wd, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    ep = json.loads(ep_path.read_text())
    style = json.loads((ROOT / "style" / "style.json").read_text())
    timing = json.loads((wd / "timing.json").read_text())
    env = json.loads((wd / "env.json").read_text())
    W, H, fps = style["format"]["width"], style["format"]["height"], style["format"]["fps"]
    nf = env["frames"]
    import os
    nf_render = int(os.environ.get("ZULMET_MAXF", nf))
    T = nf / fps
    voice, hits = np.array(env["voice"]), np.array(env["hits"])
    cues = env.get("cues", [])
    end_t = next((c["t"] for c in cues if c["k"] == "end"), T - 1.0)
    rng = np.random.default_rng(ep.get("number", 1))

    # smoothed mouth amplitude: fast attack, slower release
    amp = np.zeros(nf); a = 0.0
    for i, v in enumerate(voice):
        a = v if v > a else a * 0.72 + v * 0.28
        amp[i] = a
    amp = np.clip(amp * 1.25, 0, 1)
    hit = np.zeros(nf); h = 0.0
    for i, v in enumerate(hits):
        h = max(v, h * 0.86)
        hit[i] = h
    # blinks: eyes open at 0.35 s, then a blink every 4-7 s away from cues
    blinks, tb = [], 4.0
    while tb < T - 2:
        if all(abs(tb - c["t"]) > 0.8 for c in cues):
            blinks.append(tb)
        tb += rng.uniform(4.0, 7.0)

    render = make_renderer(W, H)
    caps = Captions(style, ep, timing, W, H)
    ff = subprocess.Popen([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-i", str(wd / "mix.wav"),
        "-vf", "rgbashift=rh=-2:bh=2,noise=alls=9:allf=t+u,format=yuv420p",
        "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-profile:v", "high", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(out)], stdin=subprocess.PIPE)

    first = timing["lines"][0]["t0"]
    for i in range(nf_render):
        t = i / fps
        blink = smoothstep(0.30, 0.48, t)
        for b in blinks:
            x = abs(t - b)
            if x < 0.12:
                blink *= x / 0.12
        glitch = 0.0
        for c in cues:
            dtc = t - c["t"]
            if c["k"] in ("hook", "name", "end") and 0 <= dtc < (0.28 if c["k"] == "hook" else 0.14):
                glitch = 1.0 - dtc / 0.3
        push = 0.0
        for c in cues:
            dtc = t - c["t"]
            if dtc >= 0:
                push += 0.035 * (1 - math.exp(-dtc * 6)) * (1.0 if c["k"] == "hook" else 0.4)
        zoom = 1.0 + 0.07 * (t / T) + push * 0.6
        sh = hit[i] * 0.0045
        shake = (sh * math.sin(t * 61.0), sh * math.cos(t * 47.0))
        fade = 0.45 + 0.55 * smoothstep(0.0, 0.5, t)
        if t >= end_t:
            fade *= 1.0 - smoothstep(end_t + 0.05, end_t + 0.35, t)
        eyes = 0.0
        if t >= end_t:
            eyes = 0.75 * (1.0 - smoothstep(T - 0.9, T - 0.35, t))
        frame = render(u_eyes=eyes, u_time=t + 3.0, u_amp=float(amp[i]), u_blink=blink, u_hit=float(min(1.0, hit[i] * 1.2)),
                       u_zoom=zoom, u_shake=shake, u_glitch=glitch, u_fade=fade)
        img = Image.fromarray(frame).convert("RGBA")
        hdr = smoothstep(0.2, 0.9, t) * (1.0 if t < end_t else 1.0 - smoothstep(end_t, end_t + 0.3, t))
        caps.header(img, hdr)
        caps.draw(img, t)
        if t >= end_t + 0.3:
            # end card: wordmark + call to follow
            d = ImageDraw.Draw(img)
            ea = smoothstep(end_t + 0.4, end_t + 0.9, t)
            for txt, fnt, y, col in [("  ".join("ZÜLMƏT"), caps.fh1, H * 0.44, (225, 220, 212)),
                                     (ep.get("end_line", "Növbəti sirr tezliklə"), caps.fh2, H * 0.50, tuple(style["captions"]["emph_color"]))]:
                w = d.textlength(txt, font=fnt)
                d.text(((W - w) / 2, y), txt, font=fnt, fill=(*col, int(255 * ea)))
        ff.stdin.write(img.convert("RGB").tobytes())
        if i % 150 == 0:
            print(f"frame {i}/{nf}", flush=True)
    ff.stdin.close()
    ff.wait()
    print("video ok", out)


if __name__ == "__main__":
    main()
