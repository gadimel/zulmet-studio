#!/usr/bin/env python3
"""Make still images with SDXL + SDXL-Lightning (open weights, runs on CPU).
usage: gen_images.py <config.json> <outdir>   — needs internet the first time (Hugging Face downloads)."""
import json, sys, time
from pathlib import Path
import torch
from diffusers import StableDiffusionXLPipeline, UNet2DConditionModel, EulerDiscreteScheduler
from huggingface_hub import hf_hub_download
from safetensors.torch import load_file

cfg = json.loads(Path(sys.argv[1]).read_text())
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
only = sys.argv[3] if len(sys.argv) > 3 else ""
cfg["looks"] = [l for l in cfg["looks"] if l["id"].startswith(only)]
torch.set_num_threads(max(1, torch.get_num_threads()))
dt = torch.bfloat16
base = "stabilityai/stable-diffusion-xl-base-1.0"
steps = cfg.get("steps", 8)
unet = UNet2DConditionModel.from_config(base, subfolder="unet").to(dt)
unet.load_state_dict(load_file(hf_hub_download("ByteDance/SDXL-Lightning", f"sdxl_lightning_{steps}step_unet.safetensors"), device="cpu"))
pipe = StableDiffusionXLPipeline.from_pretrained(base, unet=unet, torch_dtype=dt, variant="fp16")
pipe.scheduler = EulerDiscreteScheduler.from_config(pipe.scheduler.config, timestep_spacing="trailing")
pipe.set_progress_bar_config(disable=True)
for lk in cfg["looks"]:
    for seed in (cfg["seeds"] if not lk["id"].endswith("scene") else cfg["seeds"][:1]):
        t0 = time.time()
        g = torch.Generator("cpu").manual_seed(seed)
        img = pipe(lk["prompt"] + (", " + cfg["style"] if cfg.get("style") else ""), num_inference_steps=steps, guidance_scale=0,
                   width=cfg["width"], height=cfg["height"], generator=g).images[0]
        img.save(out / f"{lk['id']}-{seed}.png")
        print(lk["id"], seed, f"{time.time()-t0:.0f}s", flush=True)
