#!/usr/bin/env python3
"""Render single frames of the scene for look checks: still.py out.png [time amp blink hit]"""
import json, sys, time
from pathlib import Path
import numpy as np, moderngl
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def make_renderer(w, h):
    style = json.loads((ROOT / "style" / "style.json").read_text())
    ctx = moderngl.create_standalone_context(backend="egl")
    prog = ctx.program(
        vertex_shader="#version 330\nin vec2 v;void main(){gl_Position=vec4(v,0,1);}",
        fragment_shader=(ROOT / "scripts" / "scene.frag").read_text())
    vbo = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype="f4").tobytes())
    vao = ctx.simple_vertex_array(prog, vbo, "v")
    fbo = ctx.simple_framebuffer((w, h), components=3)
    fbo.use()
    pal = style["palette"]
    for k, v in pal.items():
        if "c_" + k in prog:
            prog["c_" + k].value = tuple(v)
    prog["u_res"].value = (w, h)

    def render(**u):
        defaults = dict(u_time=0.0, u_amp=0.0, u_blink=1.0, u_hit=0.0, u_zoom=1.0, u_shake=(0.0, 0.0),
                        u_glitch=0.0, u_fade=1.0, u_eyes=0.0, u_seed=0.37)
        defaults.update(u)
        for k, v in defaults.items():
            if k in prog:
                prog[k].value = v
        vao.render(moderngl.TRIANGLE_STRIP)
        data = fbo.read(components=3)
        return np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)[::-1]
    return render


if __name__ == "__main__":
    out = sys.argv[1]
    vals = list(map(float, sys.argv[2:6])) + [3.0, 0.6, 1.0, 0.0][len(sys.argv[2:6]):]
    t, amp, blink, hit = vals[:4]
    w, h = 720, 1280
    r = make_renderer(w, h)
    t0 = time.time()
    img = r(u_time=t, u_amp=amp, u_blink=blink, u_hit=hit)
    print(f"{time.time()-t0:.2f}s")
    Image.fromarray(img).save(out)
