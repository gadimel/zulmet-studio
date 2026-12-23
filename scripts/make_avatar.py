#!/usr/bin/env python3
"""Profile pictures (square, round-crop safe) from the approved entity art.  usage: make_avatar.py <out_dir>"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import make_cover as mc
from ink import paper_overlay, eye_glow
import cv2
N = 1620; mc.W = mc.H = N
HEAD = {"image": "covers/up/char-head.jpg", "char_box": [165, 75, 565, 525]}
V = {
 "uz":     dict(tint=[.86,.87,.92], layers=[dict(HEAD, cut=True, center=[.5,.60], width=1.42, brightness=1.0, contrast=1.15, glow=.7)]),
 "gozler": dict(tint=[.80,.84,.95], layers=[dict(HEAD, cut=True, center=[.5,.66], width=1.95, brightness=.20, contrast=1.2, glow=.75)]),
 "baxan":  dict(tint=[.84,.86,.94], layers=[dict(HEAD, cut=True, center=[.40,.62], width=1.6, rotate=-16, brightness=.85, contrast=1.15, glow=.7)]),
}
def make(name, c, out):
    t = np.array(c["tint"], np.float32); y, x = np.mgrid[0:N, 0:N].astype(np.float32)
    d = np.sqrt(((x-N/2)/N)**2+((y-N*.42)/N)**2)
    can = np.zeros((N,N,3),np.float32)+np.array([.03,.03,.04],np.float32)
    can += np.exp(-(d/.36)**2)[...,None]*np.array([.17,.085,.045],np.float32)
    eyes=[]
    for L in c["layers"]: mc.layer(can,None,L,mc.ROOT,c["tint"],eyes)
    r2=np.sqrt((x-N/2)**2+(y-N/2)**2)/(N/2)
    can*=(1-.75*np.clip((r2-.62)/.45,0,1)**1.3)[...,None]
    for ex,ey,r,k,_ in eyes:
        can=eye_glow(can,[(ex,ey,r)],k)
        dd=np.sqrt((x-ex)**2+(y-ey)**2); w=(np.clip((r*.99-dd)/(r*.10),0,1)*np.clip((can.max(2)-.45)/.2,0,1))[...,None]
        q=np.clip(dd/r,0,1)[...,None]; col=np.array([1,.97,.86],np.float32)*(1-q**2)+np.array([1,.72,.30],np.float32)*q**2
        can=can*(1-w)+col*w                       # clean eyes: cream centre, ember rim
    p=cv2.GaussianBlur(paper_overlay(N,N,seed=3)[...,0].astype(np.float32),(0,0),3); can*=(p**.5)[...,None]
    im=Image.fromarray((np.clip(can,0,1)*255).astype(np.uint8)).resize((1080,1080),Image.LANCZOS)
    im.save(out/f"profil-{name}.png"); print(name,[(round(e[0]/2),round(e[1]/2),round(e[2]/2)) for e in eyes]); return im
out=Path(sys.argv[1]); out.mkdir(parents=True,exist_ok=True)
ims=[make(n,c,out) for n,c in V.items()]
sh=Image.new("RGB",(3*560+40,900),(250,250,250))
for i,im in enumerate(ims):
    m=Image.new("L",(1040,1040),0); ImageDraw.Draw(m).ellipse((0,0,1039,1039),fill=255)
    for s,yy in((520,30),(110,620),(44,780)):
        sh.paste(im.resize((s,s),Image.LANCZOS),(40+i*560+(520-s)//2,yy),m.resize((s,s),Image.LANCZOS))
sh.save(out/"profil-hamisi.png")
