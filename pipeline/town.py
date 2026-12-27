"""THE town: one fixed toy-block village used by the 'In This Town' series.

Design: a stone plaza with a fountain in front of a town hall with a clock tower, a road with a car,
pitched-roof houses with doors, windows, shutters and chimneys, picket fences, pine and round trees, hedges,
benches, lamps, a market stall, and green hills with mountains in the distance.
All helpers come from render3d (passed in) so this file has no import cycle.
"""
import math

import bpy
import bmesh

# palette (sRGB 0-255)
WALLS = [(246, 228, 190), (240, 150, 130), (250, 214, 120), (150, 195, 240), (160, 215, 175), (205, 172, 232)]
ROOFS = [(190, 85, 65), (85, 105, 155), (125, 78, 58), (62, 140, 140), (170, 70, 90)]
TRIM = (252, 250, 242)
GLASS = (165, 215, 250)
DOOR = [(110, 70, 45), (70, 110, 160), (160, 60, 60), (60, 120, 90)]


def build(b, box, srgb, mat, ink):
    S = srgb

    def bx(size, loc, color, bevel=0.04, parent=None):
        return box(size, loc, S(color), bevel, parent=parent, bucket=b)

    def empty(loc, rz=0.0):
        e = bpy.data.objects.new("e", None)
        bpy.context.collection.objects.link(e)
        e.location = loc
        e.rotation_euler = (0, 0, math.radians(rz))
        return e

    def mesh_obj(verts, faces, color, loc, parent=None, solid=0.0):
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
        o.data.materials.append(mat(S(color)))
        if solid:
            md = o.modifiers.new("s", "SOLIDIFY")
            md.thickness = solid
        if parent is not None:
            o.parent = parent
        b.append(o)
        return o

    def gable(w, d, h, color, loc, parent=None, ridge="y"):
        """pitched roof; ridge runs along y (gable faces the front) or along x."""
        hx, hy = w / 2, d / 2
        v = [(-hx, -hy, 0), (hx, -hy, 0), (hx, hy, 0), (-hx, hy, 0), (0, -hy, h), (0, hy, h)]
        if ridge == "x":
            v = [(y, x, z) for x, y, z in v]
        f = [(0, 3, 5, 4), (1, 4, 5, 2), (0, 4, 1), (3, 2, 5)]
        return mesh_obj(v, f, color, loc, parent, solid=0.22)

    def cyl(r, h, loc, color, verts=28, parent=None):
        bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=loc)
        o = bpy.context.object
        o.data.materials.append(mat(S(color)))
        if parent is not None:
            o.parent = parent
        b.append(o)
        return o

    def cone(r, h, loc, color, verts=8, parent=None):
        bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, depth=h, location=loc)
        o = bpy.context.object
        o.data.materials.append(mat(S(color)))
        if parent is not None:
            o.parent = parent
        b.append(o)
        return o

    def ball(r, loc, color, sq=1.0):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=20, ring_count=10, location=loc)
        o = bpy.context.object
        bpy.ops.object.shade_smooth()
        o.scale = (1, 1, sq)
        o.data.materials.append(mat(S(color)))
        b.append(o)
        return o

    # ---------------------------------------------------------------- ground, plaza, road
    bx((90, 90, 0.2), (0, 8, -0.1), (112, 182, 92), 0)                                    # grass
    bx((21.0, 17.0, 0.10), (0, 2.0, 0.0), (190, 184, 172), 0)                              # plaza border
    bx((20.0, 16.0, 0.14), (0, 2.0, 0.02), (222, 216, 202), 0)                             # plaza
    for i in range(-4, 5):                                                                 # paving lines
        bx((0.06, 16.0, 0.16), (i * 2.2, 2.0, 0.03), (200, 194, 180), 0)
    cyl(4.0, 0.16, (0, 6.8, 0.06), (205, 196, 178))                                        # round inlay
    bx((100, 3.6, 0.12), (0, 12.0, 0.02), (72, 74, 86), 0)                                 # road
    bx((100, 1.1, 0.14), (0, 9.7, 0.04), (205, 200, 190), 0)                               # sidewalks
    bx((100, 1.1, 0.14), (0, 14.3, 0.04), (205, 200, 190), 0)
    for x in range(-24, 26, 4):
        bx((1.8, 0.16, 0.14), (x, 12.0, 0.1), (250, 235, 150), 0)                          # dashed line

    # ---------------------------------------------------------------- fountain
    cyl(2.0, 0.55, (0, 6.8, 0.28), (160, 162, 175))
    cyl(1.7, 0.12, (0, 6.8, 0.56), (105, 190, 245))
    cyl(0.35, 1.7, (0, 6.8, 1.2), (170, 172, 185), 16)
    cyl(1.0, 0.25, (0, 6.8, 2.0), (160, 162, 175))
    cyl(0.8, 0.1, (0, 6.8, 2.16), (105, 190, 245))
    cone(0.3, 0.9, (0, 6.8, 2.7), (140, 205, 250), 10)

    # ---------------------------------------------------------------- town hall with clock tower
    hx, hy = 0.0, 19.5
    bx((11.0, 5.6, 6.4), (hx, hy, 3.2), (240, 224, 192), 0.06)
    gable(12.4, 6.6, 2.4, ROOFS[0], (hx, hy, 6.3), ridge="x")
    bx((7.4, 0.5, 0.7), (hx, hy - 3.0, 4.6), TRIM, 0.04)                                   # porch roof beam
    for dx in (-3.2, -1.1, 1.1, 3.2):
        bx((0.55, 0.55, 4.2), (hx + dx, hy - 3.0, 2.2), TRIM, 0.05)                        # columns
    bx((9.0, 1.4, 0.3), (hx, hy - 3.4, 0.15), (200, 194, 182), 0.03)                       # steps
    bx((9.0, 1.0, 0.3), (hx, hy - 3.9, 0.04), (190, 184, 172), 0.03)
    bx((1.8, 0.16, 2.8), (hx, hy - 2.85, 1.4), DOOR[0], 0.04)
    for dx in (-4.0, 4.0):
        bx((1.1, 0.14, 1.6), (hx + dx, hy - 2.85, 3.3), GLASS, 0.03)
    bx((2.8, 2.8, 8.0), (hx, hy - 0.8, 7.8), (232, 212, 176), 0.06)                        # tower
    bx((3.2, 3.2, 0.5), (hx, hy - 0.8, 11.9), (190, 80, 62), 0.05)
    cone(2.5, 2.6, (hx, hy - 0.8, 13.45), ROOFS[0], 4).rotation_euler = (0, 0, math.radians(45))
    bx((1.7, 0.16, 1.7), (hx, hy - 2.25, 9.4), (255, 252, 242), 0.05)                      # clock face
    bx((0.1, 0.2, 0.6), (hx, hy - 2.32, 9.65), ink, 0.01)
    bx((0.5, 0.2, 0.1), (hx + 0.2, hy - 2.32, 9.4), ink, 0.01)
    bx((0.12, 0.12, 1.8), (hx, hy - 0.8, 15.3), (70, 70, 80), 0.0)                         # flag pole
    bx((0.9, 0.06, 0.55), (hx + 0.5, hy - 0.8, 15.9), (230, 60, 60), 0.0)

    # ---------------------------------------------------------------- houses
    def house(x, y, rz, w, d, h, wall, roof, door, ridge, floors=1, chimney=True):
        e = empty((x, y, 0), rz)
        bx((w, d, h), (0, 0, h / 2), wall, 0.05, e)
        rh = 1.5 + 0.2 * (floors - 1)
        if ridge == "y":
            gable(w + 0.7, d + 0.8, rh, roof, (0, 0, h), e, "y")
        else:
            gable(w + 0.8, d + 0.7, rh, roof, (0, 0, h), e, "x")
        fy = -d / 2
        bx((1.25, 0.1, 2.15), (0, fy - 0.02, 1.08), TRIM, 0.03, e)                         # door frame
        bx((0.95, 0.14, 1.95), (0, fy - 0.05, 0.98), door, 0.03, e)
        bx((0.1, 0.1, 0.1), (0.3, fy - 0.15, 1.0), (240, 200, 80), 0.02, e)                # knob
        bx((1.7, 0.55, 0.16), (0, fy - 0.3, 0.08), (200, 194, 182), 0.03, e)               # step
        bx((1.6, 0.3, 0.12), (0, fy - 0.15, 2.3), roof, 0.03, e)                           # little canopy
        wz = [h * 0.55] if floors == 1 else [h * 0.28 + 0.4, h * 0.72]
        for k, z in enumerate(wz):
            xs = (-w * 0.3, w * 0.3) if (floors == 1 or k == 1) else (-w * 0.3, w * 0.3)
            for sx in xs:
                if floors > 1 and k == 0 and abs(sx) < 0.01:
                    continue
                bx((1.25, 0.1, 1.25), (sx, fy - 0.02, z), TRIM, 0.03, e)
                bx((0.98, 0.12, 0.98), (sx, fy - 0.05, z), GLASS, 0.02, e)
                bx((0.07, 0.14, 0.98), (sx, fy - 0.08, z), TRIM, 0.0, e)
                bx((0.98, 0.14, 0.07), (sx, fy - 0.08, z), TRIM, 0.0, e)
                bx((0.34, 0.12, 1.2), (sx - 0.82, fy - 0.04, z), roof, 0.02, e)           # shutters
                bx((0.34, 0.12, 1.2), (sx + 0.82, fy - 0.04, z), roof, 0.02, e)
                bx((1.3, 0.28, 0.2), (sx, fy - 0.2, z - 0.72), (130, 90, 60), 0.02, e)    # flower box
                bx((1.15, 0.26, 0.16), (sx, fy - 0.2, z - 0.58), (235, 90, 110), 0.05, e)
        if chimney:
            bx((0.75, 0.75, 1.6), (w * 0.25, d * 0.1, h + rh * 0.7 + 0.5), (170, 90, 70), 0.03, e)
            bx((0.95, 0.95, 0.18), (w * 0.25, d * 0.1, h + rh * 0.7 + 1.35), (110, 70, 55), 0.03, e)
        return e

    def fence(x, y, length, rz=0.0):
        e = empty((x, y, 0), rz)
        n = int(length / 0.55)
        for i in range(n + 1):
            bx((0.13, 0.1, 0.8), (-length / 2 + i * length / n, 0, 0.4), TRIM, 0.02, e)
        bx((length, 0.08, 0.1), (0, 0, 0.6), TRIM, 0.01, e)
        bx((length, 0.08, 0.1), (0, 0, 0.25), TRIM, 0.01, e)

    def bush(x, y, s=1.0, flowers=True):
        bx((1.5 * s, 1.1 * s, 0.9 * s), (x, y, 0.45 * s), (60, 150, 75), 0.3 * s)
        if flowers:
            for i, c in enumerate(((240, 90, 110), (255, 215, 90), (250, 250, 250))):
                bx((0.22, 0.22, 0.22), (x - 0.4 * s + i * 0.4 * s, y - 0.5 * s, 0.85 * s), c, 0.05)

    layout = [   # x, y, rotation, w, d, h, wall, roof, door, ridge, floors
        (-8.0, 18.5, 0, 4.4, 4.2, 3.6, 1, 1, 1, "y", 1),
        (8.0, 18.5, 0, 4.4, 4.2, 4.4, 2, 3, 2, "x", 2),
        (-14.5, 17.5, 0, 4.2, 4.0, 3.4, 3, 2, 0, "y", 1),
        (14.5, 17.5, 0, 4.2, 4.0, 3.4, 4, 4, 3, "y", 1),
        (-21.0, 16.5, 0, 4.4, 4.2, 4.4, 5, 0, 1, "x", 2),
        (21.0, 16.5, 0, 4.4, 4.2, 3.6, 0, 1, 2, "y", 1),
        (-15.8, 8.0, 90, 4.4, 4.2, 4.4, 2, 1, 3, "x", 2),
        (-15.8, 2.5, 90, 4.2, 4.0, 3.4, 0, 3, 0, "y", 1),
        (-15.8, -3.0, 90, 4.4, 4.2, 3.6, 4, 2, 2, "y", 1),
        (15.8, 8.0, -90, 4.2, 4.0, 3.4, 1, 4, 1, "y", 1),
        (15.8, 2.5, -90, 4.4, 4.2, 4.4, 3, 0, 3, "x", 2),
        (15.8, -3.0, -90, 4.2, 4.0, 3.6, 5, 2, 0, "y", 1),
    ]
    for (x, y, rz, w, d, h, wi, ri, di, ridge, fl) in layout:
        house(x, y, rz, w, d, h, WALLS[wi % 6], ROOFS[ri % 5], DOOR[di % 4], ridge, fl, chimney=(wi % 2 == 0))
    for x, y, rz in ((-15.8 + 3.3, 8.0, 90), (-15.8 + 3.3, 2.5, 90), (-15.8 + 3.3, -3.0, 90),
                     (15.8 - 3.3, 8.0, 90), (15.8 - 3.3, 2.5, 90), (15.8 - 3.3, -3.0, 90)):
        fence(x, y, 3.6, rz)
    for x in (-8.0, 8.0, -14.5, 14.5):
        fence(x, 15.8, 4.0)
    for x, y in ((-5.2, 17.3), (5.2, 17.3), (-11.0, 16.4), (11.0, 16.4), (-4.2, 16.2), (4.2, 16.2)):
        bush(x, y)
    for x, y in ((-12.8, 6.2), (-12.8, 0.8), (12.8, 6.2), (12.8, 0.8)):
        bush(x, y, 0.8)

    # ---------------------------------------------------------------- trees
    def round_tree(x, y, s=1.0):
        bx((0.55 * s, 0.55 * s, 2.0 * s), (x, y, 1.0 * s), (115, 78, 45), 0.04)
        bx((2.7 * s, 2.7 * s, 2.3 * s), (x, y, 3.0 * s), (62, 160, 78), 0.7 * s)
        bx((1.7 * s, 1.7 * s, 1.4 * s), (x, y, 4.3 * s), (78, 180, 92), 0.5 * s)

    def pine(x, y, s=1.0):
        bx((0.5 * s, 0.5 * s, 1.2 * s), (x, y, 0.6 * s), (110, 75, 45), 0.03)
        for k, (r, hh, z) in enumerate(((1.7, 1.8, 2.0), (1.35, 1.6, 3.1), (1.0, 1.5, 4.1))):
            cone(r * s, hh * s, (x, y, z * s), (38 + 12 * k, 120 + 14 * k, 70), 8)

    for x, y in ((-9.8, 10.0), (9.8, 10.0), (-19.5, 8.0), (19.5, 8.0), (-20.0, -1.5), (20.0, -1.5),
                 (-11.5, 22.0), (11.5, 22.0)):
        round_tree(x, y, 1.0)
    for x, y in ((-18.5, 13.0), (18.5, 13.0), (-26.0, 12.0), (26.0, 12.0), (-25.0, 3.0), (25.0, 3.0),
                 (-17.0, 21.5), (17.0, 21.5), (-4.5, 24.0), (4.5, 24.0), (-27.0, 20.0), (27.0, 20.0)):
        pine(x, y, 1.15)

    # ---------------------------------------------------------------- street furniture
    for x in (-5.6, 5.6):                                                                   # benches facing the plaza
        bx((2.4, 0.6, 0.16), (x, 9.0, 0.8), (150, 100, 60), 0.02)
        bx((2.4, 0.14, 0.65), (x, 9.35, 1.15), (150, 100, 60), 0.02)
        bx((0.14, 0.5, 0.8), (x - 1.0, 9.0, 0.4), (70, 70, 80), 0.01)
        bx((0.14, 0.5, 0.8), (x + 1.0, 9.0, 0.4), (70, 70, 80), 0.01)
    for x in (-9.0, -2.8, 2.8, 9.0):                                                         # lamps
        bx((0.22, 0.22, 4.2), (x, 8.8, 2.1), (60, 62, 74), 0.02)
        bx((0.9, 0.9, 0.5), (x, 8.8, 4.4), (255, 240, 170), 0.08)
        bx((1.1, 1.1, 0.14), (x, 8.8, 4.7), (60, 62, 74), 0.02)
    bx((3.2, 1.8, 0.16), (-9.0, 4.6, 2.3), (225, 70, 70), 0.03)                              # market stall
    bx((3.2, 1.8, 0.16), (-9.0, 4.6, 2.18), (250, 245, 240), 0.03)
    for sx in (-10.4, -7.6):
        bx((0.14, 0.14, 2.2), (sx, 4.0, 1.1), (120, 80, 50), 0.01)
    bx((2.8, 1.0, 0.95), (-9.0, 4.8, 0.48), (150, 100, 60), 0.03)
    for i, c in enumerate(((230, 70, 70), (250, 200, 60), (120, 200, 90), (250, 140, 60))):
        bx((0.5, 0.5, 0.4), (-9.9 + i * 0.65, 4.8, 1.15), c, 0.12)
    car = [bx((3.4, 1.7, 0.9), (-1.5, 11.4, 0.75), (70, 130, 220), 0.14),
           bx((1.9, 1.6, 0.8), (-1.3, 11.4, 1.55), (200, 235, 255), 0.12)]
    for wx in (-2.5, -0.5):
        car.append(bx((0.75, 0.2, 0.75), (wx, 10.5, 0.38), ink, 0.1))
    for o in car:
        o["anim"], o["bx"] = "car", o.location.x

    # ---------------------------------------------------------------- distance: hills, mountains, clouds
    for x, y, sx, sy, sz, c in ((-30, 48, 20, 9, 7, (96, 170, 84)), (4, 52, 26, 10, 9, (84, 158, 78)),
                                (34, 47, 18, 8, 6, (104, 176, 90)), (-52, 40, 16, 9, 8, (90, 164, 80))):
        o = ball(1.0, (x, y, 0), c)
        o.scale = (sx, sy, sz)
        o.visible_shadow = False
    for x, y, r, h in ((-14, 62, 16, 18), (18, 66, 20, 24), (46, 58, 14, 15)):
        cone(r, h, (x, y, h / 2 - 0.5), (140, 158, 190), 6).visible_shadow = False
        cone(r * 0.32, h * 0.3, (x, y, h - h * 0.15 - 0.5), (250, 250, 255), 6).visible_shadow = False
    for cx, cz in ((-8, 20), (4, 24), (14, 19), (-20, 23), (28, 22)):
        for k, (dx, dz, w, hh) in enumerate(((0, 0, 4.4, 1.5), (1.8, 0.5, 3.0, 1.4), (-1.9, 0.2, 2.6, 1.2))):
            c_ = bx((w, 1.7, hh), (cx + dx, 34, cz + dz), (255, 255, 255), 0.5)
            c_["anim"], c_["bx"] = "cloud", cx + dx
            c_.visible_shadow = False
