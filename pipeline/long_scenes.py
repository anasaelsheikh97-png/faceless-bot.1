"""Faceless 3D scenes (landscapes, places, objects) rendered as still pictures for the long videos.
No people, no prophets, no angels: only the world they walked in. One still per scene; the camera move is
added later (slow push / pull / pan) when the video is assembled."""
import math
import random

import bpy
import bmesh
import numpy as np
from mathutils import Vector

_m = {}


def _lin(c):
    return tuple((v / 255.0) ** 2.2 for v in c)


def mat(color, rough=0.55, emit=0.0, vcol=False, metal=0.0):
    key = (tuple(color) if not vcol else "v", rough, emit, metal)
    if key in _m:
        return _m[key]
    m = bpy.data.materials.new("m")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if vcol:
        a = nt.nodes.new("ShaderNodeVertexColor")
        a.layer_name = "c"
        nt.links.new(a.outputs["Color"], b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = (*_lin(color), 1)
    if emit:
        b.inputs["Emission Color"].default_value = (*_lin(color), 1)
        b.inputs["Emission Strength"].default_value = emit
    _m[key] = m
    return m


def _fin(o, color, **kw):
    o.data.materials.append(mat(color, **kw))
    return o


def box(size, loc, color, bevel=0.0, rot=(0, 0, 0), **kw):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        bv = o.modifiers.new("b", "BEVEL")
        bv.width, bv.segments = bevel, 2
    return _fin(o, color, **kw)


def cyl(r, h, loc, color, verts=24, rot=(0, 0, 0), **kw):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=loc, rotation=rot)
    return _fin(bpy.context.object, color, **kw)


def cone(r1, h, loc, color, verts=8, r2=0.0, rot=(0, 0, 0), **kw):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=h, location=loc, rotation=rot)
    return _fin(bpy.context.object, color, **kw)


def ball(r, loc, color, scale=(1, 1, 1), smooth=True, **kw):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=24, ring_count=12, location=loc)
    o = bpy.context.object
    if smooth:
        bpy.ops.object.shade_smooth()
    o.scale = scale
    return _fin(o, color, **kw)


def mesh(verts, faces, color, loc=(0, 0, 0), **kw):
    me = bpy.data.meshes.new("m")
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("m", me)
    bpy.context.collection.objects.link(o)
    o.location = loc
    return _fin(o, color, **kw)


def terrain(fn, size, res, color_fn=None, color=(215, 175, 110), center=(0, 0), smooth=True, **kw):
    """grid mesh with height fn(X, Y); color_fn(X, Y, Z) -> (r, g, b) 0-255 arrays for vertex colours."""
    xs = np.linspace(-size / 2, size / 2, res) + center[0]
    ys = np.linspace(-size / 2, size / 2, res) + center[1]
    X, Y = np.meshgrid(xs, ys)
    Z = fn(X, Y)
    verts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1).tolist()
    faces = [(j * res + i, j * res + i + 1, (j + 1) * res + i + 1, (j + 1) * res + i)
             for j in range(res - 1) for i in range(res - 1)]
    me = bpy.data.meshes.new("t")
    me.from_pydata(verts, [], faces)
    me.update()
    if color_fn is not None:
        r, g, bl = color_fn(X, Y, Z)
        col = me.color_attributes.new("c", "FLOAT_COLOR", "POINT")
        lin = np.stack([(r.ravel() / 255.0) ** 2.2, (g.ravel() / 255.0) ** 2.2, (bl.ravel() / 255.0) ** 2.2,
                        np.ones(r.size)], 1)
        col.data.foreach_set("color", lin.ravel().tolist())
    o = bpy.data.objects.new("t", me)
    bpy.context.collection.objects.link(o)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return _fin(o, color, vcol=color_fn is not None, **kw)


# ------------------------------------------------------------------ world / light / camera
def setup(w, h, samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _m.clear()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    c = sc.cycles
    c.device, c.samples, c.use_denoising = "CPU", samples, True
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 4, 2, 2
    c.transmission_bounces = 0
    c.caustics_reflective = c.caustics_refractive = False
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.look = "None"
    except Exception:
        pass
    bpy.ops.object.camera_add(location=(0, -20, 5))
    cam = bpy.context.object
    cam.data.lens = 30
    cam.data.clip_end = 2000
    sc.camera = cam
    return sc, cam


def sky(sc, horizon, zenith, stars=0.0, strength=1.0):
    """sky dome (seen only by the camera) with a horizon->zenith gradient and optional stars; the world gives soft ambient light."""
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    bgn = w.node_tree.nodes["Background"]
    amb = tuple((a + 2 * b) / 3 for a, b in zip(horizon, zenith))
    bgn.inputs["Color"].default_value = (*_lin(amb), 1)
    bgn.inputs["Strength"].default_value = 0.9 * strength
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1400, segments=64, ring_count=32)
    d = bpy.context.object
    d.visible_shadow = d.visible_diffuse = d.visible_glossy = d.visible_transmission = False
    m = bpy.data.materials.new("sky")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    n = nt.nodes
    tc, nrm, sep, rng = (n.new("ShaderNodeTexCoord"), n.new("ShaderNodeVectorMath"), n.new("ShaderNodeSeparateXYZ"),
                         n.new("ShaderNodeMapRange"))
    nrm.operation = "NORMALIZE"
    ramp, em, out = n.new("ShaderNodeValToRGB"), n.new("ShaderNodeEmission"), n.new("ShaderNodeOutputMaterial")
    nt.links.new(tc.outputs["Object"], nrm.inputs[0])
    nt.links.new(nrm.outputs["Vector"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], rng.inputs["Value"])
    rng.inputs["From Min"].default_value, rng.inputs["From Max"].default_value = -0.02, 0.85
    rng.inputs["To Min"].default_value, rng.inputs["To Max"].default_value = 0.0, 1.0
    rng.clamp = True
    nt.links.new(rng.outputs[0], ramp.inputs["Fac"])
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[0].position = (*_lin(horizon), 1), 0.0
    ramp.color_ramp.elements[1].color, ramp.color_ramp.elements[1].position = (*_lin(zenith), 1), 1.0
    last = ramp.outputs[0]
    if stars > 0:
        sc_ = n.new("ShaderNodeVectorMath")
        sc_.operation = "SCALE"
        sc_.inputs["Scale"].default_value = 70.0
        nt.links.new(nrm.outputs["Vector"], sc_.inputs[0])
        vor = n.new("ShaderNodeTexVoronoi")
        vor.feature, vor.distance = "F1", "EUCLIDEAN"
        vor.inputs["Scale"].default_value = 1.0
        nt.links.new(sc_.outputs["Vector"], vor.inputs["Vector"])
        sr = n.new("ShaderNodeMapRange")
        sr.inputs["From Min"].default_value, sr.inputs["From Max"].default_value = 0.14, 0.04
        sr.inputs["To Min"].default_value, sr.inputs["To Max"].default_value = 0.0, stars
        sr.clamp = True
        nt.links.new(vor.outputs["Distance"], sr.inputs["Value"])
        fac = n.new("ShaderNodeMath")
        fac.operation, fac.use_clamp = "MULTIPLY_ADD", True
        fac.inputs[1].default_value, fac.inputs[2].default_value = 0.6, 0.4
        nt.links.new(rng.outputs[0], fac.inputs[0])
        up = n.new("ShaderNodeMath")
        up.operation = "MULTIPLY"
        nt.links.new(sr.outputs[0], up.inputs[0])
        nt.links.new(fac.outputs[0], up.inputs[1])
        mix = n.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "ADD"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(last, mix.inputs[6])
        comb = n.new("ShaderNodeCombineColor")
        for k in range(3):
            nt.links.new(up.outputs[0], comb.inputs[k])
        nt.links.new(comb.outputs[0], mix.inputs[7])
        last = mix.outputs[2]
    nt.links.new(last, em.inputs["Color"])
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    d.data.materials.append(m)


def sun(elev, az, color=(255, 240, 215), energy=4.0, angle=1.5, disc=False):
    """sun light; az = degrees from straight ahead (0) towards the right (+90), elev above the horizon."""
    a, e = math.radians(az), math.radians(elev)
    p = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    bpy.ops.object.light_add(type="SUN")
    s = bpy.context.object
    s.data.energy, s.data.color, s.data.angle = energy, _lin(color), math.radians(angle)
    s.rotation_euler = (-p).to_track_quat("-Z", "Y").to_euler()
    if disc and p.y > 0.05:                                   # visible sun disc when the sun is in front of the camera
        d = ball(55, tuple(p * 1250), color, emit=60.0, rough=1.0)
        d.visible_shadow = d.visible_diffuse = d.visible_glossy = False
    return s


def point(loc, color, energy, r=0.5):
    bpy.ops.object.light_add(type="POINT", location=loc)
    p = bpy.context.object
    p.data.energy, p.data.color, p.data.shadow_soft_size = energy, _lin(color), r
    return p


def aim(cam, loc, tgt, lens=30):
    cam.location = loc
    cam.data.lens = lens
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


# ------------------------------------------------------------------ pieces
SAND = (222, 184, 120)


_DUNE_AMP = [1.0]


def dune_h(X, Y, amp=None):
    amp = _DUNE_AMP[0] if amp is None else amp
    a = 1 - np.abs(np.sin(0.045 * X + 1.3 * np.sin(0.02 * Y) + 0.7))
    b = 1 - np.abs(np.sin(0.09 * X - 0.05 * Y + 2.0))
    c = np.sin(0.17 * X + 0.11 * Y) * 0.25
    return amp * (5.5 * a + 1.6 * b + c) - 2.0 + 0.012 * np.maximum(np.abs(Y) - 40, 0)


def dunes(size=400, res=260, color=SAND, amp=1.0, tint=None):
    _DUNE_AMP[0] = amp

    def fn(X, Y):
        return dune_h(X, Y, amp)

    def col(X, Y, Z):
        t = np.clip((Z + 2) / 8, 0, 1)
        base = np.array(color, dtype=float)
        warm = np.array(tint or (235, 150, 85), dtype=float)
        k = (0.55 * t)[..., None]
        c = base * (1 - k) + warm * k * 0.25 + base * 0.0
        c = base * (0.82 + 0.3 * t[..., None])
        return c[..., 0], c[..., 1], c[..., 2]
    return terrain(fn, size, res, color_fn=col, rough=0.95)


def _tube(pts, radii, color, sides=10, **kw):
    """smooth tapered tube along a list of points"""
    verts, faces = [], []
    n = len(pts)
    for i, (pt, rad) in enumerate(zip(pts, radii)):
        d = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
        ref = Vector((1, 0, 0)) if abs(d.x) < 0.9 else Vector((0, 1, 0))
        u = d.cross(ref).normalized()
        v = d.cross(u).normalized()
        for k in range(sides):
            a = 6.2832 * k / sides
            verts.append(pt + (u * math.cos(a) + v * math.sin(a)) * rad)
    for i in range(n - 1):
        for k in range(sides):
            k2 = (k + 1) % sides
            faces.append((i * sides + k, i * sides + k2, (i + 1) * sides + k2, (i + 1) * sides + k))
    o = mesh(verts, faces, color, **kw)
    for poly in o.data.polygons:
        poly.use_smooth = True
    return o


def _frond(base, ang, length, droop, width, color, rng):
    """one curved palm leaf: a bent, tapered blade with a pointed tip"""
    steps = 9
    dirv = Vector((math.cos(ang), math.sin(ang), 0))
    side = Vector((-math.sin(ang), math.cos(ang), 0))
    verts, faces = [], []
    for i in range(steps + 1):
        t = i / steps
        pos = base + dirv * (length * t) + Vector((0, 0, 1)) * (length * (0.55 * t - droop * t * t))
        w = width * math.sin(math.pi * min(1.0, t * 0.9 + 0.08)) * (1 - 0.3 * t)
        verts.append(pos + side * w)
        verts.append(pos - side * w)
    for i in range(steps):
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    o = mesh(verts, faces, color, rough=0.55)
    for poly in o.data.polygons:
        poly.use_smooth = True
    return o


def palm(x, y, s=1.0, z=0.0, lean=0.25, rng=None):
    rng = rng or random
    ang = rng.uniform(0, 6.28)
    height = 6.2 * s
    bend = (0.9 + lean * 3) * s
    pts, radii = [], []
    for i in range(13):
        t = i / 12
        pts.append(Vector((x + math.cos(ang) * bend * t * t, y + math.sin(ang) * bend * t * t, z + height * t)))
        radii.append(s * (0.26 - 0.11 * t + (0.08 * (1 - t) ** 6)))
    _tube(pts, radii, (128, 92, 58), sides=10, rough=0.95)
    top = pts[-1]
    for k in range(12):
        a = k * 6.28 / 12 + rng.uniform(-0.2, 0.2)
        col = (44 + rng.randint(0, 25), 120 + rng.randint(0, 35), 52 + rng.randint(0, 15))
        _frond(top + Vector((0, 0, 0.05 * s)), a, rng.uniform(2.9, 3.6) * s, rng.uniform(0.7, 1.15), 0.28 * s, col, rng)
    for k in range(4):
        a = rng.uniform(0, 6.28)
        ball(0.2 * s, top + Vector((math.cos(a) * 0.35 * s, math.sin(a) * 0.35 * s, -0.45 * s)), (150, 92, 40), rough=0.7)


def tree(x, y, s=1.0, z=0.0, fruit=None):
    cyl(0.28 * s, 2.0 * s, (x, y, z + 1.0 * s), (110, 78, 48), verts=8, rough=0.9)
    for dx, dy, dz, r in ((0, 0, 3.0, 1.9), (0.9, 0.3, 2.6, 1.4), (-0.9, -0.3, 2.7, 1.5), (0.1, 0.2, 4.0, 1.3)):
        ball(r * s, (x + dx * s, y + dy * s, z + dz * s), (62 + int(dx * 8), 150 + int(dz * 5), 72), scale=(1, 1, 0.85), rough=0.7)
    if fruit:
        for k in range(8):
            a = k * 0.8
            ball(0.16 * s, (x + math.cos(a) * 1.5 * s, y + math.sin(a) * 1.5 * s, z + (2.4 + 0.2 * (k % 3)) * s), fruit)


def camel(x, y, rot=0.0, s=1.0, col=(196, 150, 96), z=0.0):
    """a simple but smooth camel facing +x (rot turns it)"""
    e = bpy.data.objects.new("c", None)
    bpy.context.collection.objects.link(e)
    e.location, e.rotation_euler = (x, y, z), (0, 0, rot)
    V = lambda a_, b_, c_: Vector((a_ * s, b_ * s, c_ * s))
    dark = tuple(int(c * 0.88) for c in col)
    parts = [ball(1.0, V(0, 0, 2.15), col, scale=(1.55 * s, 0.62 * s, 0.68 * s), rough=0.9),
             ball(0.55, V(-0.35, 0, 2.95), col, scale=(1.0 * s, 0.85 * s, 1.0 * s), rough=0.9),
             _tube([V(1.05, 0, 2.3), V(1.45, 0, 2.85), V(1.75, 0, 3.45), V(1.95, 0, 3.7)], [0.34 * s, 0.26 * s, 0.2 * s, 0.17 * s], col, sides=9, rough=0.9),
             ball(0.3, V(2.25, 0, 3.72), col, scale=(1.6 * s, 0.8 * s, 0.75 * s), rough=0.9),
             _tube([V(-1.4, 0, 2.3), V(-1.75, 0, 1.9), V(-1.8, 0, 1.3)], [0.07 * s, 0.05 * s, 0.04 * s], dark, sides=6)]
    for lx in (-0.95, 0.95):
        for ly in (-0.32, 0.32):
            parts.append(_tube([V(lx, ly, 1.75), V(lx + 0.03, ly, 0.9), V(lx, ly, 0.05)], [0.17 * s, 0.11 * s, 0.09 * s], dark, sides=8, rough=0.9))
    for p_ in parts:
        p_.parent = e
    return e


def tent(x, y, s=1.0, col=(185, 80, 62), rot=0.0):
    c = cone(2.6 * s, 2.4 * s, (x, y, 1.2 * s), col, verts=4, rot=(0, 0, math.radians(45) + rot), rough=0.9)
    box((0.9 * s, 0.1 * s, 1.5 * s), (x, y - 1.8 * s, 0.75 * s), (50, 38, 30), rot=(0, 0, rot))
    return c


def rocks(n, area, color=(130, 120, 110), seed=1, smax=1.6, z=0.0):
    r = random.Random(seed)
    for _ in range(n):
        s_ = r.uniform(0.4, smax)
        col = tuple(int(c * r.uniform(0.8, 1.12)) for c in color)
        o = ball(s_, (r.uniform(*area[0]), r.uniform(*area[1]), z + s_ * 0.05), col,
                 scale=(r.uniform(1.0, 1.5), r.uniform(0.7, 1.2), r.uniform(0.35, 0.6)), smooth=False, rough=0.97)
        # roughen the surface so it reads as stone, not as an egg
        rr = random.Random(r.random())
        for v in o.data.vertices:
            k = 1 + rr.uniform(-0.18, 0.18)
            v.co.x *= k
            v.co.y *= k
            v.co.z *= k
        o.rotation_euler = (r.uniform(-0.15, 0.15), r.uniform(-0.15, 0.15), r.uniform(0, 6))


def moon(loc, r=3.0, crescent=True):
    m = ball(r, loc, (255, 245, 215), emit=6.0, rough=1.0)
    if crescent:
        cut = ball(r * 1.2, (loc[0] + r * 0.5, loc[1] - r * 0.2, loc[2] + r * 0.1), (0, 0, 0))
        mod = m.modifiers.new("bool", "BOOLEAN")
        mod.operation, mod.object, mod.solver = "DIFFERENCE", cut, "EXACT"
        cut.hide_render = True
        cut.hide_viewport = True
    return m


def water(size=600, res=160, color=(30, 105, 160), amp=0.5, freq=0.18, rough=0.06):
    def fn(X, Y):
        return amp * (np.sin(freq * X + 0.7 * np.sin(0.11 * Y)) * 0.6 + np.sin(0.31 * Y + 0.2 * X) * 0.4) - 0.2
    return terrain(fn, size, res, color=color, rough=rough, smooth=True)


# ------------------------------------------------------------------ scenes
def build(kind, variant, w, h, samples):
    """builds one scene and aims the camera; returns nothing (render afterwards)."""
    sc, cam = setup(w, h, samples)
    r = random.Random(variant * 7 + len(kind))
    side = -1 if variant % 2 else 1
    sway = r.uniform(-0.25, 0.25)
    if kind in ("desert_day", "desert_sunset", "desert_night", "stars"):
        night = kind in ("desert_night", "stars")
        sunset = kind == "desert_sunset"
        if night:
            sky(sc, (30, 45, 85), (6, 10, 30), stars=2.2, strength=1.0)
            sun(30, 200, (150, 175, 255), 1.3, 4)
            dunes(color=(120, 120, 140))
        elif sunset:
            sky(sc, (255, 168, 98), (62, 92, 160))
            sun(8, 35 * side, (255, 160, 90), 5.5, 2.5, disc=True)
            dunes(color=(226, 160, 105))
        else:
            sky(sc, (208, 228, 245), (88, 150, 215))
            sun(48, 150 * side, (255, 244, 225), 4.5, 1.8)
            dunes()
        if night:
            moon((-26 * side, 150, 32 if kind == 'stars' else 38), 4.5 if kind == 'stars' else 4.0)
            point((0, -8, 1.0), (255, 150, 60), 120) if kind == "desert_night" else None
            if kind == "desert_night":
                tent(-6 * side, 4, 1.0, (170, 90, 70))
                cone(0.45, 1.0, (0, -2, 0.5), (255, 140, 40), verts=7, emit=18.0)
        if kind in ("desert_day", "desert_sunset"):
            for i in range(3 + variant % 3):
                cx_, cy_ = -9 + i * 4.8 + r.uniform(-0.8, 0.8), 24 + r.uniform(-1.5, 1.5) - i * 1.2
                camel(cx_, cy_, 0.0, 1.45, z=float(dune_h(cx_, cy_)) - 0.1)
            for k in range(6):
                rx_, ry_ = r.uniform(-16, 16), r.uniform(2, 14)
                rocks(1, ((rx_, rx_), (ry_, ry_)), (170, 140, 105) if not sunset else (150, 105, 80), variant * 10 + k, 1.0,
                      z=float(dune_h(rx_, ry_)) - 0.05)
            px_, py_ = 14 * side, 30
            palm(px_, py_, 1.1, z=float(dune_h(px_, py_)) - 0.3, rng=r)
        if kind == "stars":
            aim(cam, (0, -34, 4.0), (0, 60, 13), 30)
        else:
            aim(cam, (sway * 20, -34, 5.5 + variant % 3), (0, 50, 4.5), 32)
    elif kind == "oasis":
        sky(sc, (205, 228, 245), (80, 145, 210))
        sun(45, 150 * side, (255, 244, 225), 4.5, 1.8)
        dunes(amp=0.8)
        pr = random.Random(variant)
        ring = [(0.0, 0.0)] + [(math.cos(a_) * (9 + 0.8 * math.sin(3 * a_ + variant) + 0.5 * math.sin(5 * a_)), math.sin(a_) * (5.5 + 0.5 * math.sin(4 * a_ + 1) + 0.3 * math.sin(7 * a_)))
                               for a_ in [k * 6.2832 / 48 for k in range(48)]]
        pv = [(14 + 0, 0, 0)]
        pverts = [(0 + px_, 14 + py_, -0.12) for px_, py_ in ring]
        pfaces = [(0, 1 + k, 1 + (k + 1) % 48) for k in range(48)]
        pond = mesh(pverts, pfaces, (38, 125, 170), rough=0.04)
        pond.visible_shadow = False
        shore = [(math.cos(a_) * (10.5 + pr.uniform(-0.6, 0.6)), 14 + math.sin(a_) * (6.7 + pr.uniform(-0.4, 0.4)))
                 for a_ in [k * 6.2832 / 40 for k in range(40)]]
        for sx_, sy_ in shore[::2]:
            for _ in range(3):
                ball(0.12, (sx_ + pr.uniform(-0.3, 0.3), sy_ + pr.uniform(-0.3, 0.3), 0.25), (70, 130, 55), scale=(0.35, 0.35, 3.0), rough=0.8)
        for i, (px, py) in enumerate(((-8, 18), (7, 20), (-12, 10), (11, 11), (2, 24), (-3, 22))):
            palm(px, py, 0.9 + 0.2 * (i % 3), z=-0.4, rng=r)
        rocks(4, ((-16, -11), (8, 22)), (150, 135, 110), variant)
        rocks(4, ((11, 16), (8, 22)), (150, 135, 110), variant + 5)
        aim(cam, (sway * 8, -8, 3.5), (0, 16, 3.0), 30)
    elif kind == "mountain":
        sunset = variant % 2 == 0
        sky(sc, (255, 190, 125) if sunset else (210, 228, 245), (90, 125, 190) if sunset else (85, 145, 210))
        sun(10 if sunset else 40, 45 * side if sunset else 150 * side, (255, 180, 120) if sunset else (255, 244, 225), 5.0, 2.0, disc=sunset)

        def fn(X, Y):
            peaks = 0
            for px, py, hh, ss in ((0, 90, 70, 35), (-55, 70, 42, 22), (60, 60, 38, 20), (25, 110, 55, 25)):
                peaks = peaks + hh * np.exp(-((X - px) ** 2 + (Y - py) ** 2) / (2 * ss ** 2))
            rid = 1 - np.abs(np.sin(0.13 * X + 0.4 * np.sin(0.09 * Y)))
            return peaks * (0.82 + 0.3 * rid) + 0.8 * np.sin(0.4 * X) * np.sin(0.3 * Y) - 3

        def col(X, Y, Z):
            snow = np.clip((Z - 40) / 8, 0, 1)[..., None]
            rock = np.array((126, 108, 92), dtype=float) * (0.85 + 0.25 * np.clip(Z / 60, 0, 1))[..., None]
            low = np.array((120, 140, 90), dtype=float)
            g = np.clip((10 - Z) / 10, 0, 1)[..., None]
            c = (rock * (1 - g) + low * g) * (1 - snow) + np.array((245, 245, 250.0)) * snow
            return c[..., 0], c[..., 1], c[..., 2]
        terrain(fn, 420, 300, color_fn=col, rough=0.9, smooth=True)
        rocks(14, ((-22, 22), (8, 34)), (130, 118, 105), variant, 2.4)
        aim(cam, (sway * 14, -75, 20), (0, 95, 26), 30)
    elif kind in ("sea_day", "sea_storm", "ship"):
        storm = kind == "sea_storm"
        if storm:
            sky(sc, (110, 120, 135), (40, 48, 62))
            sun(25, 160, (200, 210, 230), 1.6, 8)
            water(color=(20, 55, 85), amp=2.6, freq=0.17, rough=0.12)
        else:
            sky(sc, (210, 230, 245), (80, 145, 210))
            sun(40, 150 * side, (255, 244, 225), 4.5, 1.8)
            water(amp=0.55)
        if kind == "ship":
            top, bot = [(-8, -2.2), (5, -2.2), (9, 0), (5, 2.2), (-8, 2.2)], [(-6.5, -1.3), (4, -1.3), (6.5, 0), (4, 1.3), (-6.5, 1.3)]
            v = [(x, y, 2.4) for x, y in top] + [(x, y, 0.0) for x, y in bot]
            n = len(top)
            f = [(0, 1, 2, 3, 4), (n + 4, n + 3, n + 2, n + 1, n)]
            for i in range(n):
                f.append((i, (i + 1) % n, n + (i + 1) % n, n + i))
            hull = mesh(v, f, (125, 80, 48), (0, 0, -0.1), rough=0.8)
            deck = box((14, 3.6, 0.15), (-1.0, 0, 2.5), (150, 105, 65))
            cab = box((6.0, 3.0, 2.4), (-2.5, 0, 3.7), (150, 105, 65), 0.1)
            cone(4.3, 1.4, (-2.5, 0, 5.6), (110, 70, 45), verts=4, rot=(0, 0, math.radians(45)))
            for e in (hull, deck, cab):
                e.rotation_euler = (math.radians(1.5), 0, math.radians(8 * side))
            aim(cam, (-10 * side, -34, 6), (0, 0, 3.5), 34)
        else:
            if variant % 3 == 2:
                ball(1.0, (30 * side, 70, -0.5), (95, 90, 80), scale=(15, 6, 2.5), rough=0.9)
            aim(cam, (sway * 10, -30, 4 + variant % 3), (0, 60, 6 if storm else 5), 32)
    elif kind == "cave":
        sky(sc, (245, 175, 115), (60, 80, 140))
        sun(8, 40 * side, (255, 170, 100), 4.5, 2.5)
        terrain(lambda X, Y: 0 * X + 0.25 * np.sin(0.3 * X) * np.sin(0.4 * Y), 300, 40, color=(150, 130, 100), rough=0.95)
        cliff = box((46, 14, 28), (0, 18, 13), (128, 108, 92), 0.6, rough=0.95)
        cutter = cyl(4.4, 40, (0, 14, 4.2), (0, 0, 0), verts=32, rot=(math.radians(90), 0, 0))
        base = box((8.8, 40, 4.4), (0, 14, 2.1), (0, 0, 0))
        for cobj in (cutter, base):
            bm = cliff.modifiers.new("b", "BOOLEAN")
            bm.operation, bm.object, bm.solver = "DIFFERENCE", cobj, "EXACT"
            cobj.hide_render = cobj.hide_viewport = True
        box((60, 2, 30), (0, 30, 12), (35, 30, 28))                       # inner dark wall
        ball(0.7, (0, 22, 1.3), (255, 190, 110), emit=14.0)
        point((0, 21, 2.0), (255, 180, 100), 900, 0.8)
        rocks(18, ((-18, 18), (-4, 10)), (140, 120, 100), variant, 2.0)
        aim(cam, (sway * 6, -16, 3.4), (0, 16, 5.0), 30)
    elif kind in ("city", "palace"):
        if kind == "city":
            sky(sc, (245, 215, 170), (95, 140, 205))
            sun(22, 150 * side, (255, 225, 190), 4.5, 2.0)
            dunes(amp=0.2, color=(215, 185, 135))
            cols = [(215, 180, 130), (200, 165, 118), (228, 198, 150), (190, 150, 105)]
            for i in range(26):
                gx, gy = -34 + (i % 9) * 8.5, 24 + (i // 9) * 8
                bw, bh = r.uniform(4.5, 7), r.uniform(4, 11)
                box((bw, 5, bh), (gx, gy, bh / 2), r.choice(cols), 0.2, rough=0.95)
                if i % 4 == 0:
                    ball(bw * 0.38, (gx, gy, bh), (200, 160, 110), scale=(1, 1, 0.8))
            for i in range(-6, 7):
                box((3.4, 2.2, 7), (i * 5.6, 14, 3.5), (205, 170, 120), 0.15, rough=0.95)
                box((1.1, 2.4, 1.0), (i * 5.6 - 1.0, 14, 7.5), (205, 170, 120))
                box((1.1, 2.4, 1.0), (i * 5.6 + 1.0, 14, 7.5), (205, 170, 120))
            box((4.2, 2.6, 6.2), (0, 14, 3.1), (70, 52, 40))
            for px, py in ((-14, 6), (15, 7), (-6, 4), (8, 3)):
                palm(px, py, 0.9, z=-0.2, rng=r)
            aim(cam, (sway * 10, -34, 9 + variant % 2 * 2), (0, 20, 5.0), 28)
        else:
            sky(sc, (240, 225, 200), (150, 190, 230))
            sun(35, 150 * side, (255, 235, 205), 2.2, 4)
            box((70, 70, 0.3), (0, 10, -0.15), (200, 178, 140), rough=0.3)
            for i in range(-4, 5):
                for sx in (-1, 1):
                    cyl(0.7, 11, (i * 5.5, 6 * sx + 16, 5.5), (240, 228, 205), verts=20, rough=0.4)
                    box((1.7, 1.7, 0.5), (i * 5.5, 6 * sx + 16, 11.2), (205, 170, 85), 0.05, rough=0.4)
            box((50, 1.5, 14), (0, 38, 6), (228, 205, 160))
            for ax in (-12, 0, 12):
                box((6, 1.8, 8), (ax, 37.5, 4), (80, 150, 200))               # bright openings to the sky
            box((5, 4, 0.5), (0, 28, 0.25), (205, 170, 85), 0.05, rough=0.3)
            box((2, 1.2, 2.4), (0, 29, 1.7), (190, 150, 70), 0.05, rough=0.3)
            box((12, 18, 0.05), (0, 22, 0.05), (150, 40, 55))                 # carpet
            aim(cam, (sway * 5, -16, 5.0), (0, 30, 4.8), 28)
    elif kind == "garden":
        sky(sc, (225, 238, 245), (95, 155, 215))
        sun(40, 150 * side, (255, 244, 225), 4.5, 2.0)

        def fn(X, Y):
            return 2.0 * np.sin(0.05 * X + 0.7) * np.cos(0.04 * Y) + 0.3 * np.sin(0.4 * X) * np.sin(0.3 * Y) + 0.006 * np.maximum(Y, 0) ** 1.2

        def col(X, Y, Z):
            g = np.array((92, 168, 80), dtype=float) * (0.8 + 0.15 * np.sin(0.8 * X) * np.cos(0.6 * Y))[..., None]
            return g[..., 0], g[..., 1], g[..., 2]
        terrain(fn, 300, 180, color_fn=col, rough=0.9)
        box((3.2, 120, 0.05), (4, 70, 0.2), (70, 150, 210), rough=0.05)
        pal = [(255, 120, 130), (255, 210, 90), (255, 255, 255), (200, 130, 230)]
        for i in range(60):
            fx, fy = r.uniform(-30, 30), r.uniform(2, 46)
            box((0.25, 0.25, 0.3), (fx, fy, 0.2 + 2.0 * math.sin(0.05 * fx + 0.7) * math.cos(0.04 * fy)), r.choice(pal))
        for i in range(14):
            tree(r.uniform(-34, 34), r.uniform(8, 60), r.uniform(0.9, 1.5), z=1.4 * math.sin(0.05 * 0) , fruit=r.choice([(220, 70, 70), (250, 200, 60), (160, 60, 150), None]))
        aim(cam, (sway * 8, -8, 4), (0, 30, 3.2), 30)
    elif kind == "well":
        sky(sc, (255, 190, 130), (70, 100, 165))
        sun(8, 35 * side, (255, 170, 100), 5.0, 2.5, disc=True)
        dunes(color=(220, 170, 110), amp=0.6)
        cyl(2.0, 1.3, (0, 10, 0.4), (150, 135, 118), verts=18, rough=0.95)
        cyl(1.5, 0.15, (0, 10, 1.1), (15, 12, 10), verts=18)
        for sx in (-1.9, 1.9):
            box((0.3, 0.3, 4.2), (sx, 10, 3.0), (110, 78, 48), 0.03, rough=0.9)
        cyl(0.18, 4.4, (0, 10, 5.0), (95, 65, 40), verts=10, rot=(0, math.radians(90), 0), rough=0.9)
        cyl(0.04, 2.8, (0.2, 10, 3.6), (200, 175, 120), verts=6)
        cyl(0.5, 0.7, (0.2, 10, 2.1), (110, 78, 48), verts=12, rough=0.9)
        rocks(10, ((-8, 8), (4, 18)), (145, 125, 100), variant)
        palm(-9, 16, 0.9, z=-0.4, rng=r)
        aim(cam, (sway * 6 - 3 * side, -4, 2.4), (0, 10, 2.6), 32)
    else:
        raise ValueError(kind)


def render(kind, variant, out, w=2048, h=1152, samples=24):
    build(kind, variant, w, h, samples)
    sc = bpy.context.scene
    sc.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    return out
