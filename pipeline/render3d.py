"""3D toy-brick style renderer (Blender via the `bpy` module, CPU, no GPU needed).

Builds a few simple scenes (classroom, courtroom, street, office, home) and blocky 3D characters
that walk in, talk (mouth flaps), swing their arms and jump when excited. One short clip is
rendered per script line, then main.py adds the voice and captions with ffmpeg.
"""
import math
import re
import subprocess
import time
from pathlib import Path

import bpy
from mathutils import Vector

from pipeline.characters import HAIR, SHIRT, SKIN, STYLES, normalize

SCENES = ["classroom", "courtroom", "street", "office", "home", "park", "kitchen", "plain", "town"]

# (wall colour, floor colour) pairs for the clean studio backdrop; one is picked per video
PLAIN_COLORS = [((120, 190, 235), (95, 165, 215)), ((245, 190, 120), (225, 165, 100)),
                ((150, 215, 170), (120, 190, 145)), ((200, 160, 235), (175, 135, 215)),
                ((240, 150, 160), (220, 125, 140)), ((245, 225, 130), (225, 205, 105))]
PLAIN = {"on": False, "idx": 0}
INK = (0.015, 0.015, 0.02)
SOFT = False   # set from cfg in render_story
_mats = {}


def _srgb(c):
    return tuple((v / 255.0) ** 2.2 for v in c)


def _mat(color):
    key = tuple(round(v, 4) for v in color)
    if key not in _mats:
        m = bpy.data.materials.new("m")
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*color, 1)
        b.inputs["Roughness"].default_value = 0.38
        _mats[key] = m
    return _mats[key]


def _box(size, loc, color, bevel=0.04, parent=None, bucket=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        bv = o.modifiers.new("b", "BEVEL")
        bv.width = bevel
        bv.segments = 2
    o.data.materials.append(_mat(color))
    if parent is not None:
        o.parent = parent
    if bucket is not None:
        bucket.append(o)
    return o


def _empty(loc, parent=None):
    e = bpy.data.objects.new("e", None)
    bpy.context.collection.objects.link(e)
    e.location = loc
    if parent is not None:
        e.parent = parent
    return e


# ---------------------------------------------------------------- scenes
def _room(b, floor, wall, wall2=None):
    _box((44, 44, 0.2), (0, 3, -0.1), _srgb(floor), 0, bucket=b)
    for o in (_box((44, 0.3, 30), (0, 8, 14), _srgb(wall), 0, bucket=b),
              _box((0.3, 44, 30), (-12, 3, 14), _srgb(wall2 or wall), 0, bucket=b),
              _box((0.3, 44, 30), (12, 3, 14), _srgb(wall2 or wall), 0, bucket=b)):
        o.visible_shadow = False   # big walls must not cast huge shadows over the scene


def build_scene(name):
    b = []
    if name == "plain":      # clean studio: one colour, no props - the characters are the show
        wall, floor = PLAIN_COLORS[PLAIN["idx"] % len(PLAIN_COLORS)]
        _box((60, 60, 0.2), (0, 6, -0.1), _srgb(floor), 0, bucket=b)
        _box((60, 0.3, 40), (0, 12, 19), _srgb(wall), 0, bucket=b).visible_shadow = False
    elif name == "town":      # THE town: the same village in every video (see pipeline/town.py)
        try:
            from pipeline.town import build as _bt
        except ImportError:
            from .town import build as _bt
        _bt(b, _box, _srgb, _mat, INK)
    elif name == "classroom":
        _room(b, (190, 150, 100), (240, 220, 170), (225, 200, 150))
        _box((6, 0.1, 2.6), (0, 7.8, 3.8), _srgb((30, 90, 60)), 0.04, bucket=b)       # blackboard
        _box((6.4, 0.12, 0.15), (0, 7.75, 2.45), _srgb((120, 80, 40)), 0.02, bucket=b)
        for x in (-6, 6):
            _box((2.2, 0.1, 2.6), (x, 7.8, 4.0), _srgb((150, 210, 255)), 0.02, bucket=b)  # windows
        for i, x in enumerate((-5.5, -2.0, 2.0, 5.5)):
            _box((1.8, 1.0, 0.15), (x, 4.2, 1.45), _srgb((200, 150, 90)), 0.03, bucket=b)
            _box((0.15, 0.15, 1.4), (x - 0.7, 4.2, 0.7), _srgb((90, 90, 100)), 0.0, bucket=b)
            _box((0.15, 0.15, 1.4), (x + 0.7, 4.2, 0.7), _srgb((90, 90, 100)), 0.0, bucket=b)
        _box((2.6, 1.2, 1.0), (7.0, 6.0, 0.5), _srgb((140, 90, 50)), 0.03, bucket=b)   # teacher desk
        _box((0.9, 0.12, 0.9), (-3.6, 7.75, 6.2), _srgb((250, 250, 250)), 0.2, bucket=b)  # wall clock
        _box((0.06, 0.14, 0.3), (-3.6, 7.7, 6.35), INK, 0.0, bucket=b)
        for i, (px, col) in enumerate(((3.8, (240, 90, 90)), (5.2, (90, 160, 240)), (6.6, (250, 200, 60)))):
            _box((0.9, 0.06, 1.2), (px, 7.78, 5.6), _srgb(col), 0.02, bucket=b)       # posters
    elif name == "courtroom":
        _room(b, (160, 115, 75), (215, 170, 120), (200, 155, 110))
        _box((7, 1.6, 1.8), (0, 6.0, 0.9), _srgb((110, 65, 35)), 0.04, bucket=b)       # judge bench
        _box((7.4, 1.8, 0.2), (0, 6.0, 1.85), _srgb((90, 50, 28)), 0.03, bucket=b)
        _box((0.6, 0.6, 1.2), (0, 6.0, 2.5), _srgb((60, 40, 30)), 0.05, bucket=b)      # gavel block
        _box((2.0, 0.1, 3.0), (-5.5, 7.8, 4.2), _srgb((30, 60, 140)), 0.02, bucket=b)  # banner
        _box((2.0, 0.1, 3.0), (5.5, 7.8, 4.2), _srgb((150, 30, 40)), 0.02, bucket=b)
        for x in (-5.5, 5.5):
            _box((3.0, 0.8, 0.9), (x, 3.5, 0.45), _srgb((100, 60, 35)), 0.03, bucket=b)
        _box((0.5, 0.5, 1.6), (-1.6, 6.0, 2.6), _srgb((235, 200, 90)), 0.1, bucket=b)    # scales of justice
        _box((1.8, 0.1, 0.1), (-1.6, 6.0, 3.5), _srgb((235, 200, 90)), 0.02, bucket=b)
        for sx in (-2.5, -0.7):
            _box((0.5, 0.5, 0.08), (sx, 6.0, 3.3), _srgb((235, 200, 90)), 0.03, bucket=b)
    elif name == "street":
        _box((60, 60, 0.2), (0, 6, -0.1), _srgb((95, 170, 80)), 0, bucket=b)           # grass
        _box((60, 4.0, 0.22), (0, 1.0, -0.1), _srgb((80, 80, 90)), 0, bucket=b)       # road
        _box((60, 1.6, 0.25), (0, 4.0, -0.08), _srgb((190, 190, 195)), 0, bucket=b)   # sidewalk
        cols = [(230, 120, 90), (240, 200, 90), (110, 160, 230), (200, 110, 190), (120, 200, 150)]
        for i, x in enumerate((-8, -3.5, 1, 5.5, 10)):
            hgt = 5 + (i % 3) * 1.6
            c = cols[i % len(cols)]
            _box((3.8, 3.0, hgt), (x, 9.0, hgt / 2), _srgb(c), 0.05, bucket=b)
            _box((3.8, 0.1, 0.9), (x, 7.45, hgt * 0.55), _srgb((170, 220, 255)), 0.02, bucket=b)
            _box((1.0, 0.1, 1.8), (x, 7.45, 0.9), _srgb((90, 60, 40)), 0.02, bucket=b)
        for x in (-5, 3):
            _box((0.25, 0.25, 4.2), (x, 3.2, 2.1), _srgb((70, 70, 80)), 0.02, bucket=b)   # lamp post
            _box((0.9, 0.5, 0.3), (x + 0.4, 3.2, 4.3), _srgb((255, 240, 170)), 0.05, bucket=b)
        car = [_box((3.4, 1.7, 1.0), (-1.5, 1.2, 0.7), _srgb((220, 60, 60)), 0.12, bucket=b),    # car
               _box((1.9, 1.6, 0.8), (-1.3, 1.2, 1.5), _srgb((170, 220, 255)), 0.1, bucket=b)]
        for wx in (-2.5, -0.5):
            car.append(_box((0.7, 0.2, 0.7), (wx, 0.3, 0.35), INK, 0.1, bucket=b))
        for o in car:
            o["anim"], o["bx"] = "car", o.location.x
        for cx, cz in ((-6, 13), (3, 15), (9, 12)):
            c_ = _box((4.0, 1.5, 1.2), (cx, 20, cz), _srgb((255, 255, 255)), 0.4, bucket=b)    # clouds
            c_["anim"], c_["bx"] = "cloud", cx
        for x in (-6, 7):
            _box((0.5, 0.5, 2.2), (x, 5.5, 1.1), _srgb((110, 75, 40)), 0.03, bucket=b)   # tree
            _box((2.2, 2.2, 1.8), (x, 5.5, 3.1), _srgb((60, 150, 60)), 0.2, bucket=b)
    elif name == "park":
        _box((60, 60, 0.2), (0, 6, -0.1), _srgb((105, 180, 85)), 0, bucket=b)
        _box((60, 0.3, 30), (0, 14, 14), _srgb((150, 205, 245)), 0, bucket=b).visible_shadow = False
        _box((3.2, 40, 0.06), (0, 5, 0.02), _srgb((214, 190, 140)), 0, bucket=b)            # path
        for x, y in ((-7, 6), (-3.5, 9), (5, 7), (8.5, 10), (-9.5, 11)):
            _box((0.6, 0.6, 2.4), (x, y, 1.2), _srgb((110, 75, 40)), 0.03, bucket=b)
            _box((2.6, 2.6, 2.2), (x, y, 3.4), _srgb((55, 150, 70)), 0.25, bucket=b)
        _box((2.4, 0.6, 0.15), (4.8, 4.2, 0.8), _srgb((150, 100, 60)), 0.02, bucket=b)      # bench
        _box((2.4, 0.15, 0.7), (4.8, 4.5, 1.2), _srgb((150, 100, 60)), 0.02, bucket=b)
        for cx, cz in ((-6, 13), (3, 15), (9, 12)):
            c_ = _box((4.0, 1.5, 1.2), (cx, 12, cz), _srgb((255, 255, 255)), 0.4, bucket=b)
            c_["anim"], c_["bx"] = "cloud", cx
    elif name == "kitchen":
        _room(b, (235, 225, 205), (250, 235, 195), (240, 215, 170))
        _box((12, 1.4, 1.6), (0, 7.2, 0.8), _srgb((170, 120, 80)), 0.03, bucket=b)          # counter
        _box((12, 1.5, 0.12), (0, 7.2, 1.65), _srgb((235, 235, 240)), 0.02, bucket=b)
        _box((1.8, 1.4, 4.2), (-7.5, 7.0, 2.1), _srgb((225, 230, 240)), 0.06, bucket=b)    # fridge
        _box((3.2, 0.5, 1.2), (3.0, 7.55, 4.2), _srgb((200, 150, 100)), 0.03, bucket=b)    # shelf cabinet
        _box((2.2, 1.6, 0.18), (4.0, 3.6, 1.55), _srgb((200, 110, 80)), 0.02, bucket=b)    # table
        for lx in (3.1, 4.9):
            _box((0.15, 0.15, 1.5), (lx, 3.6, 0.75), _srgb((120, 80, 50)), 0.01, bucket=b)
    elif name == "office":
        _room(b, (150, 150, 160), (225, 230, 240), (210, 215, 230))
        _box((3.4, 1.4, 0.18), (0, 6.2, 1.5), _srgb((190, 150, 100)), 0.03, bucket=b)   # desk
        for x in (-1.5, 1.5):
            _box((0.18, 1.2, 1.4), (x, 6.2, 0.7), _srgb((120, 120, 130)), 0.0, bucket=b)
        _box((1.2, 0.12, 0.8), (0, 6.5, 2.2), _srgb((30, 30, 40)), 0.03, bucket=b)      # monitor
        _box((0.12, 0.12, 0.4), (0, 6.5, 1.75), _srgb((60, 60, 70)), 0.0, bucket=b)
        _box((3.0, 0.1, 2.0), (-5.5, 7.8, 4.2), _srgb((150, 210, 255)), 0.02, bucket=b)
        _box((3.6, 0.1, 2.2), (5.5, 7.8, 4.4), _srgb((250, 250, 250)), 0.03, bucket=b)    # whiteboard
        for i in range(3):
            _box((2.4 - 0.5 * i, 0.04, 0.1), (5.4, 7.72, 5.0 - 0.5 * i), _srgb((60, 120, 220)), 0.0, bucket=b)
        for x in (-7, 7):
            _box((0.9, 0.9, 0.9), (x, 6.0, 0.45), _srgb((140, 90, 50)), 0.05, bucket=b)  # plant pot
            _box((1.4, 1.4, 1.4), (x, 6.0, 1.6), _srgb((60, 160, 70)), 0.2, bucket=b)
    else:  # home
        _room(b, (200, 170, 130), (250, 225, 200), (240, 205, 175))
        _box((6, 1.2, 1.1), (0, 7.0, 0.55), _srgb((235, 235, 240)), 0.04, bucket=b)     # counter
        _box((6, 0.1, 1.6), (0, 7.8, 2.4), _srgb((250, 250, 250)), 0.02, bucket=b)
        _box((2.2, 1.4, 0.15), (5.5, 4.5, 1.4), _srgb((170, 110, 60)), 0.03, bucket=b)  # table
        _box((0.15, 0.15, 1.3), (5.5, 4.5, 0.7), _srgb((120, 80, 40)), 0.0, bucket=b)
        _box((1.8, 0.1, 1.8), (-6, 7.8, 4.0), _srgb((150, 210, 255)), 0.02, bucket=b)
        _box((4.0, 1.6, 0.9), (-3.0, 5.2, 0.45), _srgb((90, 110, 190)), 0.15, bucket=b)    # sofa
        _box((4.0, 0.5, 1.0), (-3.0, 5.9, 1.1), _srgb((90, 110, 190)), 0.15, bucket=b)
        _box((0.3, 0.3, 3.0), (-6.5, 5.5, 1.5), _srgb((70, 70, 80)), 0.02, bucket=b)       # lamp
        _box((1.1, 1.1, 0.8), (-6.5, 5.5, 3.2), _srgb((255, 235, 160)), 0.1, bucket=b)
        _box((5.0, 3.0, 0.05), (1.0, 3.5, 0.03), _srgb((200, 90, 90)), 0.0, bucket=b)      # rug
    return b


SKY = {"plain": (0.55, 0.6, 0.7), "town": (0.62, 0.82, 1.0), "classroom": (0.8, 0.9, 1.0), "courtroom": (0.8, 0.85, 0.9), "street": (0.95, 0.80, 0.68),
       "office": (0.85, 0.9, 1.0), "home": (0.9, 0.9, 0.95),
       "park": (0.6, 0.8, 1.0), "kitchen": (0.95, 0.9, 0.8)}


# ---------------------------------------------------------------- props people hold
def _ball(r, loc, color, parent, bucket):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=14, ring_count=8, location=loc)
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    o.data.materials.append(_mat(color))
    o.parent = parent
    bucket.append(o)
    return o


def _c(rgb):
    return _srgb(rgb)


def build_prop(kind, parent, bucket):
    """Upright item centred on the hand (z up). Everything is built from boxes/spheres."""
    B = lambda size, loc, col, bev=0.03: _box(size, loc, _c(col), bev, parent, bucket)
    if kind == "umbrella":
        B((0.08, 0.08, 1.7), (0, 0, 0.5), (60, 40, 30), 0.01)
        B((1.9, 1.9, 0.18), (0, 0, 1.45), (225, 60, 70), 0.12)
        B((1.1, 1.1, 0.2), (0, 0, 1.62), (235, 80, 90), 0.1)
    elif kind == "balloon":
        B((0.03, 0.03, 1.2), (0, 0, 0.6), (240, 240, 240), 0.0)
        _ball(0.5, (0, 0, 1.55), _c((235, 60, 90)), parent, bucket)
    elif kind == "sword":
        B((0.14, 0.05, 1.9), (0, 0, 1.0), (205, 210, 225), 0.01)
        B((0.7, 0.12, 0.12), (0, 0, 0.1), (200, 160, 50), 0.02)
        B((0.12, 0.12, 0.4), (0, 0, -0.15), (110, 60, 40), 0.02)
    elif kind == "phone":
        B((0.55, 0.08, 0.95), (0, 0, 0.3), (30, 30, 36), 0.04)
        B((0.45, 0.02, 0.8), (0, -0.05, 0.3), (90, 190, 255), 0.01)
    elif kind == "cake":
        B((1.2, 1.2, 0.1), (0, 0, 0.0), (235, 235, 240), 0.02)
        B((0.95, 0.95, 0.5), (0, 0, 0.3), (245, 150, 180), 0.06)
        B((0.7, 0.7, 0.25), (0, 0, 0.7), (255, 245, 240), 0.05)
        B((0.07, 0.07, 0.35), (0, 0, 1.0), (255, 220, 70), 0.01)
    elif kind == "key":
        _ball(0.28, (0, 0, 0.75), _c((240, 200, 60)), parent, bucket)
        B((0.1, 0.06, 0.9), (0, 0, 0.1), (240, 200, 60), 0.01)
        B((0.3, 0.06, 0.12), (0.15, 0, -0.2), (240, 200, 60), 0.01)
    elif kind == "book":
        B((0.85, 0.28, 1.1), (0, 0, 0.4), (70, 110, 220), 0.04)
        B((0.75, 0.3, 1.0), (0.02, 0.0, 0.4), (250, 245, 230), 0.02)
    elif kind == "ball":
        _ball(0.55, (0, 0, 0.5), _c((250, 130, 40)), parent, bucket)
    elif kind == "flower":
        B((0.06, 0.06, 1.2), (0, 0, 0.5), (60, 150, 60), 0.0)
        _ball(0.32, (0, 0, 1.2), _c((250, 110, 170)), parent, bucket)
        _ball(0.14, (0, -0.2, 1.2), _c((255, 220, 70)), parent, bucket)
    elif kind == "pizza":
        B((1.3, 1.3, 0.12), (0, 0, 0.3), (230, 180, 100), 0.04)
        B((1.1, 1.1, 0.06), (0, 0, 0.38), (215, 70, 50), 0.02)
        for x, y in ((-0.3, 0.2), (0.3, -0.2), (0.2, 0.35)):
            B((0.22, 0.22, 0.05), (x, y, 0.43), (150, 40, 40), 0.03)
    elif kind == "hammer":
        B((0.12, 0.12, 1.5), (0, 0, 0.5), (130, 85, 50), 0.02)
        B((0.9, 0.4, 0.4), (0, 0, 1.35), (130, 135, 150), 0.04)
    elif kind == "trophy":
        B((0.7, 0.7, 0.18), (0, 0, 0.1), (60, 50, 50), 0.02)
        B((0.14, 0.14, 0.6), (0, 0, 0.5), (245, 200, 60), 0.02)
        B((0.8, 0.8, 0.6), (0, 0, 1.05), (250, 205, 60), 0.1)
    elif kind == "icecream":
        B((0.45, 0.45, 0.8), (0, 0, 0.1), (225, 170, 100), 0.04)
        _ball(0.42, (0, 0, 0.75), _c((250, 160, 200)), parent, bucket)
        _ball(0.32, (0, 0, 1.15), _c((250, 245, 235)), parent, bucket)
    elif kind == "sandwich":
        B((1.1, 0.7, 0.2), (0, 0, 0.1), (230, 190, 120), 0.07)
        B((1.0, 0.65, 0.12), (0, 0, 0.27), (90, 190, 80), 0.02)
        B((1.0, 0.65, 0.12), (0, 0, 0.38), (225, 90, 70), 0.02)
        B((1.1, 0.7, 0.2), (0, 0, 0.55), (230, 190, 120), 0.07)
    elif kind == "coin":
        B((0.9, 0.12, 0.9), (0, 0, 0.4), (250, 205, 60), 0.12)
    elif kind == "crown":
        B((0.9, 0.9, 0.3), (0, 0, 0.3), (250, 205, 60), 0.05)
        for x, y in ((-0.35, -0.35), (0.35, -0.35), (-0.35, 0.35), (0.35, 0.35), (0, 0)):
            B((0.18, 0.18, 0.35), (x, y, 0.62), (250, 205, 60), 0.03)
        _ball(0.1, (0, -0.2, 0.5), _c((220, 50, 70)), parent, bucket)
    elif kind == "bucket":
        B((0.85, 0.85, 0.7), (0, 0, 0.3), (70, 130, 220), 0.1)
        B((0.7, 0.7, 0.05), (0, 0, 0.66), (110, 190, 255), 0.02)
        B((0.9, 0.06, 0.06), (0, 0, 0.95), (120, 120, 130), 0.01)
    elif kind == "teddy":
        _ball(0.45, (0, 0, 0.4), _c((170, 115, 70)), parent, bucket)
        _ball(0.32, (0, 0, 1.0), _c((170, 115, 70)), parent, bucket)
        _ball(0.12, (-0.25, 0, 1.25), _c((170, 115, 70)), parent, bucket)
        _ball(0.12, (0.25, 0, 1.25), _c((170, 115, 70)), parent, bucket)
        _ball(0.1, (0, -0.28, 0.98), _c((60, 40, 30)), parent, bucket)
    elif kind == "camera":
        B((0.95, 0.5, 0.65), (0, 0, 0.4), (50, 50, 58), 0.06)
        _ball(0.26, (0, -0.3, 0.42), _c((120, 190, 255)), parent, bucket)
        B((0.25, 0.2, 0.15), (-0.28, 0, 0.8), (230, 60, 60), 0.02)
    elif kind == "guitar":
        _ball(0.5, (0, 0, 0.1), _c((200, 120, 60)), parent, bucket)
        _ball(0.38, (0, 0, 0.72), _c((200, 120, 60)), parent, bucket)
        B((0.1, 0.08, 1.2), (0, 0, 1.35), (90, 55, 35), 0.01)
        B((0.2, 0.08, 0.3), (0, 0, 2.0), (60, 40, 30), 0.02)
    elif kind == "fish":
        _ball(0.5, (0, 0, 0.5), _c((90, 170, 230)), parent, bucket)
        B((0.5, 0.06, 0.55), (0.55, 0, 0.5), (60, 130, 200), 0.02)
        _ball(0.08, (-0.3, -0.35, 0.65), _c((20, 20, 30)), parent, bucket)
    else:
        return False
    return True


PROP_KINDS = ["umbrella", "balloon", "sword", "phone", "cake", "key", "book", "ball", "flower",
              "pizza", "hammer", "trophy", "icecream", "sandwich", "coin", "crown", "bucket", "teddy", "camera", "guitar", "fish"]


# ---------------------------------------------------------------- characters
class Actor:
    def __init__(self, name, look, slot_x, is_pete=False, index=0):
        look = normalize(look, index)
        self.name, self.slot_x, self.is_pete = name, slot_x, is_pete
        skin, hair, shirt = (_srgb(SKIN[look["skin"]]), _srgb(HAIR[look["hair"]]),
                             _srgb(SHIRT[look["shirt"]]))
        pants = tuple(v * 0.35 for v in shirt) if not is_pete else _srgb((40, 60, 130))
        self.objs = []
        self.root = _empty((0, 0, 0))
        self.hipL = _empty((-0.26, 0, 1.1), self.root)
        self.hipR = _empty((0.26, 0, 1.1), self.root)
        self.shL = _empty((-0.75, 0, 2.1), self.root)
        self.shR = _empty((0.75, 0, 2.1), self.root)
        self.hand = _empty((0, -0.05, -0.95), self.shR)      # held items live here (kept upright in pose())
        self.hand.scale = (1.25, 1.25, 1.25)
        self.props, self.cur_prop = {}, None
        self.neck = _empty((0, 0, 2.1), self.root)
        _box((1.0, 0.5, 1.0), (0, 0, 1.6), shirt, 0.09, self.root, self.objs)
        _box((0.48, 0.5, 1.1), (0, 0, -0.55), pants, 0.04, self.hipL, self.objs)
        _box((0.48, 0.5, 1.1), (0, 0, -0.55), pants, 0.04, self.hipR, self.objs)
        for sh in (self.shL, self.shR):       # sleeve + hand
            _box((0.47, 0.47, 0.55), (0, 0, -0.27), shirt, 0.04, sh, self.objs)
            _box((0.43, 0.43, 0.48), (0, 0, -0.76), skin, 0.05, sh, self.objs)
        for hip in (self.hipL, self.hipR):    # shoes
            _box((0.5, 0.66, 0.14), (0, -0.07, -1.05), (0.03, 0.03, 0.04), 0.04, hip, self.objs)
        _box((0.62, 0.02, 0.14), (0, -0.26, 1.9), tuple(min(1.0, v * 1.5 + 0.05) for v in shirt),
             0.01, self.root, self.objs)      # chest stripe
        _box((0.85, 0.85, 0.85), (0, 0, 0.45), skin, 0.17, self.neck, self.objs)
        for ex in (-0.47, 0.47):                                            # ears
            _box((0.10, 0.17, 0.24), (ex, 0.02, 0.42), skin, 0.04, self.neck, self.objs)
        _box((0.11, 0.10, 0.11), (0, -0.46, 0.38), tuple(min(1, v * 1.12) for v in skin), 0.04,
             self.neck, self.objs)                                          # nose
        for ex in (-0.3, 0.3):                                              # cheeks
            _box((0.13, 0.02, 0.08), (ex, -0.43, 0.33), (0.9, 0.35, 0.32), 0.02, self.neck, self.objs)
        _box((0.7, 0.55, 0.16), (0, 0, 0.0), tuple(min(1.0, v * 1.4 + 0.08) for v in shirt), 0.05,
             self.neck, self.objs)                                          # collar
        _box((1.02, 0.52, 0.14), (0, 0, 1.0), (0.05, 0.05, 0.06), 0.03, self.root, self.objs)   # belt
        self.eyes = [_box((0.10, 0.02, 0.17), (ex, -0.43, 0.55), INK, 0.01, self.neck, self.objs)
                     for ex in (-0.2, 0.2)]
        self.brows = [_box((0.20, 0.02, 0.045), (ex, -0.43, 0.74), INK, 0.01, self.neck, self.objs)
                      for ex in (-0.2, 0.2)]
        self.smile = [_box((0.06, 0.02, 0.06), (sx, -0.43, 0.30), INK, 0.01, self.neck, self.objs)
                      for sx in (-0.2, 0.2)]
        self.mouth_closed = _box((0.36, 0.02, 0.06), (0, -0.43, 0.27), INK, 0.01, self.neck, self.objs)
        self.mouth_open = _box((0.30, 0.02, 0.20), (0, -0.43, 0.24), (0.25, 0.02, 0.04), 0.02,
                               self.neck, self.objs)
        self._hair(look, hair, shirt)
        if look["accessory"] == "glasses":
            for ex in (-0.2, 0.2):
                _box((0.26, 0.02, 0.22), (ex, -0.45, 0.55), INK, 0.01, self.neck, self.objs)
                _box((0.18, 0.025, 0.14), (ex, -0.46, 0.55), skin, 0.01, self.neck, self.objs)
        if look["accessory"] == "beard":
            _box((0.86, 0.1, 0.3), (0, -0.40, 0.14), _srgb((50, 32, 22)), 0.03, self.neck, self.objs)
        self.set_visible(False)

    def _hair(self, look, hair, shirt):
        st, acc, n = look["hair_style"], look["accessory"], self.neck
        o = self.objs
        if st == "spiky":
            for i, x in enumerate((-0.3, -0.1, 0.1, 0.3)):
                _box((0.18, 0.5, 0.25 + 0.08 * (i % 2)), (x, 0, 0.95), hair, 0.03, n, o)
        elif st == "cap":
            _box((0.9, 0.9, 0.22), (0, 0, 0.9), shirt, 0.05, n, o)
            _box((0.7, 0.5, 0.06), (0, -0.55, 0.83), shirt, 0.02, n, o)
        elif st == "long":
            _box((0.92, 0.92, 0.22), (0, 0, 0.9), hair, 0.05, n, o)
            _box((0.92, 0.2, 0.95), (0, 0.4, 0.3), hair, 0.05, n, o)
            for sx in (-0.45, 0.45):
                _box((0.12, 0.7, 0.9), (sx, 0.1, 0.25), hair, 0.04, n, o)
        elif st == "bun":
            _box((0.9, 0.9, 0.2), (0, 0, 0.9), hair, 0.05, n, o)
            _box((0.3, 0.3, 0.3), (0, 0.15, 1.15), hair, 0.08, n, o)
        elif st == "curly":
            for x in (-0.3, 0, 0.3):
                for y in (-0.2, 0.2):
                    _box((0.3, 0.3, 0.3), (x, y, 0.95), hair, 0.1, n, o)
        if acc == "hat":
            _box((1.2, 1.2, 0.08), (0, 0, 0.92), INK, 0.02, n, o)
            _box((0.7, 0.7, 0.6), (0, 0, 1.22), INK, 0.03, n, o)

    def set_prop(self, kind):
        kind = str(kind or "").strip().lower()
        if kind not in PROP_KINDS:
            kind = None
        if kind and kind not in self.props:
            bucket = []
            build_prop(kind, self.hand, bucket)
            self.props[kind] = bucket
        self.cur_prop = kind
        self._vis = getattr(self, "_vis", False)
        self.set_visible(self._vis)

    def set_visible(self, vis):
        self._vis = vis
        for o in self.objs:
            o.hide_render = not vis
            o.hide_viewport = not vis
        for k, bucket in self.props.items():
            for o in bucket:
                o.hide_render = not (vis and k == self.cur_prop)
                o.hide_viewport = o.hide_render

    def pose(self, t, speaking, excited, walking, x, y, yaw, act=None):
        r = self.root
        hop = 0.28 * abs(math.sin(6 * t)) if (excited and speaking) else 0.0
        r.location = (x, y, 0.04 * math.sin(3 * t) + hop)
        r.rotation_euler = (0, 0, yaw)
        swing = 0.7 * math.sin(10 * t) if walking else (0.35 * math.sin(8 * t) if speaking else 0.05 * math.sin(2 * t))
        self.hipL.rotation_euler = (swing if walking else 0, 0, 0)
        self.hipR.rotation_euler = (-swing if walking else 0, 0, 0)
        self.shL.rotation_euler = (-swing, 0, 0.12)
        if excited and speaking and not self.cur_prop:
            self.shR.rotation_euler = (0, -2.5 + 0.3 * math.sin(12 * t), 0)
        elif self.cur_prop:
            self.shR.rotation_euler = (-1.0 + 0.06 * math.sin(3 * t), 0, -0.12)
        else:
            self.shR.rotation_euler = (swing, 0, -0.12)
        if act:
            self._act(act, t, x, y, yaw)
        self.hand.rotation_euler = (-self.shR.rotation_euler[0], 0, 0)
        self.neck.rotation_euler = (0.08 * math.sin(7 * t) if speaking else 0.02 * math.sin(2 * t), 0, 0)
        open_ = speaking and int(t * 7) % 2 == 0
        self.mouth_open.hide_render = not open_
        self.mouth_closed.hide_render = open_
        for sm in self.smile:
            sm.hide_render = open_
        blink = 0.15 if (t % 2.7) < 0.13 else 1.0
        for e in self.eyes:
            e.scale[2] = blink
        lift = (0.06 if (excited and speaking) else 0.0) + (0.02 * math.sin(9 * t) if speaking else 0.0)
        for i, br in enumerate(self.brows):
            br.location.z = 0.74 + lift
            br.rotation_euler[1] = (0.18 if i == 0 else -0.18) * (1.6 if (excited and speaking) else 0.4)

    def _act(self, act, t, x, y, yaw):
        """Everybody visibly obeys the Mayor's law: spin, highfive, hop, dance, freeze, wave, clap, bow, fall, run..."""
        r, S = self.root, math.sin
        zero = (0, 0, 0)
        if act == "spin":
            r.rotation_euler = (0, 0, yaw + 7.0 * t)
            r.location = (x, y, 0.1 * abs(S(5 * t)))
            self.shR.rotation_euler, self.shL.rotation_euler = (0, -1.45, 0), (0, 1.45, 0)
        elif act == "hop":
            r.location = (x, y, 0.55 * abs(S(7 * t)))
            self.shR.rotation_euler, self.shL.rotation_euler = (0, -2.6, 0), (0, 2.6, 0)
        elif act == "dance":
            r.rotation_euler = (0, 0, yaw + 0.55 * S(6 * t))
            r.location = (x, y, 0.18 * abs(S(6 * t)))
            self.shR.rotation_euler = (0, -2.0 + 0.7 * S(6 * t), 0)
            self.shL.rotation_euler = (0, 2.0 + 0.7 * S(6 * t + 2.2), 0)
            self.hipL.rotation_euler, self.hipR.rotation_euler = (0.4 * S(6 * t), 0, 0), (-0.4 * S(6 * t), 0, 0)
        elif act == "highfive":
            r.location = (x, y, 0.12 * abs(S(5 * t)))
            self.shR.rotation_euler = (-1.9 + 0.15 * S(5 * t), 0, 0)
            self.shL.rotation_euler = (0, 0, 0.12)
        elif act == "wave":
            self.shR.rotation_euler = (0, -2.55 + 0.35 * S(11 * t), 0)
        elif act == "clap":
            self.shR.rotation_euler = (-1.4, 0, 0.3 * S(14 * t))
            self.shL.rotation_euler = (-1.4, 0, -0.3 * S(14 * t))
        elif act == "bow":
            r.rotation_euler = (0.8 * (0.5 + 0.5 * S(2.6 * t - 1.2)), 0, yaw)
        elif act == "fall":
            k = min(1.0, t * 2.2)
            r.rotation_euler = (-1.5 * k, 0, yaw)
            r.location = (x, y, 0.45 * k)
            self.shR.rotation_euler, self.shL.rotation_euler = (0, -1.2, 0), (0, 1.2, 0)
        elif act == "freeze":
            r.location = (x, y, 0)
            r.rotation_euler = (0, 0, yaw)
            self.hipL.rotation_euler = self.hipR.rotation_euler = zero
            self.shR.rotation_euler, self.shL.rotation_euler = (-1.5, 0, -0.12), (0, 0, 0.12)
        elif act == "march":
            sw = 0.8 * S(9 * t)
            self.hipL.rotation_euler, self.hipR.rotation_euler = (sw, 0, 0), (-sw, 0, 0)
            self.shL.rotation_euler, self.shR.rotation_euler = (-sw, 0, 0.1), (sw, 0, -0.1)
            r.location = (x, y, 0.06 * abs(S(9 * t)))
        elif act == "jumpingjack":
            k = 0.5 + 0.5 * S(8 * t)
            r.location = (x, y, 0.4 * abs(S(8 * t)))
            self.shR.rotation_euler, self.shL.rotation_euler = (0, -1.0 - 1.6 * k, 0), (0, 1.0 + 1.6 * k, 0)
            self.hipR.rotation_euler, self.hipL.rotation_euler = (0, -0.45 * k, 0), (0, 0.45 * k, 0)
        elif act == "shiver":
            r.location = (x + 0.05 * S(45 * t), y, 0)
            r.rotation_euler = (0, 0, yaw)
            self.shR.rotation_euler, self.shL.rotation_euler = (-1.3, 0, 0.9), (-1.3, 0, -0.9)
        elif act == "squat":
            k = 0.5 + 0.5 * S(5 * t)
            r.location = (x, y, -0.45 * k)
            self.hipL.rotation_euler, self.hipR.rotation_euler = (-1.0 * k, 0, 0), (-1.0 * k, 0, 0)
            self.shR.rotation_euler, self.shL.rotation_euler = (-1.4, 0, 0), (-1.4, 0, 0)
        elif act == "sway":
            r.rotation_euler = (0, 0.3 * S(4 * t), yaw)
            r.location = (x, y, 0)
            self.shR.rotation_euler, self.shL.rotation_euler = (0, -1.5 + 0.3 * S(4 * t), 0), (0, 1.5 + 0.3 * S(4 * t), 0)
        elif act == "run":
            sw = 1.0 * S(16 * t)
            self.hipL.rotation_euler, self.hipR.rotation_euler = (sw, 0, 0), (-sw, 0, 0)
            self.shL.rotation_euler, self.shR.rotation_euler = (-sw, 0, 0.12), (sw, 0, -0.12)
            r.location = (x, y, 0.12 * abs(S(8 * t)))


ACTIONS = ("spin", "highfive", "hop", "dance", "backwards", "freeze", "wave", "run", "fall", "clap", "bow",
           "march", "jumpingjack", "shiver", "squat", "sway")


# ---------------------------------------------------------------- engine
def _setup(width, height, samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _mats.clear()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    c = sc.cycles
    c.device, c.samples, c.use_denoising = "CPU", samples, True
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 2, 1, 0
    c.transmission_bounces = 0
    c.caustics_reflective = c.caustics_refractive = False
    sc.render.resolution_x, sc.render.resolution_y = width, height
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    try:                                   # AgX/Filmic washes blue skies out to lilac/pink: use true colours
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.look = "None"
    except Exception:
        pass
    bpy.ops.object.camera_add(location=(0, -10.5, 3.0), rotation=(math.radians(88.5), 0, 0))
    cam = bpy.context.object
    cam.data.lens = 38
    cam.data.clip_end = 300
    sc.camera = cam
    bpy.ops.object.light_add(type="SUN", location=(4, -6, 10))
    sun = bpy.context.object
    sun.data.energy = 4.0
    sun.data.color = (1.0, 0.95, 0.86)
    sun.data.angle = math.radians(7 if SOFT else 0.5)      # soft shadows cost a lot of render time
    sun.rotation_euler = (math.radians(52), math.radians(10), math.radians(30))
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    return sc, cam


def render_story(script, durations, workdir, cfg, speaker_voices=None):
    """Renders one mp4 per script line. durations: seconds per line (audio length + pause).
    Returns a list of clip paths (silent, 1080x1920, 30fps)."""
    v = cfg["video"]
    rw, rh = int(v.get("render_width", 540)), int(v.get("render_height", 960))
    fps = int(v.get("render_fps", 10))
    samples = int(v.get("render_samples", 4))
    budget = float(v.get("render_budget_min", 40)) * 60       # aim to finish rendering within this
    hard_limit = float(v.get("render_hard_limit_min", 95)) * 60  # beyond this: give up (2D fallback)
    t_start, spf = time.time(), None
    global SOFT
    SOFT = bool(v.get("render_soft_shadows", False))
    workdir = Path(workdir)
    sc, cam = _setup(rw, rh, samples)
    sun_obj = [o for o in bpy.data.objects if o.type == 'LIGHT'][0]

    # scenes
    PLAIN["on"] = bool(cfg.get("plain_background", True))
    PLAIN["idx"] = sum(ord(ch) for ch in str(script.get("topic", ""))) % len(PLAIN_COLORS)
    SKY["plain"] = _srgb(PLAIN_COLORS[PLAIN["idx"]][0])
    FIXED = bool(cfg.get("fixed_town", True))
    INTERIORS = ("home", "kitchen", "classroom", "courtroom", "office")
    use_int = FIXED and bool(cfg.get("town_interiors", True)) and any(
        str(l.get("scene", "")).lower() in INTERIORS for l in script.get("lines", []))
    names = (["town"] if FIXED else ["plain"] if PLAIN["on"] else SCENES[:-2])
    if use_int:       # only build the rooms this episode actually visits
        names += sorted({str(l.get("scene", "")).lower() for l in script.get("lines", [])
                         if str(l.get("scene", "")).lower() in INTERIORS})
    scenes = {n: build_scene(n) for n in names}

    shot_len = float(cfg.get('video', {}).get('render_shot_seconds', 1.1))

    def show_scene(name):
        for n, objs in scenes.items():
            for o in objs:
                o.hide_render = n != name
        bg = SKY.get(name, (0.8, 0.9, 1.0))
        if name in ("street", "town"):  # warm sunset look outdoors, warm lamp-ish light indoors
            sun_obj.data.color, sun_obj.data.energy = (1.0, 0.93, 0.82), 3.6
        elif name == "park":
            sun_obj.data.color, sun_obj.data.energy = (1.0, 0.97, 0.93), 4.0
        else:   # indoor: pale walls + a strong sun + bright ambient clipped to white (washed out) -> calmer light
            sun_obj.data.color, sun_obj.data.energy = (1.0, 0.95, 0.88), 2.4
        nt = sc.world.node_tree
        nodes = nt.nodes["Background"]
        if "mixw" not in nt.nodes:    # the camera sees the backdrop colour, but the LIGHT is neutral white
            lp = nt.nodes.new("ShaderNodeLightPath")
            white = nt.nodes.new("ShaderNodeBackground")
            white.name = "bgl"
            white.inputs[0].default_value = (1.0, 0.98, 0.95, 1)
            white.inputs[1].default_value = 1.4
            mix = nt.nodes.new("ShaderNodeMixShader")
            mix.name = "mixw"
            out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD")
            nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
            nt.links.new(white.outputs[0], mix.inputs[1])
            nt.links.new(nodes.outputs[0], mix.inputs[2])
            nt.links.new(mix.outputs[0], out.inputs["Surface"])
        nodes.inputs[0].default_value = (*bg, 1)
        nodes.inputs[1].default_value = 1.0
        indoor = name not in ("street", "town", "park", "plain")
        nt.nodes["bgl"].inputs[1].default_value = 0.8 if indoor else 1.4

    # cast
    chars = [c for c in script.get("characters", []) if isinstance(c, dict) and c.get("name")]
    chars = [c for c in chars if c["name"].strip().lower() != "pete"][:4]
    slots = {1: [0.0], 2: [-1.7, 1.7], 3: [-2.5, 0.0, 2.5], 4: [-3.8, -1.3, 1.3, 3.8]}.get(len(chars), [])
    actors = {}
    for i, c in enumerate(chars):
        actors[c["name"].strip().lower()] = Actor(c["name"], c, slots[i], index=i + 1)
        actors[c["name"].strip().lower()].set_prop(c.get("holds"))
    pete = Actor("Pete", {"skin": "light", "hair": "red", "hair_style": "spiky", "shirt": "white",
                          "accessory": "none"}, 0.0, is_pete=True)
    # background crowd: extra people standing behind the speakers, reacting (like a real town scene)
    import random
    rnd = random.Random(7)
    banned = str(script.get("banned", "")).strip().lower()
    n_crowd = int(v.get("crowd", 8))
    crowd = []
    for k in range(n_crowd):
        row = k % 2
        cx = -6.0 + 12.0 * (k + 0.5) / max(n_crowd, 1) + rnd.uniform(-0.4, 0.4)
        look = {"skin": rnd.choice(list(SKIN)), "hair": rnd.choice(list(HAIR)),
                "shirt": rnd.choice(list(SHIRT)), "hair_style": rnd.choice(STYLES),
                "accessory": rnd.choice(["none"] * 5 + ["glasses", "hat"])}
        e = Actor(f"extra{k}", look, cx, index=k + 5)
        e.cx, e.cy, e.phase = cx, 3.4 + 2.4 * row, rnd.uniform(0, 6)
        e.walker = (k % 2 == 0)                       # walkers stroll across; the others stand and react
        e.dirn, e.speed = rnd.choice((-1, 1)), rnd.uniform(0.9, 1.5)
        e.set_prop(rnd.choice(PROP_KINDS + [None] * 9))
        e.px, e.py = cx, e.cy                           # current position (they walk between targets)
        crowd.append(e)
    arrived = {}
    scene_name = "classroom"
    clips = []
    for li, (line, dur) in enumerate(zip(script["lines"], durations)):
        t0 = time.time()
        sname = str(line.get("scene", scene_name)).lower()
        scene_name = (sname if (use_int and sname in scenes) else "town") if FIXED else "plain" if PLAIN["on"] else (sname if sname in SCENES else scene_name)
        show_scene(scene_name)
        who = str(line.get("speaker", "Pete")).strip().lower()
        is_pete = who == "pete" or who not in actors
        text = line["text"].strip()
        excited = text.endswith(("!", "?"))
        speech = max(0.4, dur - 0.25)
        fps_line = fps
        if spf:                       # adapt to the runner's real speed so the whole render fits the budget
            left_s = sum(durations[li:])
            can = max(0.0, budget - (time.time() - t_start)) / spf     # frames we can still afford
            fps_line = int(max(5, min(fps, round(can / max(left_s, 0.1)))))
            if can / max(left_s, 0.1) < 5 and sc.cycles.samples > 2:   # even 5 fps is too slow: lower quality
                sc.cycles.samples = max(2, sc.cycles.samples - 1)
        frames = max(2, int(math.ceil(dur * fps_line)))
        spk = pete if is_pete else actors[who]
        if line.get("prop"):                       # a line can hand the speaker a new item
            spk.set_prop(line.get("prop"))
        for a in actors.values():            # visible once they have walked in
            a.set_visible(not is_pete and (a is spk or arrived.get(a.name, False)))
        pete.set_visible(is_pete)
        for e in crowd:
            e.set_visible(True)
        first = not is_pete and not arrived.get(spk.name, False) and li > 0   # line 1 starts in frame (no walk-in)
        other = [a for a in actors.values() if a is not spk]
        fdir = out = workdir / f"r3d_{li}"
        fdir.mkdir(exist_ok=True)
        for f in range(frames):
            t = f / fps_line
            acts = [a for a in re.split(r"[+, ]+", str(line.get("action", "")).lower()) if a in ACTIONS]
            act = acts[int(t / 1.3) % len(acts)] if acts else None     # "spin+highfive" alternates
            if time.time() - t_start > hard_limit:
                raise RuntimeError("3D render is too slow on this machine")
            # camera: a new angle every shot, and the camera keeps MOVING inside every shot
            # (orbit + dolly + crane at constant speed), with wide shots of the whole crowd in between
            shake = (0.05 * math.sin(37 * t) if (excited and t < speech) else 0.0)
            shot = int(t / shot_len)
            sp_ = (t % shot_len) / shot_len
            sx = 0.0 if is_pete else spk.slot_x
            py = -3.2 if is_pete else 0.0
            # angle0, angle1 (deg around the target), radius0, radius1, height0, height1, target z, crowd?
            presets = [
                (-38, -8, 8.2, 6.0, 3.0, 3.5, 3.3, False),     # swing in towards the speaker
                (16, -16, 12.8, 11.0, 4.6, 5.0, 2.4, True),    # wide: the whole crowd, slow sweep
                (58, 26, 8.4, 7.0, 2.6, 3.0, 3.3, False),      # orbit from the side
                (-6, 9, 12.5, 10.2, 7.8, 4.6, 2.3, True),      # crane down over the crowd
                (-58, -26, 8.4, 7.0, 2.6, 3.0, 3.3, False),    # orbit from the other side
                (14, -12, 7.0, 5.4, 0.9, 1.6, 3.5, False),     # low hero angle, rising
            ]
            grand = ((li % 3 == 1) and frames >= 12) or (li == 0 and frames >= 8 and FIXED)          # every 3rd line: ONE long cinematic move over the whole line
            if grand:
                e_ = p_ = f / max(frames - 1, 1)
                e_ = p_ * p_ * (3 - 2 * p_)
                close = ((sx * 0.9, py - 5.8, 3.2), (sx, py, 3.3), 38.0)
                aerial = ((0.0, -27.0, 15.0), (0.0, 8.0, 1.5), 24.0)
                crowd_w = ((0.2 * sx, -12.5, 5.2), (0.0, 3.0, 2.4), 32.0)
                establish = ((-9.0 + 0.6 * sx, -21.0, 7.5), (0.0, 11.0, 3.2), 24.0)     # opening: wide view of the town, then in
                a_, b_ = (establish, close) if li == 0 else {0: (close, aerial), 1: (aerial, crowd_w), 2: (crowd_w, aerial)}[(li // 3) % 3]
                loc = [a_[0][k] + (b_[0][k] - a_[0][k]) * e_ for k in range(3)]
                tg = [a_[1][k] + (b_[1][k] - a_[1][k]) * e_ for k in range(3)]
                cam.data.lens = a_[2] + (b_[2] - a_[2]) * e_
                cam.location = (loc[0] + shake, loc[1], loc[2])
                d_ = Vector(tg) - Vector(cam.location)
            else:
                a0, a1, r0, r1, h0, h1, tz, wide = presets[(li + shot) % 6]
                ang = math.radians(a0 + (a1 - a0) * sp_)
                rad, hgt = r0 + (r1 - r0) * sp_, h0 + (h1 - h0) * sp_
                tx, ty = (0.2 * sx, 2.0) if wide else (sx, py)
                cam.data.lens = (34.0 if wide else 38.0) + (6.0 if shot % 2 else 0.0) * sp_     # gentle zoom-in on some shots
                cam.location = (tx + rad * math.sin(ang) + shake, ty - rad * math.cos(ang), hgt)
                d_ = Vector((tx, ty, tz)) - Vector(cam.location)
            cam.rotation_euler = d_.to_track_quat('-Z', 'Y').to_euler()
            if is_pete:
                spk.pose(t, t < speech, excited, False, 0.0, -3.2, 0.0, act if act != 'backwards' else None)
            else:
                walk_t = 0.9 if first else 0.0
                p = min(t / walk_t, 1.0) if first else 1.0
                p = 1 - (1 - p) ** 2
                start_x = -7.5 if spk.slot_x <= 0 else 7.5
                x = start_x + (spk.slot_x - start_x) * p
                walking = first and t < walk_t
                yaw = (0.25 if spk.slot_x < 0 else -0.25) if len(chars) > 1 and not walking else 0.0
                spk.pose(t, (t < speech) and not walking, excited, walking or act == 'backwards', x, 0.0, yaw, None if act == 'backwards' else act)
                for o in other:
                    if arrived.get(o.name, False):
                        o.pose(t, False, False, act == 'backwards', o.slot_x, 0.0,
                               -0.25 if o.slot_x < 0 else 0.25, None if act == 'backwards' else act)
            T = sum(durations[:li]) + t           # global time: drives everything that moves in the background
            for o in scenes[scene_name]:
                kind = o.get("anim")
                if kind == "cloud":
                    o.location.x = ((o["bx"] + 0.6 * T + 14) % 28) - 14
                elif kind == "car":
                    o.location.x = o["bx"] + ((3.2 * T + 16) % 34) - 16
            mode = str(line.get("crowd", "calm")).strip().lower()      # calm | angry | cheer
            gasp = (excited and t < speech) or mode in ("angry", "cheer")
            dt = 1.0 / fps_line
            mx = spk.slot_x if not is_pete else 0.0
            nres = len(crowd)
            for k, e in enumerate(crowd):
                face = None
                if act == "highfive":               # neighbours pair up, face each other and slap hands
                    side = -1 if k % 2 == 0 else 1
                    px_ = -4.3 + 8.6 * ((k // 2) + 0.5) / max(1, nres // 2)
                    tx, ty = px_ + side * (0.8 - 0.2 * math.sin(5 * T)), 2.0 + 0.8 * ((k // 2) % 2)
                    face = side * -1.5
                elif act in ("backwards", "run"):   # keep strolling (run = fast, backwards = facing the wrong way)
                    tx, ty = ((e.cx + e.dirn * e.speed * (2.4 if act == "run" else 1.0) * T + 9) % 18) - 9, e.cy
                elif act:                           # everyone does it right where they stand, spread over the square
                    tx, ty = -4.6 + 9.2 * (k + 0.5) / nres, 1.9 + 1.0 * (k % 2)
                elif mode == "angry":               # the whole town storms over to argue with the speaker
                    tx = -4.4 + 8.8 * (k + 0.5) / nres
                    ty = 1.7 + 1.2 * (k % 2)
                elif e.walker and mode == "calm":   # townspeople strolling through the square
                    tx, ty = ((e.cx + e.dirn * e.speed * T + 9) % 18) - 9, e.cy
                else:
                    tx, ty = (e.px, e.py) if mode == "cheer" else (e.cx, e.cy)
                dx, dy = tx - e.px, ty - e.py
                dist = math.hypot(dx, dy)
                step = min(dist, (3.4 if (mode == "angry" or act) else e.speed * 1.2) * dt)
                if dist > 1e-4:
                    e.px += dx / dist * step
                    e.py += dy / dist * step
                moving = step / dt > 0.5
                if moving:
                    yaw = math.atan2(dx, -dy) + (math.pi if act == "backwards" else 0.0)
                elif face is not None:
                    yaw = face
                elif mode == "angry":
                    yaw = max(-0.6, min(0.6, math.atan2(mx - e.px, max(e.py, 0.5))))
                else:
                    yaw = -0.25 * (1 if e.px > 0 else -1) * min(1, abs(e.px) / 3)
                if act and act not in ("backwards", "run") and not moving:
                    e.pose(T + e.phase, False, False, False, e.px, e.py, yaw, act)
                    continue
                if act in ("backwards", "run"):
                    e.pose(T + e.phase, False, False, True, e.px, e.py, yaw, "run" if act == "run" else None)
                    continue
                shout = (mode == "angry") or (gasp and (k + li) % 4 != 1)
                e.pose(T + e.phase, shout and not moving, shout and not moving, moving, e.px, e.py, yaw)
            sc.render.filepath = str(fdir / f"f_{f:04d}.png")
            bpy.ops.render.render(write_still=True)
        if not is_pete:
            arrived[spk.name] = True
        spf_now = (time.time() - t0) / frames
        spf = spf_now if spf is None else 0.5 * spf + 0.5 * spf_now
        mp4 = workdir / f"clip3d_{li}.mp4"
        w, h = v["width"], v["height"]
        enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "18", str(mp4)]
        src = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps_line), "-i", str(fdir / "f_%04d.png")]
        up = f"scale={w}:{h}:flags=lanczos"
        smooth = (f"minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:me=ds:search_param=96:vsbmc=1:"
                  f"scd=fdiff:scd_threshold=8,{up}")
        try:                      # rendered at a low fps (slow Cycles) -> motion-interpolated up to a smooth 30 fps
            if not v.get("interpolate_30fps", True):
                raise RuntimeError("interpolation off")
            subprocess.run(src + ["-vf", smooth] + enc, check=True, timeout=900)
        except Exception as e_:
            print(f"  interpolation skipped ({type(e_).__name__}); plain 30 fps", flush=True)
            subprocess.run(src + ["-vf", f"{up},fps=30"] + enc, check=True)
        print(f"3D line {li + 1}/{len(durations)}: {frames} frames at {fps_line} fps, {spf_now:.1f}s/frame, "
              f"{(time.time() - t_start) / 60:.0f} min elapsed", flush=True)
        clips.append(mp4)
    return clips
