#!/usr/bin/env python3
"""Ray-marches the 3D capsule of the wallpaper: two shells, one sliding over the other, in a small studio.
Usage: pill3d.py <out.png> [pixels] [turn toward the viewer, degrees]. Needs numpy and Pillow."""
import sys
import numpy as np
from PIL import Image, ImageFilter

OUT, N, TURN = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1700, float(sys.argv[3]) if len(sys.argv) > 3 else 18
SS = 2
M = N * SS
norm = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
dot = lambda a, b: (a * b).sum(-1)
smooth = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
c, s = np.cos(np.radians(TURN)), np.sin(np.radians(TURN))
AXIS = np.array([c * .7071, c * .7071, -s], np.float32)    # the white end leans away, the green end comes closer
L, R, EYE = 1.62, 1.0, np.array([0, 0, 9.0], np.float32)

def shape(p):
    """Distance to the capsule, and how far along it the point is."""
    t = dot(p, AXIS)
    d = np.linalg.norm(p - np.clip(t, -L, L)[..., None] * AXIS, axis=-1)
    lip = .045 * smooth(-.012, .012, t) + .012 * np.exp(-((t - .05) / .035) ** 2)    # the white shell slides over the green one
    return (d - (R - .045) - lip) * .8, t

ACROSS = np.array([-.7071, .7071, 0], np.float32)    # from the lower right edge of the capsule to the upper left one

def studio(d):
    """What a mirror would see in direction d: a dark room with long soft lights that run along the capsule."""
    u, z = dot(d, ACROSS), d[..., 2]
    def lamp(a, b, soft):
        return smooth(a - soft, a + soft, u) * (1 - smooth(b - soft, b + soft, u))
    front = smooth(-.25, .25, z)
    key = lamp(.60, .84, .045) * front
    fill = lamp(.18, .58, .22) * front * .10
    rim = (1 - smooth(-.99, -.74, u)) * smooth(-.95, .1, z) * .42
    return (key * 2.1 + fill)[..., None] * np.array([1, 1, 1]) + rim[..., None] * np.array([.45, 1, .65])

ax = (np.arange(M, dtype=np.float32) + .5) / M * 2 - 1
X, Y = np.meshgrid(ax, -ax)
ray = norm(np.stack([X * 2.5, Y * 2.5, np.full_like(X, -9.0)], -1))
b = (EYE * ray).sum(-1)
near = (b * b - (dot(EYE, EYE) - (L + R + .1) ** 2)) > 0    # skip everything outside the ball around it
rd = ray[near]
dist = np.full(len(rd), 9.0 - (L + R + .1), np.float32)
alive = np.arange(len(rd))
hit = np.zeros(len(rd), bool)
for _ in range(110):
    d, _t = shape(EYE + rd[alive] * dist[alive, None])
    dist[alive] += d
    hit[alive[d < .0006]] = True
    alive = alive[(d >= .0006) & (dist[alive] < 12)]
    if not len(alive):
        break
rd, p = rd[hit], EYE + rd[hit] * dist[hit, None]
e = .0015
g = np.stack([shape(p + np.eye(3, dtype=np.float32)[i] * e)[0] - shape(p - np.eye(3, dtype=np.float32)[i] * e)[0] for i in range(3)], -1)
n, t = norm(g), dot(p, AXIS)
white = smooth(-.006, .006, t)[..., None]
view = -rd
facing = np.clip(dot(n, view), 0, 1)
light = norm(np.array([-.55, .75, .62], np.float32))
lam = np.clip((dot(n, light) + .25) / 1.25, 0, 1) ** 1.5
up, under = np.clip(dot(n, ACROSS) * .5 + .5, 0, 1), np.clip(-dot(n, ACROSS), 0, 1)
edge = (1 - facing)[..., None]
white_c = np.array([.86, .90, .88]) * (lam[..., None] * .95 + up[..., None] ** 2 * .10 + .05) + under[..., None] ** 2 * np.array([.0, .11, .045])
deep, lit = np.array([.002, .085, .028]), np.array([.045, .80, .235])
green_c = deep + (lit - deep) * (lam[..., None] * 1.02 + .02) + edge ** 2.5 * np.array([.02, .26, .085]) * (.25 + up[..., None])    # light glows through the thin edge
col = white_c * white + green_c * (1 - white)
col *= (1 - .6 * np.exp(-((t + .03) / .05) ** 2) * (t < 0))[..., None]    # shadow under the lip
r = rd - 2 * dot(rd, n)[..., None] * n
fres = .04 + .96 * (1 - facing) ** 5
col += studio(r) * (fres * .9 + .20 * (1 - white[..., 0]) + .26 * white[..., 0])[..., None]
peak = col.max(-1, keepdims=True)
col = col * np.where(peak > .8, (.8 + .2 * np.tanh((peak - .8) / .5)) / np.maximum(peak, 1e-6), 1) + np.maximum(peak - .9, 0) * .22    # bright spots roll off to white
col = np.clip(col, 0, 1) ** (1 / 2.2)
im = np.zeros((M, M, 4), np.float32)
at = np.flatnonzero(near)[hit]
im.reshape(-1, 4)[at] = np.concatenate([col, np.ones((len(col), 1))], -1)
im = im.reshape(N, SS, N, SS, 4).mean((1, 3))    # colours are premultiplied by coverage here
a = im[..., 3:]
im[..., :3] = im[..., :3] / np.maximum(a, 1e-4)
Image.fromarray((np.clip(im, 0, 1) * 255 + .5).astype(np.uint8), "RGBA").save(OUT)
