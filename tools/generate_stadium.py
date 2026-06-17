#!/usr/bin/env python3
"""
Generate a Blockbench (.bbmodel) model of a Bernabeu-style football stadium.

The model is built procedurally:
  * a green pitch with simple white markings in the centre
  * an elliptical, multi-tier seating bowl (lower blue ring, upper grey rings)
  * a cantilever roof ring around the top
  * vertical facade columns around the exterior
  * four rounded corner towers

Output format is the generic Blockbench "free" project format, so every cube
uses world-space coordinates and only Y-axis rotation (universally supported).
Solid-colour textures are embedded as base64 PNGs so the model looks right the
moment it is opened, while still being fully editable / re-texturable.
"""

import base64
import json
import math
import struct
import uuid
import zlib

RES = 16  # texture / project resolution (square)


# --------------------------------------------------------------------------- #
# Tiny PNG encoder (solid colour) so we can embed textures without Pillow.
# --------------------------------------------------------------------------- #
def solid_png_data_url(r, g, b, size=RES):
    raw = bytearray()
    row = bytes([r, g, b, 255]) * size
    for _ in range(size):
        raw.append(0)          # filter byte: none
        raw.extend(row)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        return out + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    return "data:image/png;base64," + base64.b64encode(png).decode()


# Texture palette ----------------------------------------------------------- #
PALETTE = [
    ("grass",    62, 140, 54),    # 0 pitch
    ("line",    235, 235, 235),   # 1 pitch markings / roof trim
    ("seat_lo",  38,  70, 150),   # 2 lower-tier blue seats
    ("seat_hi", 150, 158, 170),   # 3 upper-tier grey seats
    ("concrete",218, 216, 208),   # 4 white/cream facade
    ("roof",    198, 202, 210),   # 5 roof panels
    ("steel",   120, 126, 134),   # 6 towers / structure
]
TEX_INDEX = {name: i for i, (name, *_rgb) in enumerate(PALETTE)}


def build_textures():
    textures = []
    for i, (name, r, g, b) in enumerate(PALETTE):
        textures.append({
            "path": "",
            "name": f"{name}.png",
            "folder": "stadium",
            "namespace": "",
            "id": str(i),
            "width": RES,
            "height": RES,
            "uv_width": RES,
            "uv_height": RES,
            "particle": (name == "grass"),
            "use_as_default": False,
            "layers_enabled": False,
            "sync_to_project": "",
            "render_mode": "default",
            "render_sides": "auto",
            "frame_time": 1,
            "frame_order_type": "loop",
            "frame_order": "",
            "frame_interpolate": False,
            "visible": True,
            "internal": True,
            "saved": False,
            "uuid": str(uuid.uuid4()),
            "relative_path": "",
            "source": solid_png_data_url(r, g, b),
        })
    return textures


# --------------------------------------------------------------------------- #
# Cube helper
# --------------------------------------------------------------------------- #
def norm_angle(deg):
    return ((deg + 180.0) % 360.0) - 180.0


def faces_for(tex_name):
    tex = TEX_INDEX[tex_name]
    uv = [0, 0, RES, RES]
    return {side: {"uv": list(uv), "texture": tex}
            for side in ("north", "east", "south", "west", "up", "down")}


def cube(name, frm, to, tex, origin=None, ry=0.0, color=0):
    if origin is None:
        origin = [(frm[0] + to[0]) / 2, (frm[1] + to[1]) / 2, (frm[2] + to[2]) / 2]
    el = {
        "name": name,
        "box_uv": False,
        "rescale": False,
        "locked": False,
        "render_order": "default",
        "allow_mirror_modeling": True,
        "from": [round(v, 3) for v in frm],
        "to": [round(v, 3) for v in to],
        "autouv": 0,
        "color": color,
        "origin": [round(v, 3) for v in origin],
        "faces": faces_for(tex),
        "type": "cube",
        "uuid": str(uuid.uuid4()),
    }
    if abs(ry) > 1e-6:
        el["rotation"] = [0, round(norm_angle(ry), 3), 0]
    return el


def group(name, children, color=0, is_open=False):
    return {
        "name": name,
        "origin": [0, 0, 0],
        "rotation": [0, 0, 0],
        "color": color,
        "uuid": str(uuid.uuid4()),
        "export": True,
        "mirror_uv": False,
        "isOpen": is_open,
        "locked": False,
        "visibility": True,
        "autouv": 0,
        "children": [c["uuid"] for c in children],
    }


elements = []


def add(el):
    elements.append(el)
    return el


# --------------------------------------------------------------------------- #
# 1. Pitch
# --------------------------------------------------------------------------- #
def build_pitch():
    out = []
    PX, PZ = 66, 43          # pitch half-extents
    base_y, top_y = 0, 2
    out.append(add(cube("pitch", [-PX, base_y, -PZ], [PX, top_y, PZ], "grass", color=1)))

    lw = 0.6                 # line width
    ly0, ly1 = top_y, top_y + 0.5
    # touch / goal lines (rectangle border)
    out.append(add(cube("line_n", [-PX, ly0,  PZ - lw], [PX, ly1, PZ], "line", color=1)))
    out.append(add(cube("line_s", [-PX, ly0, -PZ], [PX, ly1, -PZ + lw], "line", color=1)))
    out.append(add(cube("line_e", [PX - lw, ly0, -PZ], [PX, ly1, PZ], "line", color=1)))
    out.append(add(cube("line_w", [-PX, ly0, -PZ], [-PX + lw, ly1, PZ], "line", color=1)))
    # half-way line + centre spot
    out.append(add(cube("line_mid", [-lw / 2, ly0, -PZ], [lw / 2, ly1, PZ], "line", color=1)))
    out.append(add(cube("centre", [-2, ly0, -2], [2, ly1, 2], "line", color=1)))
    return out


# --------------------------------------------------------------------------- #
# 2. Seating bowl (elliptical tiers)
# --------------------------------------------------------------------------- #
def build_bowl():
    out = []
    rings = 6
    seg = 72
    for r in range(rings):
        a = 80 + r * 11.0            # x semi-axis
        b = 57 + r * 9.0             # z semi-axis
        bottom = 2 + r * 6.0
        top = bottom + 15 + r * 2.0
        tex = "seat_lo" if r < 2 else ("seat_hi" if r < 4 else "concrete")
        # tile size scaled to ring circumference so neighbours slightly overlap
        circ = math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))
        half_w = (circ / seg) * 0.62
        half_d = 8.0 + r * 1.2
        for i in range(seg):
            theta = 2 * math.pi * i / seg
            cx = a * math.cos(theta)
            cz = b * math.sin(theta)
            ry = -math.degrees(theta)
            el = cube(
                f"tier{r}_{i}",
                [cx - half_w, bottom, cz - half_d],
                [cx + half_w, top, cz + half_d],
                tex, origin=[cx, (bottom + top) / 2, cz], ry=ry,
                color=(4 if r < 2 else 7),
            )
            out.append(add(el))
    return out


# --------------------------------------------------------------------------- #
# 3. Roof ring (cantilever over the top tier)
# --------------------------------------------------------------------------- #
def build_roof():
    out = []
    seg = 72
    a = 80 + 6 * 11.0            # just outside the outer tier
    b = 57 + 6 * 9.0
    y0 = 2 + 5 * 6.0 + 15 + 5 * 2.0      # ~ top of outer tier
    y1 = y0 + 5
    circ = math.pi * (3 * (a + b) - math.sqrt((3 * a + b) * (a + 3 * b)))
    half_w = (circ / seg) * 0.62
    inner = 14.0                # how far the roof reaches inward
    for i in range(seg):
        theta = 2 * math.pi * i / seg
        cx = a * math.cos(theta)
        cz = b * math.sin(theta)
        ry = -math.degrees(theta)
        out.append(add(cube(
            f"roof_{i}",
            [cx - half_w, y0, cz - inner],
            [cx + half_w, y1, cz + inner],
            "roof", origin=[cx, (y0 + y1) / 2, cz], ry=ry, color=6,
        )))
    # thin white leading trim on the inner edge
    for i in range(seg):
        theta = 2 * math.pi * i / seg
        ia, ib = a - 12, b - 9
        cx = ia * math.cos(theta)
        cz = ib * math.sin(theta)
        ry = -math.degrees(theta)
        out.append(add(cube(
            f"roof_trim_{i}",
            [cx - half_w, y0 - 1, cz - 2],
            [cx + half_w, y0 + 1, cz + 2],
            "line", origin=[cx, y0, cz], ry=ry, color=1,
        )))
    return out


# --------------------------------------------------------------------------- #
# 4. Facade columns (vertical exterior ribs)
# --------------------------------------------------------------------------- #
def build_facade():
    out = []
    cols = 56
    a = 80 + 6 * 11.0 + 4
    b = 57 + 6 * 9.0 + 4
    y0, y1 = 0, 2 + 5 * 6.0 + 15 + 5 * 2.0 + 5
    for i in range(cols):
        theta = 2 * math.pi * i / cols
        cx = a * math.cos(theta)
        cz = b * math.sin(theta)
        ry = -math.degrees(theta)
        out.append(add(cube(
            f"col_{i}",
            [cx - 3, y0, cz - 3],
            [cx + 3, y1, cz + 3],
            "concrete", origin=[cx, (y0 + y1) / 2, cz], ry=ry, color=4,
        )))
    return out


# --------------------------------------------------------------------------- #
# 5. Corner towers (rounded)
# --------------------------------------------------------------------------- #
def build_towers():
    out = []
    centres = [(118, 86), (-118, 86), (118, -86), (-118, -86)]
    ring = 14
    radius = 17.0
    y0, y1 = 0, 2 + 5 * 6.0 + 15 + 5 * 2.0 + 16
    for t, (ox, oz) in enumerate(centres):
        for i in range(ring):
            theta = 2 * math.pi * i / ring
            cx = ox + radius * math.cos(theta)
            cz = oz + radius * math.sin(theta)
            ry = -math.degrees(theta)
            out.append(add(cube(
                f"tower{t}_{i}",
                [cx - 3.4, y0, cz - 3.4],
                [cx + 3.4, y1, cz + 3.4],
                "concrete", origin=[cx, (y0 + y1) / 2, cz], ry=ry, color=2,
            )))
        # cap
        out.append(add(cube(
            f"tower{t}_cap",
            [ox - radius, y1 - 2, oz - radius],
            [ox + radius, y1 + 2, oz + radius],
            "steel", color=2,
        )))
    return out


# --------------------------------------------------------------------------- #
# Assemble
# --------------------------------------------------------------------------- #
def main():
    pitch = build_pitch()
    bowl = build_bowl()
    roof = build_roof()
    facade = build_facade()
    towers = build_towers()

    outliner = [
        group("Pitch", pitch, color=1),
        group("Stands", bowl, color=2),
        group("Roof", roof, color=6),
        group("Facade", facade, color=4),
        group("Towers", towers, color=3),
    ]

    model = {
        "meta": {
            "format_version": "4.10",
            "model_format": "free",
            "box_uv": False,
        },
        "name": "santiago_bernabeu",
        "model_identifier": "",
        "modded_entity_flip_y": True,
        "visible_box": [1, 1, 0],
        "variable_placeholders": "",
        "variable_placeholder_buttons": [],
        "timeline_setups": [],
        "unhandled_root_fields": {},
        "resolution": {"width": RES, "height": RES},
        "elements": elements,
        "outliner": outliner,
        "textures": build_textures(),
    }

    with open("models/santiago_bernabeu.bbmodel", "w") as fh:
        json.dump(model, fh)

    print(f"elements: {len(elements)}")
    print(f"groups  : {len(outliner)}")


if __name__ == "__main__":
    main()
