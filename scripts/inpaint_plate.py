#!/usr/bin/env python3
"""Paint the background behind a character (SDXL inpainting + Lightning, CPU).
usage: inpaint_plate.py <image.png> <hole_mask.png> <prompt> <out.png> [seed]"""
import sys, time
import torch
from PIL import Image
from diffusers import StableDiffusionXLInpaintPipeline, UNet2DConditionModel, EulerDiscreteScheduler
from huggingface_hub import hf_hub_download
from safetensors.torch import load_file
img = Image.open(sys.argv[1]).convert("RGB"); mask = Image.open(sys.argv[2]).convert("L")
prompt, outp = sys.argv[3], sys.argv[4]; seed = int(sys.argv[5]) if len(sys.argv) > 5 else 7
cap = torch.backends.cpu.get_cpu_capability(); dt = torch.bfloat16 if "AMX" in cap.upper() else torch.float32
base = "stabilityai/stable-diffusion-xl-base-1.0"
unet = UNet2DConditionModel.from_config(base, subfolder="unet").to(dt)
unet.load_state_dict(load_file(hf_hub_download("ByteDance/SDXL-Lightning", "sdxl_lightning_8step_unet.safetensors"), device="cpu"))
pipe = StableDiffusionXLInpaintPipeline.from_pretrained(base, unet=unet, torch_dtype=dt, variant="fp16")
pipe.scheduler = EulerDiscreteScheduler.from_config(pipe.scheduler.config, timestep_spacing="trailing")
t0 = time.time()
res = pipe(prompt=prompt, image=img, mask_image=mask, num_inference_steps=8, guidance_scale=0, strength=0.99,
           width=img.width, height=img.height, generator=torch.Generator("cpu").manual_seed(seed)).images[0]
# keep every original pixel outside the hole
from PIL import ImageFilter
soft = mask.filter(ImageFilter.GaussianBlur(4))
Image.composite(res, img, soft).save(outp)
print("ok", outp, f"{time.time()-t0:.0f}s")
