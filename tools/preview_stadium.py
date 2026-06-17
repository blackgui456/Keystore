#!/usr/bin/env python3
"""Tiny dependency-free isometric preview renderer for a .bbmodel file.

Reads the procedural stadium model, projects every cube face with a simple
yaw/pitch camera, shades it by a directional light, sorts back-to-front
(painter's algorithm) and writes a PNG. Purely a sanity-check tool.
"""

import base64
import json
import math
import struct
import sys
import zlib

W, H = 1100, 760
PALETTE_RGB = [
    (62, 140, 54), (235, 235, 235), (38, 70, 150), (150, 158, 170),
    (218, 216, 208), (198, 202, 210), (120, 126, 134),
]
BG = (208, 224, 240)

YAW = math.radians(38)
PITCH = math.radians(30)
LIGHT = (0.45, 0.75, -0.55)
_ln = math.sqrt(sum(c * c for c in LIGHT))
LIGHT = tuple(c / _ln for c in LIGHT)


def rotY(x, y, z, a, ox, oz):
    c, s = math.cos(a), math.sin(a)
    dx, dz = x - ox, z - oz
    return c * dx + s * dz + ox, y, -s * dx + c * dz + oz


def cam(x, y, z):
    cy, sy = math.cos(YAW), math.sin(YAW)
    x1, z1, y1 = cy * x + sy * z, -sy * x + cy * z, y
    cp, sp = math.cos(PITCH), math.sin(PITCH)
    y2, z2 = cp * y1 - sp * z1, sp * y1 + cp * z1
    return x1, y2, z2


def cam_vec(x, y, z):
    return cam(x, y, z)


CORNERS = lambda f, t: [
    (f[0], f[1], f[2]), (t[0], f[1], f[2]), (t[0], t[1], f[2]), (f[0], t[1], f[2]),
    (f[0], f[1], t[2]), (t[0], f[1], t[2]), (t[0], t[1], t[2]), (f[0], t[1], t[2]),
]
FACES = [
    ((0, 1, 5, 4), (0, -1, 0)),   # down
    ((3, 2, 6, 7), (0, 1, 0)),    # up
    ((0, 1, 2, 3), (0, 0, -1)),   # north
    ((4, 5, 6, 7), (0, 0, 1)),    # south
    ((0, 3, 7, 4), (-1, 0, 0)),   # west
    ((1, 2, 6, 5), (1, 0, 0)),    # east
]


def main():
    model = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "models/santiago_bernabeu.bbmodel"))
    polys = []
    for el in model["elements"]:
        f, t = el["from"], el["to"]
        ry = math.radians(el.get("rotation", [0, 0, 0])[1])
        ox, oz = el["origin"][0], el["origin"][2]
        tex = el["faces"]["up"]["texture"]
        base = PALETTE_RGB[tex]
        verts = []
        for (x, y, z) in CORNERS(f, t):
            if ry:
                x, y, z = rotY(x, y, z, ry, ox, oz)
            verts.append(cam(x, y, z))
        for idx, nrm in FACES:
            nx, ny, nz = nrm
            if ry:
                c, s = math.cos(ry), math.sin(ry)
                nx, nz = c * nx + s * nz, -s * nx + c * nz
            ncx, ncy, ncz = cam_vec(nx, ny, nz)
            if ncz > 0.02:            # back-face cull
                continue
            pts = [verts[i] for i in idx]
            depth = sum(p[2] for p in pts) / 4
            light = max(0.0, ncx * LIGHT[0] + ncy * LIGHT[1] + ncz * LIGHT[2])
            sh = 0.5 + 0.5 * light
            col = tuple(min(255, int(b * sh)) for b in base)
            polys.append((depth, [(p[0], p[1]) for p in pts], col))

    xs = [p[0] for _, q, _ in polys for p in q]
    ys = [p[1] for _, q, _ in polys for p in q]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    scale = min((W - 60) / (maxx - minx), (H - 60) / (maxy - miny))
    offx = (W - (maxx + minx) * scale) / 2
    offy = (H - (-(miny + maxy)) * scale) / 2

    def sx(x): return x * scale + offx
    def sy(y): return -y * scale + offy

    fb = bytearray(BG * (W * H))

    def put(px, py, c):
        if 0 <= px < W and 0 <= py < H:
            i = (py * W + px) * 3
            fb[i:i + 3] = bytes(c)

    polys.sort(key=lambda p: p[0])          # far (small z) ... near (large z)? cam z grows toward viewer
    for _depth, quad, col in polys:
        sp = [(sx(x), sy(y)) for x, y in quad]
        ys_ = [p[1] for p in sp]
        y0, y1 = max(0, int(min(ys_))), min(H - 1, int(max(ys_)))
        n = len(sp)
        for py in range(y0, y1 + 1):
            xs_ = []
            for i in range(n):
                ax, ay = sp[i]
                bx, by = sp[(i + 1) % n]
                if (ay <= py < by) or (by <= py < ay):
                    xs_.append(ax + (bx - ax) * (py - ay) / (by - ay))
            xs_.sort()
            for k in range(0, len(xs_) - 1, 2):
                for px in range(int(xs_[k]), int(xs_[k + 1]) + 1):
                    put(px, py, col)

    # encode PNG (RGB)
    raw = bytearray()
    for row in range(H):
        raw.append(0)
        raw.extend(fb[row * W * 3:(row + 1) * W * 3])

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    open("models/preview.png", "wb").write(png)
    print("wrote models/preview.png  faces:", len(polys))


if __name__ == "__main__":
    main()
