"""Resume scroll-world: a toy harbor town at night, built from glossy toy pieces (Blender 5.2, EEVEE, Python only).

One world (layout: production/WORLD.md): build_world() makes the land, road and filler; every registered stop is
built at its origin, and --stop picks the camera framing. Later stops (town overview, lighthouse + archive, pier)
are added as more build_<stop>() functions and registered in STOPS.

Stops:
  overview  stop 1: the town centre (fountain square, ring of houses); its framing is the hero shot of the whole town
  gate      stop 2: two peg figures reach a one-way turnstile at once; a slow conveyor belt behind the booth
  port      stop 3: a gantry crane lifts small toy buildings into shipping containers; a guard tower at the quay edge
  workshop  stop 4: robot A builds a gear, it rides a track to robot B at an inspection desk
  lighthouse stop 5: a striped lighthouse with a soft beam over the town; an open archive of drawer cabinets
  pier      stop 6: six plain signposts down to a wooden pier with a moored boat (try --light dawn)
  map       the whole world from high above, grey placeholders for later stops (-> <out>/layout-map.png)

Usage:
  blender -b --factory-startup --python world.py -- --stop port --light night --res-pct 100 --samples 24 --out ../lookdev/v1
Options:
  --stop NAME       which stop to build and frame (default port)
  --light L[,L]     lighting variant(s): night | dusk | dawn (one still per variant -> <out>/<stop>-<light>.png)
  --res-pct P       % of 1280x720
  --samples N       EEVEE samples (default 24)
  --fstop F         camera f-stop for the tilt-shift depth of field (0 = off)
  --save FILE       also save the .blend
  --no-render       build the scene only (quick check)
  --film            render the flight (one take, 24 fps, FILM_LENGTH s) -> <out>/#####.png, skips existing frames
  --frames A-B      film frame range (1-based)      --step N   only every Nth frame (preview)
  --frame-list L    film: only these frames (comma separated); with --no-render: print the story pieces, no render
  --report          film: print stop windows, camera path and the closest camera approach to any mesh (no render)
Film:
  blender -b --factory-startup --python-exit-code 1 --python world.py -- --film --frames 1-120 --out ../renders/desk
"""
import argparse
import math
import os
import random
import sys
import time

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from nodekit import link, link_obj, math_node, new_material, node, setup_compositor, srgb  # noqa: E402

RES = (1280, 720)
SOFT = 2.2          # bevel multiplier: big rounded edges read as moulded plastic toys
FPS = 24
QUAY_TOP = 0.7
LAMP_K = 1.0         # lamp brightness for the current light variant (dawn dims the lamps)

# saturated toy palette (no logos, no text, no numbers anywhere)
PAL = dict(
    red="e63946", blue="2f6fe4", yellow="ffc43d", green="3fbf6f", orange="ff8a2a", teal="1fb5b0",
    purple="8a5cf0", pink="ff6fa5", cream="f3e6cc", white="f4f2ec", navy="2b3350", grey="9aa3b5",
    quay="c7cfdc", dark="3a4256", brown="a0643c", rope="e0b878", kerb="4a5268",
    tile="d3dae5", seam="7d8699", rubber="1c1e24", paint="ffd04a", land="2e6e52", pave="a8916f", sand="e6cfa0",
)


# ---------------------------------------------------------------- materials
_MATS = {}


def toy_mat(col, rough=0.16, coat=0.8):
    """Glossy toy plastic: low roughness base + clear coat for the sharp sheen."""
    key = (col, rough, coat)
    if key in _MATS:
        return _MATS[key]
    m, nt, out = new_material(f"Toy_{col}_{rough}")
    b = node(nt, "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = srgb(PAL.get(col, col))
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.04
    link(nt, b.outputs[0], out.inputs["Surface"])
    _MATS[key] = m
    return m


def glow_mat(col="ffc46b", strength=7.0):
    key = ("glow", col, strength)
    if key in _MATS:
        return _MATS[key]
    m, nt, out = new_material(f"Glow_{col}")
    b = node(nt, "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = srgb(col)
    b.inputs["Roughness"].default_value = 0.2
    b.inputs["Emission Color"].default_value = srgb(col)
    b.inputs["Emission Strength"].default_value = strength
    link(nt, b.outputs[0], out.inputs["Surface"])
    _MATS[key] = m
    return m


def water_mat(col):
    """Dark glossy water; a soft noise bump breaks the light reflections into toy ripples."""
    m, nt, out = new_material("Water")
    b = node(nt, "ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = srgb(col)
    b.inputs["Roughness"].default_value = 0.1
    b.inputs["Coat Weight"].default_value = 0.4
    tc = node(nt, "ShaderNodeTexCoord")
    # gentle low swell: soft wave bands distorted by noise, plus a small noise chop
    wv = node(nt, "ShaderNodeTexWave")
    wv.inputs["Scale"].default_value = 0.35
    wv.inputs["Distortion"].default_value = 6.0
    wv.inputs["Detail"].default_value = 2.0
    link(nt, tc.outputs["Object"], wv.inputs["Vector"])
    nz = node(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.8
    nz.inputs["Detail"].default_value = 3.0
    link(nt, tc.outputs["Object"], nz.inputs["Vector"])
    h = math_node(nt, "MULTIPLY_ADD", wv.outputs["Fac"], 0.7, math_node(nt, "MULTIPLY", nz.outputs["Fac"], 0.3))
    bp = node(nt, "ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.35
    link(nt, h, bp.inputs["Height"])
    link(nt, bp.outputs[0], b.inputs["Normal"])
    link(nt, b.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- toy primitives (rounded, smooth)
def _obj(name, bm, mat, loc, rot, parent, bevel, seg=6, angle=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    me.materials.append(mat)
    ob = link_obj(bpy.data.objects.new(name, me))
    ob.location = loc
    ob.rotation_euler = rot
    if parent is not None:
        ob.parent = parent
    if bevel > 0:
        bv = ob.modifiers.new("Bevel", "BEVEL")
        bv.width = bevel
        bv.segments = seg
        bv.harden_normals = True
        if angle is not None:
            bv.limit_method = "ANGLE"
            bv.angle_limit = math.radians(angle)
    return ob


def rbox(name, size, loc, mat, r=0.08, rot=(0, 0, 0), parent=None):
    """Rounded box; size = full extents, loc = centre."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    return _obj(name, bm, mat, loc, rot, parent, min(r * SOFT, min(size) * 0.45))


def rcyl(name, radius, depth, loc, mat, r=0.04, rot=(0, 0, 0), parent=None, seg=28, radius2=None):
    """Cylinder (or cone with radius2) along local Z, centred; caps get a soft bevel."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=radius,
                          radius2=radius if radius2 is None else radius2, depth=depth)
    return _obj(name, bm, mat, loc, rot, parent, min(r * SOFT, depth * 0.45, radius * 0.45), angle=40)


def sphere(name, radius, loc, mat, scale=(1, 1, 1), parent=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=radius)
    for v in bm.verts:
        v.co = Vector((v.co.x * scale[0], v.co.y * scale[1], v.co.z * scale[2]))
    return _obj(name, bm, mat, loc, (0, 0, 0), parent, 0)


def prism_roof(name, w, d, h, loc, mat, parent=None):
    """Pitched roof: ridge along x, base w x d at loc.z."""
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((-w / 2, -d / 2, 0), (w / 2, -d / 2, 0), (w / 2, d / 2, 0), (-w / 2, d / 2, 0),
                                     (-w / 2, 0, h), (w / 2, 0, h))]
    for f in ((0, 1, 2, 3), (0, 4, 5, 1), (3, 2, 5, 4), (0, 3, 4), (1, 5, 2)):
        bm.faces.new([vs[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(name, bm, mat, loc, (0, 0, 0), parent, 0.1)


def torus(name, R_, r, loc, mat, rot=(0, 0, 0), parent=None, seg=32, ring=12):
    """Torus in the local XY plane (major radius R_, tube radius r)."""
    bm = bmesh.new()
    vs = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        for j in range(ring):
            b = 2 * math.pi * j / ring
            vs.append(bm.verts.new(((R_ + r * math.cos(b)) * math.cos(a), (R_ + r * math.cos(b)) * math.sin(a),
                                    r * math.sin(b))))
    for i in range(seg):
        for j in range(ring):
            q = [vs[i * ring + j], vs[((i + 1) % seg) * ring + j], vs[((i + 1) % seg) * ring + (j + 1) % ring],
                 vs[i * ring + (j + 1) % ring]]
            bm.faces.new(q)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(name, bm, mat, loc, rot, parent, 0)


def rod(name, a, b, radius, mat, parent=None):
    a, b = Vector(a), Vector(b)
    d = b - a
    ob = rcyl(name, radius, d.length, (a + b) / 2, mat, r=0.0, parent=parent, seg=16)
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return ob


def spot_light(name, loc, color, energy, size_deg=110, blend=0.7, radius=0.1, parent=None, spec=0.2):
    """Downward spot: a soft round pool of light on the ground."""
    ld = bpy.data.lights.new(name, "SPOT")
    ld.color = srgb(color)[:3]
    ld.energy = energy
    ld.spot_size = math.radians(size_deg)
    ld.spot_blend = blend
    ld.shadow_soft_size = radius
    ld.specular_factor = spec
    ob = link_obj(bpy.data.objects.new(name, ld))
    ob.location = loc
    if parent is not None:
        ob.parent = parent
    return ob


def group(name, loc=(0, 0, 0), rot_z=0.0, parent=None):
    e = link_obj(bpy.data.objects.new(name, None))
    e.location = loc
    e.rotation_euler = (0, 0, rot_z)
    if parent is not None:
        e.parent = parent
    return e


def point_light(name, loc, color, energy, radius=0.15, parent=None, spec=1.0):
    """spec < 1 keeps a light out of the glossy water (no stray highlight blobs)."""
    ld = bpy.data.lights.new(name, "POINT")
    ld.color = srgb(color)[:3]
    ld.energy = energy
    ld.shadow_soft_size = radius
    ld.specular_factor = spec
    ob = link_obj(bpy.data.objects.new(name, ld))
    ob.location = loc
    if parent is not None:
        ob.parent = parent
    return ob


# ---------------------------------------------------------------- toy pieces (shared by all stops)
def toy_house(name, loc, body="cream", roof="red", w=0.9, d=0.8, h=0.75, style="pitched", rot_z=0.0, parent=None,
              spill=12.0):
    """Small toy building, origin at the floor centre, front (door, windows) facing -y. Windows glow warm."""
    g = group(name, loc, rot_z, parent)
    rbox(f"{name}_body", (w, d, h), (0, 0, h / 2), toy_mat(body), r=0.08, parent=g)
    if style == "pitched":
        rbox(f"{name}_eave", (w + 0.14, d + 0.14, 0.06), (0, 0, h + 0.03), toy_mat(roof), r=0.025, parent=g)
        prism_roof(f"{name}_roof", w + 0.1, d + 0.12, 0.45 * d + 0.1, (0, 0, h + 0.05), toy_mat(roof), parent=g)
        top = h + 0.5 * d
    else:   # flat roof with a chunky rim
        rbox(f"{name}_roof", (w + 0.1, d + 0.1, 0.14), (0, 0, h + 0.06), toy_mat(roof), r=0.05, parent=g)
        rbox(f"{name}_cap", (w * 0.4, d * 0.4, 0.16), (w * 0.15, d * 0.1, h + 0.2), toy_mat(roof), r=0.05, parent=g)
        top = h + 0.28
    win = glow_mat()
    rbox(f"{name}_door", (0.2, 0.04, 0.34), (-w * 0.22, -d / 2 - 0.01, 0.17), toy_mat("navy"), r=0.03, parent=g)
    rbox(f"{name}_win0", (0.2, 0.04, 0.18), (w * 0.2, -d / 2 - 0.01, h * 0.6), win, r=0.03, parent=g)
    if h > 0.9:
        rbox(f"{name}_win1", (0.2, 0.04, 0.18), (-w * 0.22, -d / 2 - 0.01, h * 0.78), win, r=0.03, parent=g)
    rbox(f"{name}_win2", (0.04, 0.2, 0.18), (w / 2 + 0.01, 0, h * 0.6), win, r=0.03, parent=g)
    if spill:
        point_light(f"{name}_spill", (w * 0.1, -d / 2 - 0.3, h * 0.45), "ffb45a", spill, 0.25, parent=g, spec=0.3)
    g["top"] = top
    return g


def container(name, loc, col, rot_z=0.0, open_end=False, parent=None, L=2.6, W=1.15, H=1.15):
    """Toy shipping container along local x. open_end: the -x end is open and the inside is hollow."""
    g = group(name, loc, rot_z, parent)
    m = toy_mat(col)
    if not open_end:
        rbox(f"{name}_box", (L, W, H), (0, 0, H / 2), m, r=0.08, parent=g)
    else:
        t = 0.08
        rbox(f"{name}_floor", (L, W, t), (0, 0, t / 2), m, r=0.03, parent=g)
        rbox(f"{name}_wl", (L, t, H), (0, -W / 2 + t / 2, H / 2), m, r=0.03, parent=g)
        rbox(f"{name}_wr", (L, t, H), (0, W / 2 - t / 2, H / 2), m, r=0.03, parent=g)
        rbox(f"{name}_back", (t, W, H), (L / 2 - t / 2, 0, H / 2), m, r=0.03, parent=g)
        # the two doors swung open against the side walls
        for s in (-1, 1):
            rbox(f"{name}_door{s}", (0.05, W / 2, H - 0.06), (-L / 2 - 0.02, s * (W / 2 + W / 4 - 0.02), H / 2), m,
                 r=0.02, rot=(0, 0, 0), parent=g)
        point_light(f"{name}_inL", (0.2, 0, H * 0.75), "ffbe66", 30.0, 0.25, parent=g, spec=0.3)
        sphere(f"{name}_ok", 0.12, (-L / 2 + 0.14, -W / 2 + 0.04, H + 0.06), glow_mat("5dff8a", 0.0), parent=g)
        point_light(f"{name}_okL", (-L / 2 + 0.14, -W / 2 - 0.2, H + 0.25), "5dff8a", 0.0, 0.1, parent=g, spec=0.1)
    # chunky ribs on the long sides (raised bands catch the specular)
    for i in range(5):
        x = -L / 2 + L * (i + 0.5) / 5
        for s in (-1, 1):
            rbox(f"{name}_rib{i}{s}", (0.16, 0.08, H - 0.2), (x, s * (W / 2 + 0.03), H / 2), m, r=0.03, parent=g)
    return g


def toy_figure(name, loc, col, h=0.42, parent=None):
    """Peg figure: rounded body + ball head, no face."""
    g = group(name, loc, 0.0, parent)
    rcyl(f"{name}_body", 0.09, h * 0.62, (0, 0, h * 0.31), toy_mat(col), r=0.06, radius2=0.075, parent=g)
    sphere(f"{name}_head", 0.085, (0, 0, h * 0.62 + 0.08), toy_mat("cream"), parent=g)
    return g


def lamp_post(name, loc, h=1.6, col="navy", light="ffb35c", energy=120.0, parent=None):
    g = group(name, loc, 0.0, parent)
    rcyl(f"{name}_base", 0.17, 0.14, (0, 0, 0.07), toy_mat(col), r=0.04, parent=g)
    rcyl(f"{name}_pole", 0.07, h, (0, 0, h / 2), toy_mat(col), r=0.0, parent=g)
    rcyl(f"{name}_cap", 0.22, 0.12, (0, 0, h + 0.24), toy_mat(col), r=0.04, radius2=0.08, parent=g)
    sphere(f"{name}_bulb", 0.14, (0, 0, h + 0.08), glow_mat(light, 8.0), parent=g)
    pool = spot_light(f"{name}_pool", (0, 0, h - 0.1), light, energy * 3.0 * LAMP_K, parent=g)
    bulb = point_light(f"{name}_L", (0, 0, h + 0.02), light, energy * 0.3 * LAMP_K, 0.12, parent=g, spec=0.1)
    pool["lamp_base"], bulb["lamp_base"] = energy * 3.0, energy * 0.3     # the film dims these at dawn
    # the pool spot sits inside the pole top: with a shadow map the pole blocks it (pools only showed where EEVEE's
    # shadow buffer overflowed), so the pool casts no shadow, like the hamlet lamps
    pool.data.use_shadow = False
    return g


def bollard(name, loc, parent=None, rope=False):
    g = group(name, loc, 0.0, parent)
    rcyl(f"{name}_post", 0.12, 0.26, (0, 0, 0.13), toy_mat("dark"), r=0.03, parent=g)
    rcyl(f"{name}_cap", 0.17, 0.09, (0, 0, 0.29), toy_mat("dark"), r=0.03, parent=g)
    if rope:
        for i in range(3):
            torus(f"{name}_rope{i}", 0.15, 0.035, (0, 0, 0.06 + i * 0.065), toy_mat("rope", 0.45, 0.2), parent=g)
    return g


def gantry_crane(name, loc, col="yellow", accent="red", parent=None):
    """Ship-to-shore toy crane: 4 legs on the quay, a boom out over the water (-y), trolley + spreader."""
    g = group(name, loc, 0.0, parent)
    leg, acc = toy_mat(col), toy_mat(accent)
    hx, hy, H = 1.5, 1.8, 5.4
    for sx in (-1, 1):
        for sy in (-1, 1):
            rbox(f"{name}_leg{sx}{sy}", (0.62, 0.62, H), (sx * hx, sy * hy, H / 2 + 0.3), leg, r=0.12, parent=g)
            rbox(f"{name}_foot{sx}{sy}", (0.95, 1.15, 0.36), (sx * hx, sy * hy, 0.18), acc, r=0.1, parent=g)
            for k in (-1, 1):
                rcyl(f"{name}_wheel{sx}{sy}{k}", 0.17, 0.16, (sx * hx + sx * 0.52, sy * hy + k * 0.3, 0.17),
                     toy_mat("rubber", 0.5, 0.2), r=0.04, rot=(0, math.pi / 2, 0), parent=g)
        rbox(f"{name}_sill{sx}", (0.72, 2 * hy + 0.7, 0.72), (sx * hx, 0, H + 0.3), leg, r=0.14, parent=g)
        rbox(f"{name}_mid{sx}", (0.46, 2 * hy, 0.46), (sx * hx, 0, 2.0), acc, r=0.1, parent=g)
    for sy in (-1, 1):
        rbox(f"{name}_cross{sy}", (2 * hx + 0.7, 0.72, 0.72), (0, sy * hy, H + 0.3), leg, r=0.14, parent=g)
    # boom: back end over the quay, tip far out over the water
    bz = H + 1.05
    g["bz"] = bz
    rbox(f"{name}_boom", (1.25, 13.0, 0.82), (0, -3.2, bz), leg, r=0.16, parent=g)
    rbox(f"{name}_tip", (1.45, 0.9, 1.05), (0, -9.6, bz), acc, r=0.16, parent=g)
    rbox(f"{name}_weight", (1.9, 1.7, 1.2), (0, 2.8, bz + 0.5), acc, r=0.18, parent=g)
    # A-frame apex + tie rods
    apex = Vector((0, hy, H + 3.2))
    for sx in (-1, 1):
        rod(f"{name}_apex{sx}", (sx * hx, hy, H + 0.5), apex, 0.22, leg, parent=g)
    sphere(f"{name}_apexcap", 0.36, apex, acc, parent=g)
    rod(f"{name}_tie0", apex, (0, -9.3, bz + 0.4), 0.08, toy_mat("dark"), parent=g)
    rod(f"{name}_tie1", apex, (0, -4.5, bz + 0.4), 0.08, toy_mat("dark"), parent=g)
    rod(f"{name}_tie2", apex, (0, 2.8, bz + 1.0), 0.08, toy_mat("dark"), parent=g)
    # operator cab under the boom with a lit window (inside the legs, clear of the trolley)
    rbox(f"{name}_cab", (0.9, 0.9, 0.75), (0.75, 0.6, bz - 0.75), toy_mat("white"), r=0.12, parent=g)
    rbox(f"{name}_cabwin", (0.6, 0.06, 0.3), (0.75, 0.13, bz - 0.7), glow_mat("ffd27a", 6.0), r=0.03, parent=g)
    # floodlights under the boom: the near one lights the apron, the far one only lights the boom tip
    for i, y in enumerate((-7.5, -0.6)):
        rcyl(f"{name}_flood{i}", 0.2, 0.12, (0, y, bz - 0.46), glow_mat("ffe2a8", 6.0), r=0.03, parent=g)
        spot_light(f"{name}_floodL{i}", (0, y, bz - 0.6), "ffd59a", 700.0 if i else 150.0, size_deg=80,
                   radius=0.3, parent=g, spec=0.1)
    return g


def guard_tower(name, loc, parent=None):
    g = group(name, loc, 0.0, parent)
    leg = toy_mat("white")
    for sx in (-1, 1):
        for sy in (-1, 1):
            rbox(f"{name}_leg{sx}{sy}", (0.24, 0.24, 1.9), (sx * 0.34, sy * 0.34, 0.95), leg, r=0.08, parent=g)
    rbox(f"{name}_deck", (1.15, 1.15, 0.2), (0, 0, 1.95), toy_mat("blue"), r=0.08, parent=g)
    rbox(f"{name}_cabin", (0.9, 0.9, 0.66), (0, 0, 2.36), toy_mat("blue"), r=0.12, parent=g)
    for i, (x, y, sx, sy) in enumerate(((0, -0.46, 0.5, 0.05), (0.46, 0, 0.05, 0.5), (-0.46, 0, 0.05, 0.5))):
        rbox(f"{name}_win{i}", (sx, sy, 0.26), (x, y, 2.38), glow_mat("ffd27a", 3.5), r=0.02, parent=g)
    rcyl(f"{name}_roof", 0.74, 0.46, (0, 0, 2.92), toy_mat("red"), r=0.06, radius2=0.12, parent=g)
    sphere(f"{name}_beacon", 0.16, (0, 0, 3.24), glow_mat("ffb04a", 3.0), parent=g)
    point_light(f"{name}_beaconL", (0, 0, 3.45), "ffb04a", 120.0, 0.15, parent=g, spec=0.05)
    point_light(f"{name}_cabinL", (0, -0.8, 2.3), "ffd27a", 50.0, 0.3, parent=g, spec=0.1)
    spot_light(f"{name}_pool", (0, 0, 1.8), "ffc070", 300.0, parent=g)
    rbox(f"{name}_ladder", (0.26, 0.05, 1.9), (0, -0.4, 0.95), toy_mat("dark"), r=0.02, parent=g)
    return g


def build_quay(root, top, size=(16.0, 9.5), cy=2.25):
    """Toy quay: darker base slab, a grid of raised rounded paving tiles, a dark kerb on the water side,
    painted ground lines (plain stripes, no markings), crane rails, tire bumpers and bollards with rope."""
    sx, sy = size
    y0 = cy - sy / 2
    rbox("QuayBase", (sx, sy, 1.6), (0, cy, top - 0.86), toy_mat("seam", 0.35, 0.3), r=0.2, parent=root)
    nx, ny, gap = 8, 5, 0.07
    tw, td = (sx - 0.6) / nx, (sy - 0.9) / ny
    for i in range(nx):
        for j in range(ny):
            x = -sx / 2 + 0.3 + tw * (i + 0.5)
            y = y0 + 0.6 + td * (j + 0.5)
            rbox(f"Tile{i}_{j}", (tw - gap, td - gap, 0.14), (x, y, top - 0.07), toy_mat("tile", 0.2, 0.6), r=0.04,
                 parent=root)
    rbox("Kerb", (sx, 0.5, 0.3), (0, y0 + 0.25, top - 0.03), toy_mat("kerb", 0.25, 0.6), r=0.1, parent=root)
    paint = toy_mat("paint", 0.25, 0.6)
    rbox("LineApron", (sx - 1.2, 0.1, 0.02), (0, y0 + 0.85, top + 0.01), paint, r=0.01, parent=root)
    rbox("LineYard", (sx - 1.2, 0.1, 0.02), (0, cy + 0.15, top + 0.01), paint, r=0.01, parent=root)
    for k in range(6):   # dashed lane down the middle of the apron
        rbox(f"LineDash{k}", (0.7, 0.08, 0.02), (0.8 + k * 1.15, y0 + 2.2, top + 0.01), toy_mat("white", 0.25, 0.6),
             r=0.01, parent=root)
    for i, y in enumerate((-1.6, 2.0)):     # under the crane's feet: the gantry drives along the quay (x)
        rbox(f"Rail{i}", (sx - 0.8, 0.2, 0.05), (0, y, top + 0.02), toy_mat("dark"), r=0.015, parent=root)
    rubber = toy_mat("rubber", 0.5, 0.2)
    for i, x in enumerate((-6.6, -4.3, -2.0, 0.3, 2.0, 4.0, 6.0)):
        torus(f"Tire{i}", 0.22, 0.09, (x, y0 - 0.1, top - 0.45), rubber, rot=(math.pi / 2, 0, 0), parent=root)
    for i, x in enumerate((-7.0, -5.4, 2.6, 5.0)):
        # the two inside the crane's travel sit at the kerb edge, out of its foot lane
        bollard(f"Bollard{i}", (x, y0 + (0.12 if i >= 2 else 0.3), top), parent=root, rope=i in (1, 3))


# ---------------------------------------------------------------- stop 3: the container port
PORT = Vector((0.0, 0.0, 0.0))
PORT_CONT_X = (-0.6, 1.8, 4.2)     # the 3 open containers (y 0.2); each story house waits 1.2 to the left of its own
PORT_HOUSE_X = (-1.8, 0.6, 3.0)
HOIST_DX = -0.5     # the hoist hangs left of the crane centre, so the front-right leg does not hide the lifted house


def build_port(o=PORT):
    """Quay + gantry crane + container stacks + 8 toy buildings (3 in open containers, 1 on the crane, 4 waiting)
    + guard tower at the quay edge. Returns the framing for the lookdev camera."""
    root = group("Port", o)
    top = QUAY_TOP
    build_quay(root, top)

    crane = gantry_crane("Crane", (-1.7, 0.2, top), parent=root)
    # the lifted building: trolley on the boom, spreader, 4 cables, the house hanging under it
    bz = crane["bz"]
    trolley_y = -4.2        # out past the front legs, over the quay edge, so the lifted house reads clearly
    rbox("Trolley", (1.4, 1.1, 0.5), (0, trolley_y, bz - 0.66), toy_mat("red"), r=0.12, parent=crane)
    spreader_z = 4.3
    rbox("Spreader", (1.5, 1.2, 0.2), (0, trolley_y, spreader_z), toy_mat("red"), r=0.08, parent=crane)
    for sx in (-1, 1):
        rod(f"Cable{sx}", (sx * 0.35, trolley_y, bz - 0.9), (sx * 0.5, trolley_y, spreader_z), 0.04,
            toy_mat("dark"), parent=crane)
    toy_house("HouseLifted", (0, trolley_y, 2.4), body="pink", roof="purple", w=0.95, d=0.85, h=0.85,
              rot_z=0.45, parent=crane, spill=0.0)
    point_light("HouseLiftedL", (1.2, trolley_y - 0.8, 3.0), "ffc27a", 45.0, 0.3, parent=crane, spec=0.1)
    for sx in (-1, 1):
        for sy in (-1, 1):
            rod(f"Sling{sx}{sy}", (sx * 0.55, trolley_y + sy * 0.45, spreader_z - 0.05),
                (sx * 0.3, trolley_y + sy * 0.25, 2.4 + 0.95), 0.025, toy_mat("dark"), parent=crane)

    # container stacks behind the crane (closed boxes)
    cols = ["red", "blue", "green", "orange", "teal", "yellow", "purple", "blue", "red", "teal", "orange", "green",
            "pink", "yellow"]
    k = 0
    for cx, heights in ((-6.2, (3, 2, 3)), (-3.4, (2, 1, 2))):
        for j, y in enumerate((3.3, 4.55, 5.8)):
            for lvl in range(heights[j]):
                container(f"Box{k}", (cx, y, top + lvl * 1.17), cols[k % len(cols)], parent=root)
                k += 1
    # open containers on the apron with buildings already inside
    house_specs = [("cream", "red", "pitched"), ("white", "blue", "flat"), ("yellow", "green", "pitched")]
    for i, x in enumerate(PORT_CONT_X):     # between the crane's leg lanes, so the gantry drives over them
        c = container(f"Open{i}", (x, 0.2, top), ("blue", "red", "teal")[i], rot_z=math.pi / 2, open_end=True,
                      parent=root, L=2.35)
        body, roof, style = house_specs[i]
        toy_house(f"HouseIn{i}", (-0.1, 0, 0.08), body=body, roof=roof, style=style, w=0.8, d=0.75,
                  h=0.55 if style == "pitched" else 0.62, rot_z=-math.pi / 2, parent=c)
        point_light(f"OpenL{i}", (x, -1.6, top + 0.4), "ffc46b", 25.0, 0.3, parent=root, spec=0.2)
    # four buildings waiting their turn
    waiting = [((2.6, 3.4), "green", "yellow", "pitched", 0.75), ((4.3, 3.6), "orange", "navy", "flat", 1.0),
               ((6.0, 3.3), "white", "red", "pitched", 0.95), ((3.5, 5.3), "teal", "orange", "pitched", 0.7)]
    for i, ((x, y), body, roof, style, h) in enumerate(waiting):
        toy_house(f"HouseWait{i}", (x, y, top), body=body, roof=roof, style=style, h=h, rot_z=0.05 * (i - 1.5),
                  parent=root)
    guard_tower("GuardTower", (7.3, -1.55, top), parent=root)   # clear of the crane feet
    for i, p in enumerate(((-5.2, -1.6), (0.9, 3.0), (7.2, 1.6), (-1.0, 4.8))):
        lamp_post(f"Lamp{i}", (p[0], p[1], top), parent=root)
    for i, (p, col) in enumerate((((5.95, -0.7), "red"), ((6.3, -0.4), "blue"), ((6.6, 0.6), "yellow"))):
        toy_figure(f"Figure{i}", (p[0], p[1], top), col, parent=root)
    # a little tug in the water by the quay
    tug = group("Tug", (4.2, -4.3, 0.0), 0.15, root)
    rbox("TugHull", (2.2, 0.95, 0.5), (0, 0, 0.12), toy_mat("red"), r=0.2, parent=tug)
    rbox("TugDeck", (2.0, 0.85, 0.1), (0, 0, 0.42), toy_mat("white"), r=0.04, parent=tug)
    rbox("TugCab", (0.8, 0.65, 0.5), (0.2, 0, 0.72), toy_mat("white"), r=0.1, parent=tug)
    rbox("TugWin", (0.05, 0.45, 0.2), (-0.21, 0, 0.78), glow_mat("ffd27a", 6.0), r=0.02, parent=tug)
    rcyl("TugStack", 0.16, 0.45, (0.45, 0, 1.15), toy_mat("yellow"), r=0.05, parent=tug)
    fender = torus("TugFender", 1.1, 0.09, (0, 0, 0.3), toy_mat("rubber", 0.5, 0.2), parent=tug)
    fender.scale = (1.0, 0.46, 1.0)
    rope = toy_mat("rope", 0.45, 0.2)
    pts = [Vector((2.6, -2.38, top + 0.25)), Vector((2.9, -2.9, 0.75)), Vector((3.2, -3.55, 0.55))]
    for i in range(len(pts) - 1):
        rod(f"MoorRope{i}", pts[i], pts[i + 1], 0.035, rope, parent=root)
    return dict(cam=(17.0, -21.0, 17.5), target=(-0.6, 0.0, 3.5), lens=31.0, focus=(0.2, -0.6, 2.0))


# ---------------------------------------------------------------- world layout (see production/WORLD.md)
# One world: the stops sit in a clockwise arc around a bay that opens to the south (-y), in flight order.
LAND_TOP = 0.55            # land slab top, a step below the quay tiles (QUAY_TOP)
OVERVIEW = Vector((-44.0, -10.0, 0.0))    # 1 town centre on the west arm (placeholder until its batch)
GATE = Vector((-24.0, 15.0, 0.0))         # 2 inland, north-west of the bay
# PORT = (0, 0, 0)                        # 3 north shore, quay facing the bay (defined above, unchanged)
WORKSHOP = Vector((24.0, 15.0, 0.0))      # 4 inland, north-east of the bay
LIGHTHOUSE = Vector((33.0, -7.0, 0.0))    # 5 headland on the east shore (placeholder until its batch)
ARCHIVE = Vector((34.6, 1.2, 0.0))        # 5b the archive, north of the lighthouse, open front east
PIER = Vector((37.0, -28.0, 0.0))         # 6 east shore, the pier runs west into the bay
HILLS = [(-52.0, 25.0, 7.0, 5.5, 2.4), (50.0, 29.0, 8.0, 6.0, 2.8)]     # x, y, radius x, radius y, height
# filler keeps out of these circles (x, y, r): the stops and the signpost stretch of road
EXCLUDE = [(0.0, 3.0, 11.5), (-44.0, -10.0, 6.0), (-23.7, 16.1, 7.0), (24.0, 15.3, 6.5), (33.0, -7.0, 3.8),
           (34.6, 1.2, 4.2), (31.0, -28.0, 7.0), (40.5, -18.0, 6.5)]

# horseshoe land outline (counter-clockwise, seen from above); the notch at the port keeps water on both quay sides
# inner chain (bay shore, port notch, lighthouse headland, pier shore) stays fixed; the outer coast is a bumpy
# hand-placed chain rounded by Chaikin smoothing, kept far from the road so the seeded filler does not move.
LAND_INNER = [(-36, -2), (-12, 1), (-12, 6.8), (12, 6.8), (12, 1), (36, -2), (32, -4), (31, -10), (36, -12)]
LAND_OUTER = [(36, -12), (36, -36), (44, -38), (52, -37), (60, -35.5), (63, -30), (62.5, -20), (64, -10), (63, 0),
              (61.5, 10), (63.5, 20), (62, 32), (60, 40), (54, 44.5), (44, 45.5), (30, 44), (18, 46), (5, 45),
              (-8, 46.5), (-20, 44.5), (-32, 46), (-44, 45), (-54, 44), (-59, 40), (-61.5, 30), (-60.5, 18),
              (-62, 6), (-60.5, -6), (-62, -18), (-60, -28), (-56, -33), (-48, -34), (-40, -33), (-36, -31),
              (-36, -2)]


def chaikin(pts, n=2):
    """Corner-cutting smoothing of an open chain; the two end points stay put."""
    for _ in range(n):
        out = [pts[0]]
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            out += [(0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1), (0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1)]
        out.append(pts[-1])
        pts = out
    return pts


LAND = LAND_INNER[:-1] + chaikin(LAND_OUTER)[:-1]      # counter-clockwise, seen from above
ROAD = [(-44, -10), (-43, 3), (-32, 12), (-24, 15), (-14, 11.5), (0, 10), (14, 11.5), (24, 15), (34, 11),
        (40, 3), (36, -5), (40, -12), (41, -22), (37, -28)]


def slab_poly(name, pts, top, thick, mat, bevel=0.45, parent=None):
    """Toy ground slab: the 2D outline pts extruded down by thick, top face at z=top, rounded rim."""
    bm = bmesh.new()
    up = [bm.verts.new((x, y, 0.0)) for x, y in pts]
    dn = [bm.verts.new((x, y, -thick)) for x, y in pts]
    bm.faces.new(up)
    bm.faces.new(list(reversed(dn)))
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((up[i], dn[i], dn[j], up[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(name, bm, mat, (0, 0, top), (0, 0, 0), parent, bevel, seg=5, angle=30)


def toy_tree(name, loc, h=1.0, col="green", parent=None):
    """Round lollipop tree: short trunk + glossy ball canopy."""
    g = group(name, loc, 0.0, parent)
    rcyl(f"{name}_trunk", 0.11 * h, 0.6 * h, (0, 0, 0.3 * h), toy_mat("brown"), r=0.03, parent=g)
    sphere(f"{name}_top", 0.48 * h, (0, 0, 0.95 * h), toy_mat(col), parent=g)
    return g


def road(name, pts, z, w=1.5, col="grey", parent=None):
    """Flat paved ribbon along a polyline, with round discs at the joints."""
    m = toy_mat(col, 0.25, 0.5)
    for i in range(len(pts) - 1):
        a, b = Vector((*pts[i], 0)), Vector((*pts[i + 1], 0))
        d = b - a
        mid = (a + b) / 2
        rbox(f"{name}{i}", (d.length, w, 0.08), (mid.x, mid.y, z), m, r=0.015,
             rot=(0, 0, math.atan2(d.y, d.x)), parent=parent)
    for i, p in enumerate(pts[1:-1]):
        rcyl(f"{name}J{i}", w / 2, 0.08, (p[0], p[1], z), m, r=0.015, parent=parent, seg=24)


def grass_mat():
    """Matte-ish toy grass: soft sheen, big patches of slightly different greens (object coordinates)."""
    if "grass" in _MATS:
        return _MATS["grass"]
    m, nt, out = new_material("Grass")
    b = node(nt, "ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = 0.58
    b.inputs["Coat Weight"].default_value = 0.12
    b.inputs["Coat Roughness"].default_value = 0.3
    tc = node(nt, "ShaderNodeTexCoord")
    nz = node(nt, "ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 0.06
    nz.inputs["Detail"].default_value = 2.0
    link(nt, tc.outputs["Object"], nz.inputs["Vector"])
    ramp = node(nt, "ShaderNodeValToRGB")
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.35, srgb("2f6e47")
    el[1].position, el[1].color = 0.65, srgb("4f8c4a")
    link(nt, nz.outputs["Fac"], ramp.inputs["Fac"])
    link(nt, ramp.outputs["Color"], b.inputs["Base Color"])
    link(nt, b.outputs[0], out.inputs["Surface"])
    _MATS["grass"] = m
    return m


def offset_poly(pts, d):
    """Offset a counter-clockwise outline outward by d (mitred corners)."""
    n = len(pts)
    res = []
    for i in range(n):
        p0, p1, p2 = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[(i + 1) % n])
        e1, e2 = (p1 - p0).normalized(), (p2 - p1).normalized()
        n1, n2 = Vector((e1.y, -e1.x)), Vector((e2.y, -e2.x))
        m = (n1 + n2).normalized()
        res.append(tuple(p1 + m * (d / max(m.dot(n1), 0.3))))
    return res


def _seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + ab * t)).length


def in_land(p, margin=0.0):
    """Inside the LAND outline and at least margin away from its edge."""
    x, y = p
    inside = False
    n = len(LAND)
    for i in range(n):
        (x1, y1), (x2, y2) = LAND[i], LAND[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    if not inside:
        return False
    pv = Vector(p)
    return all(_seg_dist(pv, Vector(LAND[i]), Vector(LAND[(i + 1) % len(LAND)])) >= margin for i in range(len(LAND)))


def road_dist(p):
    pv = Vector(p)
    return min(_seg_dist(pv, Vector(ROAD[i]), Vector(ROAD[i + 1])) for i in range(len(ROAD) - 1))


def build_world():
    """Land (matte toy grass, two rounded hills, a sandy shore band), the road that links the stops in flight
    order with low hedges, and filler: denser near the road (houses with lit windows, tree clusters, lamp posts
    with warm pools), quiet in the far corners. Seeded, so every render places the same pieces."""
    rng = random.Random(7)
    root = group("World")
    top = LAND_TOP
    grass = grass_mat()
    slab_poly("Land", LAND, top, 1.4, grass, parent=root)
    slab_poly("Shore", offset_poly(LAND, 0.9), top - 0.2, 1.2, toy_mat("sand", 0.45, 0.15), bevel=0.35, parent=root)
    for i, (x, y, rx, ry, h) in enumerate(HILLS):
        sphere(f"Hill{i}", 1.0, (x, y, top - 0.15), grass, scale=(rx, ry, h), parent=root)
    road("Road", ROAD, top + 0.02, parent=root)
    blocked = [(x, y, r) for x, y, r in EXCLUDE] + [(x, y, max(rx, ry) + 0.5) for x, y, rx, ry, h in HILLS]

    def free(p, r, margin=1.6):
        return in_land(p, margin) and all((Vector(p) - Vector((x, y))).length > rr + r for x, y, rr in blocked)

    # walk the road: lamps, filler, hedges
    lamps = []
    samples = []      # (point, tangent) every 1 unit along the road
    for i in range(len(ROAD) - 1):
        a, b = Vector(ROAD[i]), Vector(ROAD[i + 1])
        tng = (b - a).normalized()
        for k in range(int((b - a).length)):
            samples.append((a + tng * k, tng))
    side = 1
    for k in range(0, len(samples), 6):
        s, tng = samples[k]
        nrm = Vector((-tng.y, tng.x))
        p = s + nrm * side * 1.2
        side = -side
        if free(p, 0.3, 0.8):
            lamp_post(f"WLamp{len(lamps)}", (p.x, p.y, top), parent=root)
            lamps.append(p)
    houses = [("cream", "red"), ("yellow", "blue"), ("white", "teal"), ("pink", "purple"), ("teal", "orange"),
              ("orange", "navy"), ("white", "red"), ("green", "yellow"), ("cream", "green")]
    tree_cols = ("green", "teal", "green", "yellow", "green", "orange")
    nh = nt = 0
    for k in range(1, len(samples), 2):
        s, tng = samples[k]
        nrm = Vector((-tng.y, tng.x))
        sd = rng.choice((-1, 1))
        p = s + nrm * sd * rng.uniform(3.4, 5.6)
        if not free(p, 1.0) or road_dist(p) < 2.8:
            continue
        if rng.random() < 0.45:
            body, roof = houses[nh % len(houses)]
            face = -nrm * sd           # front (-y) toward the road
            toy_house(f"WHouseR{nh}", (p.x, p.y, top), body=body, roof=roof, style=rng.choice(("pitched", "flat")),
                      w=1.1, d=1.0, h=rng.choice((0.8, 0.95, 1.1)),
                      rot_z=math.atan2(face.y, face.x) + math.pi / 2, parent=root)
            nh += 1
        else:
            for j in range(rng.choice((2, 3))):
                q = p + Vector((rng.uniform(-1.3, 1.3), rng.uniform(-1.3, 1.3)))
                if road_dist(q) > 2.4:
                    toy_tree(f"WTreeR{nt}", (q.x, q.y, top), h=rng.uniform(0.9, 1.4), col=rng.choice(tree_cols),
                             parent=root)
                    nt += 1
        blocked.append((p.x, p.y, 1.4))
    hedge = toy_mat("2a6b3e", 0.5, 0.2)
    nhg = 0
    for k in range(0, len(samples), 2):
        s, tng = samples[k]
        nrm = Vector((-tng.y, tng.x))
        for sd in (-1, 1):
            p = s + nrm * sd * 1.45
            if (k // 2 + (sd > 0)) % 3 == 0:         # gaps in the hedge rows
                continue
            if road_dist(p) < 1.3 or not in_land(p, 0.6) or any((p - q).length < 1.2 for q in lamps):
                continue
            if any((p - Vector((x, y))).length < r for x, y, r in EXCLUDE):
                continue
            for j, (dt, rr) in enumerate(((-0.5, 0.3), (0.0, 0.34), (0.5, 0.29))):   # a row of round bushes
                q = p + tng * dt
                sphere(f"Hedge{nhg}_{j}", rr, (q.x, q.y, top + rr * 0.6), hedge, scale=(1.0, 1.0, 0.85), parent=root)
            nhg += 1
    # a few quiet extras away from the road (far corners stay sparse)
    for i, (x, y) in enumerate(((-54, -6), (-40, 30), (-10, 30), (20, 30), (54, 20), (55, 0), (46, -32),
                                (-56, -28))):
        toy_tree(f"WTree{i}", (x, y, top), h=1.1, col=tree_cols[i % len(tree_cols)], parent=root)
    print(f"[world] lamps={len(lamps)} houses={nh} trees={nt} hedges={nhg}", flush=True)
    build_hamlets(root, blocked + [(x, y, 1.6) for x, y in ((p.x, p.y) for p in lamps)])
    return root


def _corridor_dist(p):
    """Distance from p to the nearest stop lookdev sight line (camera -> target, seen from above)."""
    pv = Vector(p)
    return min(_seg_dist(pv, Vector(a), Vector(b)) for a, b in STOP_SIGHTLINES)


# ground footprint of every approved stop camera (cam xy -> target xy): new filler stays out of these, so the
# approved stop stills keep their foreground (see WORLD.md)
STOP_SIGHTLINES = [((-16.2, 5.0), (-23.6, 15.9)), ((17.0, -21.0), (-0.6, 0.0)), ((31.6, 4.8), (24.2, 15.4)),
                   ((54.8, -13.9), (33.8, -2.9)), ((40.0, -45.5), (35.5, -22.0))]


def build_hamlets(root, blocked):
    """Extra filler for the empty green the flight passes over: small hamlets (a ring of toy houses with lit
    windows around a lamp, groups of round trees around them). Its own seed (random.Random(23)), placed after the
    road filler, so the road filler of random.Random(7) does not move; never inside a stop, on a hill, on the road
    or in a stop camera's sight line."""
    rng = random.Random(23)
    top = LAND_TOP
    houses = [("cream", "red"), ("yellow", "blue"), ("white", "teal"), ("pink", "purple"), ("teal", "orange"),
              ("orange", "navy"), ("white", "red"), ("green", "yellow"), ("cream", "green"), ("yellow", "red")]
    tree_cols = ("green", "teal", "green", "yellow", "green", "orange")
    placed = list(blocked)

    def free(p, r, margin=2.0):
        return (in_land(p, margin) and road_dist(p) > 2.6 + r and _corridor_dist(p) > 6.0 + r
                and all((Vector(p) - Vector((x, y))).length > rr + r for x, y, rr in placed))

    cands = [(x + rng.uniform(-2.5, 2.5), y + rng.uniform(-2.5, 2.5))
             for x in range(-58, 62, 9) for y in range(-32, 44, 9)]
    rng.shuffle(cands)
    nh = nt = nl = nc = 0
    for c in cands:
        if not free(c, 4.2, 3.0):
            continue
        cv = Vector(c)
        lamp_post(f"HLamp{nl}", (cv.x, cv.y, top), parent=root)
        nl += 1
        k = rng.choice((3, 4, 5))
        a0 = rng.uniform(0, 2 * math.pi)
        for j in range(k):
            a = a0 + 2 * math.pi * j / k + rng.uniform(-0.25, 0.25)
            p = cv + Vector((math.cos(a), math.sin(a))) * rng.uniform(1.9, 2.6)
            body, roof = houses[(nh * 3 + j) % len(houses)]
            # front (-y) faces the lamp in the middle
            toy_house(f"HHouse{nh}", (p.x, p.y, top), body=body, roof=roof, style=rng.choice(("pitched", "flat")),
                      w=1.05, d=0.95, h=rng.choice((0.8, 0.95, 1.1)), rot_z=a + math.pi / 2, parent=root)
            nh += 1
        placed.append((cv.x, cv.y, 3.4))
        for j in range(rng.choice((2, 3))):
            a = a0 + math.pi / k + 2 * math.pi * j / 3 + rng.uniform(-0.4, 0.4)
            g = cv + Vector((math.cos(a), math.sin(a))) * rng.uniform(4.4, 5.4)
            if not free(g, 0.8, 1.6):
                continue
            for i in range(rng.choice((3, 4, 5))):
                q = g + Vector((rng.uniform(-1.1, 1.1), rng.uniform(-1.1, 1.1)))
                toy_tree(f"HTree{nt}", (q.x, q.y, top), h=rng.uniform(0.9, 1.45), col=rng.choice(tree_cols),
                         parent=root)
                nt += 1
            placed.append((g.x, g.y, 1.6))
        nc += 1
    # loose groups of round trees in what is still empty
    for c in cands:
        if not free(c, 1.6, 1.8) or rng.random() < 0.35:
            continue
        for i in range(rng.choice((3, 4, 5, 6))):
            q = Vector(c) + Vector((rng.uniform(-1.4, 1.4), rng.uniform(-1.4, 1.4)))
            toy_tree(f"HTreeG{nt}", (q.x, q.y, top), h=rng.uniform(0.9, 1.5), col=rng.choice(tree_cols), parent=root)
            nt += 1
        placed.append((c[0], c[1], 2.0))
    # the hamlet lights only add warm glow: no shadow maps (keeps EEVEE's shadow buffer under its 2048 pages)
    for ob in root.children_recursive:
        if ob.type == "LIGHT" and ob.name.startswith(("HHouse", "HLamp")):
            ob.data.use_shadow = False
    print(f"[hamlets] hamlets={nc} houses={nh} lamps={nl} trees={nt}", flush=True)


def stop_frame(o, off, target, focus, lens):
    """Lookdev framing relative to a stop origin. fstop_k keeps the tilt-shift blur the same as the port still
    (blur on the image grows as the camera gets closer, so the f-stop scales with the focus distance)."""
    cam, tgt, foc = o + Vector(off), o + Vector(target), o + Vector(focus)
    return dict(cam=tuple(cam), target=tuple(tgt), lens=lens, focus=tuple(foc), fstop_k=30.6 / (foc - cam).length)


MAP_FRAME = dict(cam=(0.0, -78.0, 118.0), target=(0.0, 2.0, 0.0), lens=34.0, focus=(0.0, 2.0, 0.0), fstop_k=0.0)


# ---------------------------------------------------------------- stop 1: the town centre (and the hero shot)
# a lower 3/4 view (about 35 degrees down) from over the bay mouth, looking north: lighthouse near, port and workshop
# in the middle, the gate further back; the bay water fills the calm left third (lens shift moves the town right)
HERO = dict(cam=(20.0, -54.0, 38.0), target=(14.0, 0.0, 0.0), lens=27.0, shift_x=-0.14)


def build_overview(o=OVERVIEW):
    """A cosy toy town centre: a round square with a toy fountain, a ring of toy houses of mixed sizes with warm
    windows (a gap to the north for the road), lamp posts and round trees. Returns the hero framing: the whole
    harbor town from high up, the bay in the middle, a calm left third for the page title."""
    root = group("Town", o)
    top = LAND_TOP
    rcyl("TownSquare", 3.4, 0.2, (0, 0, top + 0.05), toy_mat("pave", 0.25, 0.5), r=0.06, parent=root, seg=56)
    torus("TownSquareRim", 3.4, 0.12, (0, 0, top + 0.13), toy_mat("kerb", 0.25, 0.6), parent=root, seg=64)
    t = top + 0.15
    # the fountain: round basin, glossy water, a column with a bowl, a few water drops
    rcyl("FtBasin", 1.1, 0.45, (0, 0, t + 0.22), toy_mat("teal"), r=0.1, parent=root, seg=40)
    rcyl("FtWater", 0.92, 0.06, (0, 0, t + 0.42), toy_mat("6ec8ff", 0.04, 1.0), r=0.0, parent=root, seg=40)
    rcyl("FtColumn", 0.16, 0.9, (0, 0, t + 0.85), toy_mat("white"), r=0.04, parent=root)
    rcyl("FtBowl", 0.48, 0.2, (0, 0, t + 1.3), toy_mat("teal"), r=0.05, radius2=0.2, parent=root, seg=32)
    sphere("FtTop", 0.14, (0, 0, t + 1.5), glow_mat("bfe8ff", 2.5), parent=root)
    for i in range(6):
        a = 2 * math.pi * i / 6
        sphere(f"FtDrop{i}", 0.06, (0.55 * math.cos(a), 0.55 * math.sin(a), t + 0.95), glow_mat("bfe8ff", 2.0),
               parent=root)
    point_light("FtL", (0, -0.8, t + 1.4), "ffc87a", 60.0, 0.4, parent=root, spec=0.2)
    for i, a in enumerate((math.radians(200), math.radians(340))):
        rbox(f"TownBench{i}", (0.9, 0.3, 0.12), (2.2 * math.cos(a), 2.2 * math.sin(a), t + 0.32),
             toy_mat("brown", 0.3, 0.5), r=0.04, rot=(0, 0, a + math.pi / 2), parent=root)
    # a ring of houses facing the square; the north (the road) stays open
    specs = [(0, "cream", "red", "pitched", 1.4, 1.2, 1.1), (38, "yellow", "blue", "flat", 1.2, 1.1, 0.9),
             (140, "pink", "purple", "pitched", 1.3, 1.1, 1.0), (178, "white", "teal", "flat", 1.6, 1.3, 1.6),
             (214, "orange", "navy", "pitched", 1.2, 1.0, 0.9), (250, "teal", "orange", "pitched", 1.4, 1.2, 1.25),
             (290, "cream", "green", "flat", 1.3, 1.1, 1.0), (325, "green", "yellow", "pitched", 1.2, 1.0, 1.15)]
    for i, (deg, body, roof, style, w, d, h) in enumerate(specs):
        a = math.radians(deg)
        x, y = 5.0 * math.cos(a), 5.0 * math.sin(a)
        toy_house(f"TownHouse{i}", (x, y, top), body=body, roof=roof, style=style, w=w, d=d, h=h,
                  rot_z=math.atan2(-y, -x) + math.pi / 2, parent=root, spill=16.0)
    for i, deg in enumerate((55, 125, 235, 305)):
        a = math.radians(deg)
        lamp_post(f"TownLamp{i}", (3.0 * math.cos(a), 3.0 * math.sin(a), t), parent=root)
    for i, (deg, col) in enumerate(((20, "green"), (160, "teal"), (270, "yellow"))):
        a = math.radians(deg)
        toy_tree(f"TownTree{i}", (6.6 * math.cos(a), 6.6 * math.sin(a), top), h=1.2, col=col, parent=root)
    cam, tgt = Vector(HERO["cam"]), Vector(HERO["target"])
    # image blur grows with lens^2 / distance^2: keep it at half the port still's tilt-shift so all stops read
    return dict(cam=HERO["cam"], target=HERO["target"], lens=HERO["lens"], shift_x=HERO["shift_x"],
                focus=HERO["target"], fstop_k=2.0 * 30.6 / (tgt - cam).length * (HERO["lens"] / 31.0) ** 2)


# ---------------------------------------------------------------- stop 2: the one-per-day gate
def build_gate(o=GATE):
    """Round plaza: a one-way turnstile gate where two peg figures arrive from both sides at the same moment;
    a booth with a warm light; behind it a slow conveyor belt with a few boxes (and a snail) feeding a store."""
    root = group("Gate", o)
    top = LAND_TOP
    rcyl("GatePlaza", 5.1, 0.2, (0.3, 1.1, top + 0.05), toy_mat("pave", 0.25, 0.5), r=0.06, parent=root, seg=64)
    torus("GatePlazaRim", 5.1, 0.13, (0.3, 1.1, top + 0.13), toy_mat("kerb", 0.25, 0.6), parent=root, seg=72)
    t = top + 0.15
    gy = -0.3                                   # the fence line; the single slot is at x = 0
    # arch over the slot + amber signal lamp on top
    for s in (-1, 1):
        rbox(f"GateArch{s}", (0.3, 0.3, 1.9), (s * 0.6, gy, t + 0.95), toy_mat("blue"), r=0.1, parent=root)
    rbox("GateBeam", (1.6, 0.36, 0.32), (0, gy, t + 2.0), toy_mat("red"), r=0.12, parent=root)
    sphere("GateSignal", 0.17, (0, gy, t + 2.3), glow_mat("ffb03a", 6.0), parent=root)
    point_light("GateSignalL", (0, gy - 0.4, t + 2.3), "ffb03a", 60.0, 0.15, parent=root, spec=0.1)
    # turnstile: post at the side of the slot, three arms, one arm across the way
    rcyl("TurnPost", 0.13, 0.85, (0.36, gy, t + 0.42), toy_mat("grey"), r=0.04, parent=root)
    sphere("TurnHub", 0.15, (0.36, gy, t + 0.86), toy_mat("yellow"), parent=root)
    for i, a in enumerate((math.pi, math.pi / 3, -math.pi / 3)):
        tip = (0.36 + 0.55 * math.cos(a), gy + 0.55 * math.sin(a), t + 0.8)
        rod(f"TurnArm{i}", (0.36, gy, t + 0.84), tip, 0.045, toy_mat("red"), parent=root)
        sphere(f"TurnArmEnd{i}", 0.07, tip, toy_mat("red"), parent=root)
    # fence on both sides of the slot, front rail closes the queue area so the lanes come from the sides
    fence_m, post_m = toy_mat("yellow"), toy_mat("white")
    for s in (-1, 1):
        rbox(f"GateFence{s}", (2.9, 0.12, 0.12), (s * 2.2, gy, t + 0.62), fence_m, r=0.05, parent=root)
        rbox(f"GateFenceLow{s}", (2.9, 0.1, 0.1), (s * 2.2, gy, t + 0.32), fence_m, r=0.04, parent=root)
        for k in range(4):
            rcyl(f"GatePost{s}{k}", 0.07, 0.75, (s * (0.85 + k * 0.9), gy, t + 0.37), post_m, r=0.03, parent=root)
    ry = -1.55
    rbox("QueueRail", (7.4, 0.11, 0.11), (0, ry, t + 0.55), fence_m, r=0.05, parent=root)
    for k in range(7):
        rcyl(f"QueuePost{k}", 0.07, 0.65, (-3.6 + k * 1.2, ry, t + 0.32), post_m, r=0.03, parent=root)
    # floor arrow on the exit side (one way): a bar + a wedge, plain paint
    paint = toy_mat("paint", 0.25, 0.6)
    rbox("ArrowBar", (0.26, 0.9, 0.03), (0, 0.75, t + 0.01), paint, r=0.01, parent=root)
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((-0.38, 0, 0), (0.38, 0, 0), (0, 0.5, 0), (-0.38, 0, 0.03), (0.38, 0, 0.03),
                                     (0, 0.5, 0.03))]
    for f in ((0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)):
        bm.faces.new([vs[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _obj("ArrowHead", bm, paint, (0, 1.2, t + 0.0), (0, 0, 0), root, 0.01)
    # the race: two big figures face to face at the single slot, both reaching for it; a red/amber glow ring
    for nm, x, col, rz in (("RaceA", -0.45, "red", 0.0), ("RaceB", 0.45, "blue", math.pi)):
        f = toy_figure(nm, (x, -0.92, t), col, h=0.5, parent=root)
        rod(f"{nm}_arm", (0.05, 0, 0.24), (0.2, 0, 0.33), 0.035, toy_mat(col), parent=f)
        sphere(f"{nm}_hand", 0.045, (0.2, 0, 0.33), toy_mat("cream"), parent=f)
        f.scale = (2.25, 2.25, 2.25)
        f.rotation_euler = (0, 0.22, rz)          # lean into the slot
    torus("SlotRing", 0.78, 0.055, (0, -0.85, t + 0.04), glow_mat("ff6a3a", 6.0), parent=root, seg=48)
    point_light("SlotRingL", (0, -0.95, t + 0.35), "ff7a40", 22.0, 0.2, parent=root, spec=0.1)
    # booth beside the exit, warm light inside
    bx, by = 2.4, 1.3
    rbox("BoothBody", (1.4, 1.2, 1.35), (bx, by, t + 0.675), toy_mat("teal"), r=0.12, parent=root)
    rbox("BoothRoof", (1.75, 1.55, 0.2), (bx, by, t + 1.45), toy_mat("red"), r=0.08, parent=root)
    rbox("BoothCap", (0.9, 0.8, 0.22), (bx, by, t + 1.65), toy_mat("red"), r=0.08, parent=root)
    win = glow_mat("ffc46b", 5.0)
    rbox("BoothWinF", (0.8, 0.05, 0.5), (bx, by - 0.61, t + 0.9), win, r=0.04, parent=root)
    rbox("BoothWinS", (0.05, 0.7, 0.5), (bx - 0.71, by, t + 0.9), win, r=0.04, parent=root)
    rbox("BoothSill", (1.0, 0.25, 0.08), (bx, by - 0.68, t + 0.62), toy_mat("white"), r=0.03, parent=root)
    point_light("BoothL", (bx - 0.2, by - 1.0, t + 0.9), "ffb45a", 40.0, 0.3, parent=root, spec=0.2)
    spot_light("BoothPool", (bx - 0.6, by - 0.9, t + 1.8), "ffbe6a", 80.0, parent=root)
    # slow conveyor behind the booth: belt along x feeding a store building; sparse boxes + a snail riding along
    cy, cz, L = 3.3, t + 0.75, 5.6
    cx = -0.6
    rbox("BeltBelt", (L, 0.8, 0.1), (cx, cy, cz), toy_mat("rubber", 0.45, 0.2), r=0.04, parent=root)
    for s in (-1, 1):
        rbox(f"BeltSide{s}", (L + 0.2, 0.12, 0.22), (cx, cy + s * 0.47, cz + 0.02), toy_mat("orange"), r=0.05,
             parent=root)
        rcyl(f"BeltRoller{s}", 0.13, 0.9, (cx + s * L / 2, cy, cz - 0.02), toy_mat("grey"), r=0.03,
             rot=(math.pi / 2, 0, 0), parent=root)
    for k in range(4):
        for s in (-1, 1):
            rbox(f"BeltLeg{k}{s}", (0.14, 0.14, 0.7), (cx - L / 2 + 0.3 + k * (L - 0.6) / 3, cy + s * 0.4, t + 0.35),
                 toy_mat("dark"), r=0.04, parent=root)
    for k, (x, col) in enumerate(((-2.9, "yellow"), (-1.5, "pink"), (0.6, "blue"), (1.5, "green"))):
        rbox(f"BeltBox{k}", (0.52, 0.52, 0.48), (x, cy, cz + 0.29), toy_mat(col), r=0.08, rot=(0, 0, 0.1 * k),
             parent=root)
    # the snail: a slow rider between the boxes
    sn = group("Snail", (-0.45, cy, cz + 0.05), 0.0, root)
    rcyl("SnailBody", 0.11, 0.6, (0, 0, 0.08), toy_mat("yellow"), r=0.05, rot=(0, math.pi / 2, 0), parent=sn)
    sphere("SnailShell", 0.22, (-0.05, 0, 0.28), toy_mat("purple"), scale=(0.75, 0.6, 1.0), parent=sn)
    torus("SnailSpiral", 0.11, 0.035, (-0.05, -0.13, 0.28), toy_mat("pink"), rot=(math.pi / 2, 0, 0), parent=sn)
    for s in (-1, 1):
        rod(f"SnailStalk{s}", (0.25, s * 0.04, 0.14), (0.33, s * 0.08, 0.36), 0.018, toy_mat("yellow"), parent=sn)
        sphere(f"SnailEye{s}", 0.035, (0.33, s * 0.08, 0.38), toy_mat("rubber"), parent=sn)
    # store building at the end of the belt; the belt runs into its dark opening
    rbox("StoreBody", (1.6, 1.6, 1.7), (cx + L / 2 + 0.75, cy, t + 0.85), toy_mat("purple"), r=0.14, parent=root)
    rbox("StoreMouth", (0.06, 0.9, 0.55), (cx + L / 2 - 0.06, cy, cz + 0.25), toy_mat("rubber", 0.5, 0.2), r=0.03,
         parent=root)
    rbox("StoreRoof", (1.9, 1.9, 0.2), (cx + L / 2 + 0.75, cy, t + 1.8), toy_mat("yellow"), r=0.08, parent=root)
    rbox("StoreWin", (0.05, 0.5, 0.3), (cx + L / 2 - 0.06, cy, t + 1.35), glow_mat("ffc46b", 4.0), r=0.03,
         parent=root)
    spot_light("BeltPool", (cx, cy - 0.6, t + 2.6), "ffc070", 110.0, size_deg=90, parent=root)
    lamp_post("GateLamp0", (-4.2, 1.6, t), energy=60.0, parent=root)
    lamp_post("GateLamp1", (3.6, -1.9, t), energy=60.0, parent=root)
    return stop_frame(o, (7.8, -10.0, 8.0), (0.4, 0.9, top + 0.8), (0.0, -0.8, top + 0.7), 32.0)


# ---------------------------------------------------------------- stop 4: the workshop
def toy_gear(name, loc, R, col, h=0.16, teeth=8, rot=(0, 0, 0), parent=None):
    """Chunky toy gear lying in its local XY plane: hub disc + square teeth + a dark axle hole."""
    g = group(name, loc, 0.0, parent)
    g.rotation_euler = rot
    m = toy_mat(col)
    rcyl(f"{name}_hub", R, h, (0, 0, h / 2), m, r=0.03, parent=g, seg=32)
    for i in range(teeth):
        a = 2 * math.pi * i / teeth
        rbox(f"{name}_t{i}", (0.34 * R, 0.36 * R, h), (math.cos(a) * R * 1.05, math.sin(a) * R * 1.05, h / 2), m,
             r=0.02, rot=(0, 0, a), parent=g)
    rcyl(f"{name}_hole", R * 0.28, h + 0.02, (0, 0, h / 2), toy_mat("rubber", 0.5, 0.2), r=0.01, parent=g)
    return g


def toy_robot(name, loc, col, accent, hands, parent=None, rot_z=0.0):
    """Chunky toy robot facing -y: tread base, box body, box head, two round glowing eye dots, antenna,
    and two rod arms that end at the given local hand points."""
    g = group(name, loc, rot_z, parent)
    rbox(f"{name}_tread", (0.8, 0.62, 0.24), (0, 0, 0.12), toy_mat("dark"), r=0.1, parent=g)
    rbox(f"{name}_body", (0.7, 0.55, 0.68), (0, 0, 0.6), toy_mat(col), r=0.14, parent=g)
    rbox(f"{name}_chest", (0.34, 0.05, 0.22), (0, -0.28, 0.66), toy_mat(accent), r=0.04, parent=g)
    rcyl(f"{name}_neck", 0.11, 0.14, (0, 0, 0.99), toy_mat("grey"), r=0.03, parent=g)
    rbox(f"{name}_head", (0.62, 0.5, 0.46), (0, 0, 1.28), toy_mat(col), r=0.14, parent=g)
    for s in (-1, 1):
        sphere(f"{name}_eye{s}", 0.075, (s * 0.14, -0.25, 1.3), glow_mat("9ff0ff", 4.0), parent=g)
        sphere(f"{name}_ear{s}", 0.1, (s * 0.33, 0, 1.28), toy_mat(accent), parent=g)
    rod(f"{name}_ant", (0, 0, 1.5), (0.05, 0, 1.78), 0.025, toy_mat("grey"), parent=g)
    sphere(f"{name}_antball", 0.07, (0.05, 0, 1.82), glow_mat(PAL[accent], 4.0), parent=g)
    for s, hand in zip((-1, 1), hands):
        sh = (s * 0.42, -0.05, 0.82)
        sphere(f"{name}_shoulder{s}", 0.12, sh, toy_mat(accent), parent=g)
        rod(f"{name}_arm{s}", sh, hand, 0.07, toy_mat(col), parent=g)
        sphere(f"{name}_hand{s}", 0.1, hand, toy_mat(accent), parent=g)
    return g


def build_workshop(o=WORKSHOP):
    """Open-front toy workshop: robot A builds a gear at a workbench, the gear rides a short track to robot B at an
    inspection desk (magnifying glass + desk lamp); a shelf of finished parts with a small green light."""
    root = group("Workshop", o)
    top = LAND_TOP
    W, D, H = 8.0, 5.0, 2.4
    rbox("WsFloor", (W, D, 0.25), (0, 0.3, top + 0.125), toy_mat("cream", 0.22, 0.6), r=0.08, parent=root)
    t = top + 0.25
    wall, trim = toy_mat("blue"), toy_mat("yellow")
    by = 0.3 + D / 2 - 0.2              # back wall centre line
    rbox("WsBack", (W, 0.4, H), (0, by, t + H / 2), wall, r=0.12, parent=root)
    rbox("WsLeft", (0.4, D, H), (-W / 2 + 0.2, 0.3, t + H / 2), wall, r=0.12, parent=root)
    rbox("WsBackCap", (W + 0.2, 0.6, 0.22), (0, by, t + H + 0.1), trim, r=0.08, parent=root)
    rbox("WsLeftCap", (0.6, D + 0.2, 0.22), (-W / 2 + 0.2, 0.3, t + H + 0.1), trim, r=0.08, parent=root)
    rbox("WsPost", (0.4, 0.4, H), (W / 2 - 0.2, by, t + H / 2), trim, r=0.12, parent=root)
    # lean-to awning over the back strip only, so the high camera still sees in
    rbox("WsAwning", (W + 0.3, 1.5, 0.22), (0, by - 0.6, t + H + 0.35), toy_mat("red"), r=0.1,
         rot=(math.radians(-8), 0, 0), parent=root)
    for i, x in enumerate((-2.4, 0.0, 2.4)):     # round windows in the back wall, glowing warm
        rcyl(f"WsWin{i}", 0.32, 0.06, (x, by - 0.21, t + 1.7), glow_mat("ffc46b", 4.0), r=0.02,
             rot=(math.pi / 2, 0, 0), parent=root)
        torus(f"WsWinRim{i}", 0.34, 0.06, (x, by - 0.23, t + 1.7), trim, rot=(math.pi / 2, 0, 0), parent=root)
    for i, x in enumerate((-2.0, 2.1)):           # hanging work lamps under the awning
        rod(f"WsLampCord{i}", (x, 1.3, t + H + 0.2), (x, 1.3, t + 1.95), 0.02, toy_mat("dark"), parent=root)
        rcyl(f"WsLampShade{i}", 0.3, 0.22, (x, 1.3, t + 1.88), toy_mat("orange"), r=0.03, radius2=0.12, parent=root)
        sphere(f"WsLampBulb{i}", 0.12, (x, 1.3, t + 1.74), glow_mat("ffd08a", 8.0), parent=root)
        spot_light(f"WsLampPool{i}", (x, 1.0, t + 1.7), "ffc27a", 380.0, size_deg=100, parent=root)
    point_light("WsFill", (0.0, -2.2, t + 2.2), "ffb45a", 160.0, 0.6, parent=root, spec=0.2)
    bz = t + 0.85                                 # bench / track / desk top height
    by_ = -0.35
    # robot A's workbench (wood) with a gear being built and a little hammer, sparks
    rbox("BenchTop", (1.9, 1.0, 0.14), (-2.2, by_, bz - 0.07), toy_mat("brown", 0.3, 0.5), r=0.05, parent=root)
    for sx in (-1, 1):
        for sy in (-1, 1):
            rbox(f"BenchLeg{sx}{sy}", (0.14, 0.14, 0.78), (-2.2 + sx * 0.8, by_ + sy * 0.38, t + 0.39),
                 toy_mat("dark"), r=0.04, parent=root)
    toy_gear("GearA", (-2.35, by_ - 0.05, bz), 0.32, "yellow", parent=root)
    rbox("BenchBlock", (0.3, 0.3, 0.26), (-2.95, by_ + 0.2, bz + 0.13), toy_mat("green"), r=0.06, parent=root)
    toy_robot("RobotA", (-2.2, 0.75, t), "orange", "teal",
              hands=((-0.35, -0.78, 0.98), (0.28, -0.82, 1.25)), parent=root)
    # hammer in robot A's right hand, raised over the gear
    hx, hy, hz = -2.2 + 0.28, 0.75 - 0.82, t + 1.25
    rod("HammerGrip", (hx, hy, hz - 0.1), (hx - 0.12, hy - 0.25, hz + 0.25), 0.04, toy_mat("brown"), parent=root)
    rbox("HammerHead", (0.34, 0.16, 0.16), (hx - 0.13, hy - 0.27, hz + 0.3), toy_mat("red"), r=0.05, parent=root)
    for i, (dx, dy, dz) in enumerate(((0.15, -0.3, 0.25), (-0.3, -0.25, 0.3), (0.0, -0.45, 0.4))):
        sphere(f"Spark{i}", 0.04, (-2.35 + dx, by_ + dy, bz + dz), glow_mat("ffe08a", 10.0), parent=root)
    point_light("SparkL", (-2.35, by_ - 0.3, bz + 0.4), "ffd27a", 25.0, 0.1, parent=root, spec=0.1)
    # short track from the bench to the desk; a finished gear rides it; chevrons point the way
    rbox("TrackBed", (2.4, 0.56, 0.12), (0.0, by_, bz - 0.06), toy_mat("dark"), r=0.04, parent=root)
    for s in (-1, 1):
        rbox(f"TrackLip{s}", (2.4, 0.08, 0.12), (0.0, by_ + s * 0.27, bz + 0.03), toy_mat("yellow"), r=0.03,
             parent=root)
        rbox(f"TrackLeg{s}", (0.14, 0.4, 0.78), (s * 0.9, by_, t + 0.39), toy_mat("dark"), r=0.04, parent=root)
    toy_gear("GearT", (0.15, by_, bz), 0.24, "yellow", parent=root)
    paint = toy_mat("paint", 0.25, 0.6)
    for k, x in enumerate((-0.75, 0.75)):
        for s in (-1, 1):
            rbox(f"Chevron{k}{s}", (0.2, 0.05, 0.02), (x, by_ + s * 0.06, bz + 0.005), paint, r=0.01,
                 rot=(0, 0, -s * 0.7), parent=root)
    # robot B's inspection desk with the magnifying glass and a desk lamp
    rbox("DeskTop", (1.9, 1.0, 0.14), (2.2, by_, bz - 0.07), toy_mat("white"), r=0.05, parent=root)
    rbox("DeskBody", (1.7, 0.85, 0.7), (2.2, by_ + 0.02, t + 0.4), toy_mat("teal"), r=0.08, parent=root)
    toy_gear("GearB", (2.0, by_ - 0.05, bz), 0.3, "yellow", parent=root)
    toy_robot("RobotB", (2.2, 0.75, t), "teal", "orange",
              hands=((-0.42, -0.7, 1.1), (0.4, -0.75, 0.95)), parent=root)
    mg = Vector((2.0, by_ - 0.1, bz + 0.5))      # magnifying glass over gear B, tilted toward the robot
    torus("MagRim", 0.24, 0.045, mg, toy_mat("red"), rot=(math.radians(55), 0, 0), parent=root)
    rcyl("MagLens", 0.22, 0.03, mg, toy_mat("b8e6ff", 0.02, 1.0), r=0.0, rot=(math.radians(55), 0, 0), parent=root)
    rod("MagGrip", (2.2 - 0.42, 0.75 - 0.7, t + 1.1), (mg.x - 0.05, mg.y + 0.22, mg.z + 0.16), 0.045,
        toy_mat("brown"), parent=root)
    lb = Vector((2.95, by_ + 0.25, bz))
    rcyl("DLampBase", 0.17, 0.08, (lb.x, lb.y, lb.z + 0.04), toy_mat("purple"), r=0.03, parent=root)
    elbow = lb + Vector((0.0, 0.05, 0.6))
    head = Vector((2.55, by_ - 0.1, bz + 0.72))
    rod("DLampArm0", lb + Vector((0, 0, 0.08)), elbow, 0.035, toy_mat("purple"), parent=root)
    rod("DLampArm1", elbow, head, 0.035, toy_mat("purple"), parent=root)
    sphere("DLampJoint", 0.06, elbow, toy_mat("yellow"), parent=root)
    rcyl("DLampShade", 0.2, 0.22, head, toy_mat("purple"), r=0.03, radius2=0.08, rot=(0, math.radians(30), 0),
         parent=root)
    sphere("DLampBulb", 0.08, head - Vector((0, 0, 0.1)), glow_mat("ffe2a8", 8.0), parent=root)
    spot_light("DLampPool", head - Vector((0, 0, 0.12)), "ffd59a", 120.0, size_deg=70, parent=root)
    # the "checked" light at the desk's front-left corner: off (dark green bulb) until the film's story turns it on
    rcyl("DeskOkBase", 0.09, 0.05, (1.42, by_ - 0.36, bz + 0.025), toy_mat("dark"), r=0.02, parent=root)
    sphere("DeskOk", 0.08, (1.42, by_ - 0.36, bz + 0.1), glow_mat("5dff8a", 0.0), parent=root)
    point_light("DeskOkL", (1.42, by_ - 0.6, bz + 0.25), "5dff8a", 0.0, 0.1, parent=root, spec=0.1)
    # shelf of finished parts at the back right, with a small green light
    sx_, sy_ = 2.6, by - 0.55
    for s in (-1, 1):
        rbox(f"ShelfSide{s}", (0.12, 0.5, 1.6), (sx_ + s * 0.75, sy_, t + 0.8), toy_mat("brown", 0.3, 0.5), r=0.04,
             parent=root)
    for k, z in enumerate((0.45, 0.95, 1.45)):
        rbox(f"ShelfBoard{k}", (1.6, 0.5, 0.08), (sx_, sy_, t + z), toy_mat("brown", 0.3, 0.5), r=0.03, parent=root)
    for k, (x, z, col) in enumerate(((-0.4, 0.49, "yellow"), (0.15, 0.49, "yellow"), (-0.3, 0.99, "yellow"),
                                     (0.35, 0.99, "green"))):
        toy_gear(f"ShelfGear{k}", (sx_ + x, sy_, t + z), 0.17, col, h=0.1, rot=(math.radians(70), 0, 0),
                 parent=root)
    for k, x in enumerate((-0.45, 0.0)):
        rbox(f"ShelfBlock{k}", (0.28, 0.28, 0.26), (sx_ + x, sy_, t + 1.62), toy_mat(("green", "blue")[k]), r=0.06,
             parent=root)
    sphere("ShelfOk", 0.1, (sx_ + 0.48, sy_ - 0.05, t + 1.6), glow_mat("5dff8a", 8.0), parent=root)
    point_light("ShelfOkL", (sx_ + 0.48, sy_ - 0.35, t + 1.6), "5dff8a", 18.0, 0.1, parent=root, spec=0.1)
    # a crate of raw blocks by robot A, a toolboard on the left wall
    rbox("Crate", (0.8, 0.6, 0.5), (-3.1, 1.6, t + 0.25), toy_mat("brown", 0.3, 0.5), r=0.06, parent=root)
    for k, (dx, col) in enumerate(((-0.2, "red"), (0.15, "blue"), (0.0, "green"))):
        rbox(f"CrateBlock{k}", (0.24, 0.24, 0.22), (-3.1 + dx, 1.6 + 0.05 * k, t + 0.58 + 0.05 * (k == 2)),
             toy_mat(col), r=0.05, parent=root)
    lamp_post("WsLamp0", (-4.8, -2.4, t - 0.25), parent=root)
    lamp_post("WsLamp1", (4.7, -2.3, t - 0.25), parent=root)
    return stop_frame(o, (7.6, -10.2, 8.0), (0.2, 0.4, top + 1.0), (0.0, -0.4, top + 1.1), 32.0)


# ---------------------------------------------------------------- stop 5: the lighthouse and the archive
def beam_mat(L, col="ffe2a0", strength=2.0, alpha=0.11):
    """Soft light cone: emission mixed with transparency, fading to nothing toward the far (wide) end."""
    m, nt, out = new_material("Beam")
    tc = node(nt, "ShaderNodeTexCoord")
    sep = node(nt, "ShaderNodeSeparateXYZ")
    link(nt, tc.outputs["Object"], sep.inputs[0])
    mr = node(nt, "ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -L / 2     # local z: +L/2 = narrow end at the lamp, -L/2 = far end
    mr.inputs["From Max"].default_value = L / 2
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    link(nt, sep.outputs["Z"], mr.inputs["Value"])
    tr = node(nt, "ShaderNodeBsdfTransparent")
    em = node(nt, "ShaderNodeEmission")
    em.inputs["Color"].default_value = srgb(col)
    em.inputs["Strength"].default_value = strength
    mix = node(nt, "ShaderNodeMixShader")
    lw = node(nt, "ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    edge = math_node(nt, "SUBTRACT", 1.0, lw.outputs["Facing"])           # 1 facing the eye, 0 at the silhouette
    a = math_node(nt, "MULTIPLY", math_node(nt, "POWER", mr.outputs[0], 1.8), math_node(nt, "POWER", edge, 2.5))
    link(nt, math_node(nt, "MULTIPLY", a, alpha), mix.inputs[0])
    link(nt, tr.outputs[0], mix.inputs[1])
    link(nt, em.outputs[0], mix.inputs[2])
    link(nt, mix.outputs[0], out.inputs["Surface"])
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND"), ("use_backface_culling", False)):
        try:
            setattr(m, attr, val)
        except Exception:
            pass
    return m


def aim(ob, direction):
    ob.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    return ob


BEAM = {}      # the lighthouse beam objects (the film sweeps them)


def build_lighthouse(o=LIGHTHOUSE):
    """A chunky striped toy lighthouse on the east headland, its soft beam sweeping over the town (it watches);
    beside it an open-front archive of drawer cabinets, some drawers pulled out with glowing cards (it remembers)."""
    root = group("Lighthouse", o)
    top = LAND_TOP
    rcyl("LhPlinth", 1.75, 0.5, (0, 0, top + 0.25), toy_mat("kerb", 0.3, 0.5), r=0.12, parent=root)
    rcyl("LhPlinthCap", 1.5, 0.16, (0, 0, top + 0.56), toy_mat("white"), r=0.06, parent=root)
    z = top + 0.62
    nb, bh = 6, 1.0
    for i in range(nb):
        r0, r1 = 1.05 - 0.05 * i, 1.05 - 0.05 * (i + 1)
        rcyl(f"LhBand{i}", r0, bh, (0, 0, z + bh / 2), toy_mat(("red", "white")[i % 2]), r=0.02, radius2=r1,
             parent=root, seg=40)
        z += bh
    rbox("LhDoor", (0.12, 0.55, 0.8), (1.03, 0, top + 1.05), toy_mat("navy"), r=0.04, parent=root)
    for i, zz in enumerate((2.6, 4.4)):
        rbox(f"LhWin{i}", (0.1, 0.3, 0.36), (1.04 - 0.05 * (zz - 0.6), 0, top + zz), glow_mat("ffd27a", 4.0),
             r=0.04, parent=root)
    rcyl("LhGallery", 1.25, 0.2, (0, 0, z + 0.1), toy_mat("dark"), r=0.06, parent=root, seg=40)
    torus("LhRail", 1.15, 0.05, (0, 0, z + 0.62), toy_mat("red"), parent=root, seg=48)
    for i in range(10):
        a = 2 * math.pi * i / 10
        rcyl(f"LhRailPost{i}", 0.04, 0.42, (1.15 * math.cos(a), 1.15 * math.sin(a), z + 0.41), toy_mat("red"), r=0.0,
             parent=root, seg=10)
    lz = z + 0.2 + 0.5
    rcyl("LhLamp", 0.62, 0.95, (0, 0, lz), glow_mat("ffe7a6", 5.0), r=0.05, parent=root, seg=40)
    for i in range(6):
        a = 2 * math.pi * i / 6
        rcyl(f"LhMullion{i}", 0.05, 0.95, (0.64 * math.cos(a), 0.64 * math.sin(a), lz), toy_mat("dark"), r=0.0,
             parent=root, seg=10)
    rcyl("LhRoof", 0.9, 0.75, (0, 0, lz + 0.85), toy_mat("red"), r=0.06, radius2=0.18, parent=root, seg=40)
    sphere("LhKnob", 0.2, (0, 0, lz + 1.35), toy_mat("yellow"), parent=root)
    point_light("LhLampL", (0, 0, lz), "ffd98a", 250.0, 0.4, parent=root, spec=0.05)
    # the beam: a long soft cone toward the town (north-west), plus a narrow spot that lights the ground it sweeps
    d = Vector((-23.0, 15.0, -2.6)).normalized()
    L = 20.0
    beam = rcyl("LhBeam", 4.2, L, Vector((0, 0, lz)) + d * (L / 2 + 0.5), beam_mat(L), r=0.0, radius2=0.35,
                parent=root, seg=40)
    aim(beam, d)                   # local -z (wide end) points away from the lamp
    beam.visible_shadow = False
    sp = spot_light("LhBeamSpot", (0, 0, lz), "ffe2a0", 9000.0, size_deg=16, blend=1.0, radius=0.3, parent=root,
                    spec=0.05)
    aim(sp, d)
    BEAM.update(beam=beam, spot=sp, lz=lz, d=d, L=L)
    # path from the lighthouse door to the main road
    road("LhPath", [(1.5, 0.0), (4.2, 0.2)], top + 0.03, w=0.9, col="sand", parent=root)
    # the archive, open front toward the east (+x): built with the front at local -y, then turned
    arc = group("Archive", ARCHIVE - o, math.pi / 2, root)
    W, D, H = 4.4, 2.8, 2.0
    rbox("ArcFloor", (W, D, 0.22), (0, 0.2, top + 0.11), toy_mat("cream", 0.22, 0.6), r=0.08, parent=arc)
    t = top + 0.22
    wall, trim = toy_mat("purple"), toy_mat("yellow")
    by = 0.2 + D / 2 - 0.15
    rbox("ArcBack", (W, 0.3, H), (0, by, t + H / 2), wall, r=0.1, parent=arc)
    rbox("ArcSide", (0.3, D, H), (W / 2 - 0.15, 0.2, t + H / 2), wall, r=0.1, parent=arc)
    rbox("ArcBackCap", (W + 0.2, 0.5, 0.2), (0, by, t + H + 0.1), trim, r=0.08, parent=arc)
    rbox("ArcSideCap", (0.5, D + 0.2, 0.2), (W / 2 - 0.15, 0.2, t + H + 0.1), trim, r=0.08, parent=arc)
    rbox("ArcPost", (0.3, 0.3, H), (-W / 2 + 0.15, by, t + H / 2), trim, r=0.1, parent=arc)
    rbox("ArcAwning", (W + 0.3, 1.2, 0.2), (0, by - 0.45, t + H + 0.32), toy_mat("teal"), r=0.1,
         rot=(math.radians(-8), 0, 0), parent=arc)
    card = glow_mat("fff0c0", 3.0)
    cab_cols = ("teal", "orange", "blue")
    pulled = {(0, 1, 0), (1, 0, 1), (2, 1, 2)}     # (cabinet, column, row) drawers pulled out
    for c, cx in enumerate((-1.35, 0.0, 1.35)):
        cy = by - 0.45
        rbox(f"Cab{c}", (1.2, 0.6, 1.55), (cx, cy, t + 0.775), toy_mat(cab_cols[c]), r=0.08, parent=arc)
        for col in range(2):
            for row in range(3):
                x = cx - 0.28 + col * 0.56
                zz = t + 0.32 + row * 0.47
                out = 0.42 if (c, col, row) in pulled else 0.0
                fy = cy - 0.31 - out
                rbox(f"Drw{c}{col}{row}", (0.5, 0.06, 0.4), (x, fy, zz), toy_mat("white"), r=0.04, parent=arc)
                sphere(f"Knob{c}{col}{row}", 0.05, (x, fy - 0.05, zz), toy_mat("yellow"), parent=arc)
                if out:
                    for s in (-1, 1):
                        rbox(f"DrwSide{c}{col}{row}{s}", (0.04, out, 0.3), (x + s * 0.22, cy - 0.3 - out / 2, zz - 0.02),
                             toy_mat("white"), r=0.015, parent=arc)
                    rbox(f"DrwBot{c}{col}{row}", (0.44, out, 0.04), (x, cy - 0.3 - out / 2, zz - 0.16),
                         toy_mat("white"), r=0.015, parent=arc)
                    for k in range(3):
                        rbox(f"Card{c}{col}{row}{k}", (0.34, 0.03, 0.2 + 0.03 * (k % 2)),
                             (x, cy - 0.38 - k * 0.11, zz - 0.02), card, r=0.01, rot=(0.15 * (k - 1), 0, 0),
                             parent=arc)
                    point_light(f"DrwL{c}{col}{row}", (x, fy - 0.35, zz + 0.2), "ffe2a8", 6.0, 0.1, parent=arc,
                                spec=0.1)
    # a low reading table with a few loose cards in front of the cabinets
    rbox("ArcTable", (1.3, 0.7, 0.08), (0.2, -0.55, t + 0.62), toy_mat("brown", 0.3, 0.5), r=0.03, parent=arc)
    rbox("ArcTableBody", (1.1, 0.5, 0.56), (0.2, -0.55, t + 0.3), toy_mat("teal"), r=0.06, parent=arc)
    for k, (dx, rz) in enumerate(((-0.3, 0.2), (0.05, -0.15))):
        rbox(f"LooseCard{k}", (0.3, 0.22, 0.02), (0.2 + dx, -0.55, t + 0.67), card, r=0.008, rot=(0, 0, rz),
             parent=arc)
    # the story card (bigger, the film floats it into the story drawer)
    rbox("StoryCard", (0.46, 0.32, 0.025), (0.62, -0.55, t + 0.675), glow_mat("fff0c0", 3.0), r=0.01,
         rot=(0, 0, 0.35), parent=arc)
    # the story cabinet: one big drawer cabinet at the open front, on the lighthouse side (nearest the camera's
    # focus), drawers about twice the size of the back cabinets; its top-right drawer is built pulled out and pushed
    # in by its group (closed at rest; the film slides it out and back)
    bx, byc, bw, bd, bh = -1.3, -0.35, 1.4, 0.8, 1.4
    rbox("BigCab", (bw, bd, bh), (bx, byc, t + bh / 2), toy_mat("orange"), r=0.1, parent=arc)
    fy0 = byc - bd / 2 - 0.035
    for col in range(2):
        for row in range(2):
            x, zz = bx - 0.35 + col * 0.7, t + 0.4 + row * 0.62
            if (col, row) == (1, 1):
                o2 = 0.6
                dg = group("DrwAnim", (0, o2, 0), 0.0, arc)
                rbox("BigDrw", (0.62, 0.07, 0.52), (x, fy0 - o2, zz), toy_mat("white"), r=0.05, parent=dg)
                sphere("BigKnob", 0.075, (x, fy0 - o2 - 0.07, zz), toy_mat("yellow"), parent=dg)
                for s_ in (-1, 1):
                    rbox(f"BigDrwSide{s_}", (0.05, o2, 0.38), (x + s_ * 0.27, fy0 - o2 / 2, zz - 0.04), toy_mat("white"),
                         r=0.02, parent=dg)
                rbox("BigDrwBot", (0.56, o2, 0.05), (x, fy0 - o2 / 2, zz - 0.21), toy_mat("white"), r=0.02, parent=dg)
                point_light("BigDrwL", (x, fy0 - 0.9, zz + 0.3), "ffe2a8", 0.0, 0.15, parent=arc, spec=0.1)
                continue
            rbox(f"BigDrwF{col}{row}", (0.62, 0.07, 0.52), (x, fy0, zz), toy_mat("white"), r=0.05, parent=arc)
            sphere(f"BigKnobF{col}{row}", 0.075, (x, fy0 - 0.07, zz), toy_mat("yellow"), parent=arc)
    rod("ArcLampCord", (0.0, 0.2, t + H + 0.15), (0.0, 0.2, t + 1.75), 0.02, toy_mat("dark"), parent=arc)
    rcyl("ArcLampShade", 0.28, 0.2, (0.0, 0.2, t + 1.68), toy_mat("orange"), r=0.03, radius2=0.1, parent=arc)
    sphere("ArcLampBulb", 0.1, (0.0, 0.2, t + 1.56), glow_mat("ffd08a", 8.0), parent=arc)
    spot_light("ArcPool", (0.0, 0.0, t + 1.55), "ffc27a", 260.0, size_deg=110, parent=arc)
    point_light("ArcFill", (0.0, -1.6, t + 1.6), "ffb45a", 60.0, 0.5, parent=arc, spec=0.2)
    lamp_post("LhLamp0", (2.6, -2.2, top), parent=root)
    mid = Vector(((ARCHIVE.x - o.x) / 2, (ARCHIVE.y - o.y) / 2, 0))
    return stop_frame(o, tuple(mid + Vector((21.0, -11.0, 14.0))), tuple(mid + Vector((0, 0.0, top + 2.6))),
                      tuple(mid + Vector((0.8, -0.5, top + 1.5))), 30.0)


# ---------------------------------------------------------------- stop 6: the pier
SIGN_COLS = ("red", "blue", "yellow", "green", "orange", "teal")


def build_pier(o=PIER):
    """A road of six plain toy signposts (past jobs) leading down to a wooden toy pier that runs west into the
    bay; a small boat moored at the end, lamp posts on the pier."""
    root = group("Pier", o)
    top = LAND_TOP
    deck = top + 0.12
    x0, x1, wd = 1.0, -10.5, 2.0       # local x: land end -> sea end
    for i, s in enumerate((-1, 1)):
        rbox(f"PierBeam{i}", (x0 - x1, 0.22, 0.24), ((x0 + x1) / 2, s * 0.75, deck - 0.16), toy_mat("8a5a36", 0.35, 0.4),
             r=0.06, parent=root)
    n = int((x0 - x1) / 0.36)
    for k in range(n):
        x = x0 - 0.18 - k * 0.36
        rbox(f"Plank{k}", (0.31, wd, 0.1), (x, 0, deck - 0.02), toy_mat(("c98a55", "b5774a")[k % 2], 0.3, 0.5), r=0.03,
             parent=root)
    for k in range(6):
        x = x1 + 0.4 + k * 1.95
        for s in (-1, 1):
            rcyl(f"Pile{k}{s}", 0.15, deck + 0.4, (x, s * 0.85, (deck - 0.4) / 2 - 0.1), toy_mat("7a4a2c", 0.4, 0.3),
                 r=0.04, parent=root)
            sphere(f"PileCap{k}{s}", 0.15, (x, s * 0.85, deck + 0.02), toy_mat("7a4a2c", 0.4, 0.3), parent=root)
    for i, (x, s) in enumerate(((x1 + 0.6, -1), (x1 + 0.6, 1), (-4.5, -1))):
        bollard(f"PierBollard{i}", (x, s * 0.75, deck + 0.03), parent=root, rope=i == 0)
    lamp_post("PierLamp0", (-3.0, 0.82, deck + 0.03), parent=root)
    lamp_post("PierLamp1", (-8.2, -0.82, deck + 0.03), parent=root)
    # the moored boat
    bt = group("Boat", (x1 + 1.6, -2.05, 0.0), 0.0, root)
    rbox("BoatHull", (3.2, 1.3, 0.62), (0, 0, 0.18), toy_mat("blue"), r=0.24, parent=bt)
    rbox("BoatStripe", (3.24, 1.34, 0.1), (0, 0, 0.38), toy_mat("white"), r=0.04, parent=bt)
    rbox("BoatDeck", (2.9, 1.1, 0.1), (0, 0, 0.5), toy_mat("cream"), r=0.04, parent=bt)
    rbox("BoatCab", (1.1, 0.85, 0.6), (0.35, 0, 0.85), toy_mat("white"), r=0.12, parent=bt)
    rbox("BoatCabRoof", (1.3, 1.0, 0.12), (0.35, 0, 1.2), toy_mat("red"), r=0.05, parent=bt)
    rbox("BoatWin", (0.05, 0.6, 0.24), (-0.21, 0, 0.92), glow_mat("ffd27a", 5.0), r=0.02, parent=bt)
    rbox("BoatWinS", (0.6, 0.05, 0.22), (0.35, 0.43, 0.92), glow_mat("ffd27a", 5.0), r=0.02, parent=bt)
    rod("BoatMast", (0.9, 0, 1.2), (0.9, 0, 2.2), 0.04, toy_mat("white"), parent=bt)
    sphere("BoatMastLight", 0.08, (0.9, 0, 2.25), glow_mat("ffd27a", 5.0), parent=bt)
    fender = torus("BoatFender", 1.55, 0.08, (0, 0, 0.3), toy_mat("rubber", 0.5, 0.2), parent=bt)
    fender.scale = (1.0, 0.45, 1.0)
    point_light("BoatL", (-0.9, 0, 1.0), "ffc27a", 30.0, 0.3, parent=bt, spec=0.1)
    rope = toy_mat("rope", 0.45, 0.2)
    rod("BoatRope0", (x1 + 0.6, -0.75, deck + 0.2), (x1 + 0.9, -1.4, 0.55), 0.035, rope, parent=root)
    # six plain signposts along the last stretch of road, alternating sides, boards pointing toward the pier
    pts = [Vector(p) for p in ROAD[-3:]]
    segs = [(pts[0], pts[1]), (pts[1], pts[2])]
    total = sum((b - a).length for a, b in segs)
    for i in range(6):
        dist = 4.0 + i * (total - 5.5) / 5
        for a, b in segs:
            if dist <= (b - a).length:
                break
            dist -= (b - a).length
        tng = (b - a).normalized()
        nrm = Vector((-tng.y, tng.x))
        sd = 1 if i % 2 == 0 else -1
        p = a + tng * dist + nrm * sd * 1.35 - Vector((o.x, o.y))
        sg = group(f"Sign{i}", (p.x, p.y, top), math.atan2(tng.y, tng.x), root)
        rcyl(f"SignBase{i}", 0.2, 0.14, (0, 0, 0.07), toy_mat("dark"), r=0.04, parent=sg)
        rcyl(f"SignPost{i}", 0.08, 1.7, (0, 0, 0.85), toy_mat("white"), r=0.02, parent=sg)
        sphere(f"SignTop{i}", 0.12, (0, 0, 1.75), toy_mat(SIGN_COLS[i]), parent=sg)
        col = SIGN_COLS[i]
        rbox(f"SignBoard{i}", (1.0, 0.12, 0.34), (0.38, 0, 1.38), toy_mat(col), r=0.06, parent=sg)
        if i % 2 == 0:
            rbox(f"SignBoardB{i}", (0.8, 0.12, 0.28), (0.3, 0, 0.98), toy_mat(SIGN_COLS[(i + 3) % 6]), r=0.05,
                 parent=sg)
    return stop_frame(o, (3.0, -17.5, 6.5), (-1.5, 6.0, top + 1.6), (-2.0, 0.5, top + 0.6), 28.0)


STOPS = {"overview": build_overview, "gate": build_gate, "port": build_port, "workshop": build_workshop, "lighthouse": build_lighthouse,
         "pier": build_pier}   # flight order: see WORLD.md


# ---------------------------------------------------------------- the flight (one continuous take, 24 fps)
# Stop windows (name, start s, end s): the camera settles on the stop's approved lookdev framing at the window start
# and drifts slowly (a small push-in + slide) until the window end; between windows a connector rises, flies over
# the town and dives into the next stop. encode.py cuts the take at these boundaries. Frame f shows t = (f-1)/24.
FILM_LENGTH = 45.0
FLIGHT_STOPS = [("overview", 0.0, 5.0), ("gate", 9.0, 13.5), ("port", 17.0, 21.5), ("workshop", 25.0, 29.5),
                ("lighthouse", 33.0, 37.5), ("pier", 41.0, 45.0)]
DRIFT = (0.07, 0.035)          # push-in (part of the camera-target distance) and slide (right) over one stop window
DRIFT_SIDE = {"lighthouse": -1.0}   # slide left here: sliding right turns the view left into the moon's glint on the bay
CONNECTOR_LENS = 26.0          # a little wider in flight
DAWN = (37.5, 41.0)            # night -> dawn blends over the connector into the pier, done at the pier stop
SHIFT_OFF = (5.0, 7.0)         # the hero lens shift eases back to 0 as the camera leaves the hero
BEAM_SWEEP = (0.6, 16.0)       # lighthouse beam: from its rest direction up to 0.6 rad clockwise (north, over the
                               # land, never toward the bay and the camera) and back, 16 s period


def film_frames():
    return int(round(FILM_LENGTH * FPS)) + 1


def smooth(e0, e1, x):
    u = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return u * u * (3 - 2 * u)


def cam_keys(frames):
    """CAM_KEYS from the stop framings: (t, pos, target, focus, lens). Two keys per stop window (approved framing,
    then the drifted one) and one high key per connector, half way between the two stops."""
    keys, stop_key = [], {}        # stop_key: key index -> (first, last) key of its stop window
    for name, t0, t1 in FLIGHT_STOPS:
        fr = frames[name]
        c, tg, fo = Vector(fr["cam"]), Vector(fr["target"]), Vector(fr["focus"])
        fwd = tg - c
        right = fwd.cross(Vector((0, 0, 1))).normalized()
        c1 = c + fwd * DRIFT[0] + right * fwd.length * DRIFT[1] * DRIFT_SIDE.get(name, 1.0)
        if keys:
            pe, te = keys[-1][1], keys[-1][2]
            mid = (pe + c) / 2 + Vector((0, 0, max(8.0, 0.3 * (c - pe).length)))
            tmid = (te + tg) / 2
            keys.append(((keys[-1][0] + t0) / 2, mid, tmid, tmid, CONNECTOR_LENS))
        a = len(keys)
        stop_key[a] = stop_key[a + 1] = (a, a + 1)
        keys.append((t0, c, tg, fo, float(fr["lens"])))
        keys.append((t1, c1, tg, fo, float(fr["lens"])))
    return keys, stop_key


def _hermite(keys, stop_key, t, j, scalar=False):
    """Time-scaled Hermite (Catmull-Rom tangents) through keys[*][j]. Inside a stop window both tangents are the
    drift velocity, so the drift is a straight slow line and nothing overshoots; elsewhere Catmull-Rom tangents."""
    n = len(keys)
    t = max(keys[0][0], min(keys[-1][0], t))
    i = 0
    while i < n - 2 and t > keys[i + 1][0]:
        i += 1

    def tangent(k):
        a, b = stop_key.get(k, (max(0, k - 1), min(n - 1, k + 1)))
        return (keys[b][j] - keys[a][j]) / (keys[b][0] - keys[a][0])

    t0, t1 = keys[i][0], keys[i + 1][0]
    h = t1 - t0
    u = (t - t0) / h
    p0, p1, m0, m1 = keys[i][j], keys[i + 1][j], tangent(i) * h, tangent(i + 1) * h
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1


def _fstop_k(frames, t):
    """Each stop's fstop_k inside its window, eased between windows."""
    for (n0, _, e0), (n1, s1, _) in zip(FLIGHT_STOPS, FLIGHT_STOPS[1:]):
        if t <= e0:
            return frames[n0].get("fstop_k", 1.0)
        if t < s1:
            u = smooth(e0, s1, t)
            return frames[n0].get("fstop_k", 1.0) * (1 - u) + frames[n1].get("fstop_k", 1.0) * u
    return frames[FLIGHT_STOPS[-1][0]].get("fstop_k", 1.0)


def cam_state(path, t):
    keys, stop_key, frames = path
    pos = _hermite(keys, stop_key, t, 1)
    tgt = _hermite(keys, stop_key, t, 2)
    foc = _hermite(keys, stop_key, t, 3)
    lens = _hermite(keys, stop_key, t, 4)
    shift = frames["overview"].get("shift_x", 0.0) * (1 - smooth(*SHIFT_OFF, t))
    return pos, tgt, foc, lens, shift, _fstop_k(frames, t)


def _ramp_eval(stops, x):
    cols = [(p, srgb(c)) for p, c in stops]
    for (x0, c0), (x1, c1) in zip(cols, cols[1:]):
        if x <= x1:
            u = (x - x0) / (x1 - x0) if x1 > x0 else 1.0
            return [c0[i] + (c1[i] - c0[i]) * u for i in range(4)]
    return list(cols[-1][1])


def _mix(a, b, u):
    return [a[i] + (b[i] - a[i]) * u for i in range(len(a))]


def apply_light(scene, k):
    """Blend the night (k=0) and dawn (k=1) light variants: sky ramp + strength, sun, rim, water, exposure, lamps."""
    n, d = LIGHTS["night"], LIGHTS["dawn"]
    lerp = lambda a, b: a + (b - a) * k
    el = SKY["ramp"].color_ramp.elements
    pos = sorted({p for p, _ in n["sky"]} | {p for p, _ in d["sky"]})
    while len(el) < len(pos):
        el.new(0.5)
    for e, x in zip(el, pos):
        e.position = x
    for e, x in zip(el, pos):
        e.color = _mix(_ramp_eval(n["sky"], x), _ramp_eval(d["sky"], x), k)
    SKY["bg"].inputs["Strength"].default_value = lerp(n["sky_k"], d["sky_k"])
    for ob, col, en, elev, azim in ((SKY["sun"], "sun", "sun_k", "elev", "azim"),
                                    (SKY["rim"], "rim", "rim_k", "rim_elev", "rim_azim")):
        ob.data.color = _mix(srgb(n[col]), srgb(d[col]), k)[:3]
        ob.data.energy = lerp(n[en], d[en])
        ob.rotation_euler = (math.radians(90 - lerp(n[elev], d[elev])), 0, math.radians(lerp(n[azim], d[azim])))
    wm = next(nd for nd in bpy.data.materials["Water"].node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
    wm.inputs["Base Color"].default_value = _mix(srgb(n["water"]), srgb(d["water"]), k)
    scene.view_settings.exposure = lerp(n["exposure"], d["exposure"])
    lk = lerp(n.get("lamp_k", 1.0), d.get("lamp_k", 1.0))
    for ob in LAMP_LIGHTS:
        ob.data.energy = ob["lamp_base"] * lk


LAMP_LIGHTS = []


def apply_beam(t):
    """Sweep the lighthouse beam slowly from its rest direction toward the north and back (t = 0 is the rest)."""
    if not BEAM:
        return
    a = -BEAM_SWEEP[0] * 0.5 * (1 - math.cos(2 * math.pi * t / BEAM_SWEEP[1]))
    d0 = BEAM["d"]
    d = Vector((d0.x * math.cos(a) - d0.y * math.sin(a), d0.x * math.sin(a) + d0.y * math.cos(a), d0.z))
    BEAM["beam"].location = Vector((0, 0, BEAM["lz"])) + d * (BEAM["L"] / 2 + 0.5)
    aim(BEAM["beam"], d)
    aim(BEAM["spot"], d)


def apply_film(scene, cam, path, t, fstop):
    pos, tgt, foc, lens, shift, k = cam_state(path, t)
    cam.location = pos
    cam.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()
    cd = cam.data
    cd.lens = lens
    cd.shift_x = shift
    f = fstop * k
    cd.dof.use_dof = f > 0
    if f > 0:
        cd.dof.aperture_fstop = f
        cd.dof.focus_distance = (foc - pos).length
    apply_beam(t)
    apply_light(scene, smooth(*DAWN, t))
    apply_story(t)


def report_path(scene, path):
    """Print the stop windows, the camera every 0.5 s, and the closest approach of the camera to any mesh box."""
    keys = path[0]
    n = film_frames()
    print(f"[film] length={FILM_LENGTH}s frames={n} keys={len(keys)}", flush=True)
    for name, t0, t1 in FLIGHT_STOPS:
        print(f"[window] {name} {t0:.1f}-{t1:.1f}s frames {int(round(t0 * FPS)) + 1}-{int(round(t1 * FPS)) + 1}",
              flush=True)
    boxes = []
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.name in ("Water",):
            continue
        cs = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        boxes.append((ob.name, Vector([min(c[i] for c in cs) for i in range(3)]),
                      Vector([max(c[i] for c in cs) for i in range(3)])))
    worst = (1e9, None, None)
    beam_min = 1e9
    for f in range(1, n + 1):
        t = (f - 1) / FPS
        pos = cam_state(path, t)[0]
        apply_beam(t)
        for name, lo, hi in boxes:
            dv = Vector([max(lo[i] - pos[i], 0.0, pos[i] - hi[i]) for i in range(3)])
            if name == "LhBeam":
                continue
            if dv.length < worst[0]:
                worst = (dv.length, name, f)
        if t * 2 == int(t * 2):
            p, tg, fo, lens, sh, k = cam_state(path, t)
            d = tg - p
            pitch = math.degrees(math.atan2(-d.z, math.hypot(d.x, d.y)))
            print(f"[cam] t={t:4.1f} pos=({p.x:6.1f},{p.y:6.1f},{p.z:5.1f}) pitch={pitch:4.1f} lens={lens:4.1f} "
                  f"shift={sh:+.2f} fk={k:.2f} dawn={smooth(*DAWN, t):.2f}", flush=True)
    print(f"[clear] closest mesh box {worst[0]:.2f} ({worst[1]} at frame {worst[2]})", flush=True)


# ---------------------------------------------------------------- story animation (film only)
# Inside each story stop window the story runs in three equal thirds (the page swaps its copy at the same thirds):
# phase 1 the situation, phase 2 the problem, phase 3 the fix and result. Before the window every object holds its
# start state, after it the end state (calm connectors, no pops). Driven per frame like the camera (apply_story);
# the lookdev stills never call it. Phases and frame ranges: WORLD.md "## Story animation".
STORY = {}


def _win(name):
    return next((a, b) for n, a, b in FLIGHT_STOPS if n == name)


def ph(t, name, k, a=0.0, b=1.0):
    """Eased 0..1 progress inside phase k (0, 1, 2) of a stop window, from part a to part b of that phase."""
    t0, t1 = _win(name)
    return smooth(a, b, (t - t0) / (t1 - t0) * 3 - k)


def own_bsdf(ob):
    """Give ob its own copy of its material (shared toy/glow materials stay untouched); returns its Principled."""
    m = ob.data.materials[0].copy()
    ob.data.materials[0] = m
    return next(nd for nd in m.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")


def pivot(name, parent, loc, kids):
    """An empty at loc (parent space) that takes kids over, keeping their world placement."""
    pv = group(name, loc, 0.0, parent)
    bpy.context.view_layer.update()
    for k in kids:
        mw = k.matrix_world.copy()
        k.parent = pv
        k.matrix_parent_inverse.identity()
        k.matrix_world = mw
    return pv


def hide_all(ob):
    for o in [ob] + list(ob.children_recursive):
        o.hide_render = True


def polyline(pts, s):
    """Point at arc-length part s (0..1) along a polyline of Vectors."""
    segs = [(a, b, (b - a).length) for a, b in zip(pts, pts[1:])]
    d = s * sum(L for _, _, L in segs)
    for a, b, L in segs:
        if d <= L or b is pts[-1]:
            return a.lerp(b, min(1.0, d / L) if L else 1.0)
        d -= L


def _col(a, b, u):
    return _mix(srgb(a), srgb(b), u)


def story_init(scene):
    """Collect the story objects, give animated ones their own materials, add the pivots."""
    O = bpy.data.objects
    STORY.clear()
    # gate: turnstile arms turn on a hub pivot; the slot ring and its light change colour
    t = LAND_TOP + 0.15
    hub = pivot("TurnPivot", O["Gate"], (0.36, -0.3, t + 0.84),
                [O[f"TurnArm{i}"] for i in range(3)] + [O[f"TurnArmEnd{i}"] for i in range(3)])
    STORY["gate"] = dict(A=O["RaceA"], B=O["RaceB"], hub=hub, ring=own_bsdf(O["SlotRing"]), ringL=O["SlotRingL"],
                         boxes=[(O[f"BeltBox{k}"], O[f"BeltBox{k}"].location.copy()) for k in range(4)],
                         snail=(O["Snail"], O["Snail"].location.copy()))
    # workshop: robot A's hammer arm and robot B's magnifier arm swing on shoulder pivots; one gear travels
    tw = LAND_TOP + 0.25
    ham = pivot("HammerPivot", O["RobotA"], (0.42, -0.05, 0.82),
                [O["RobotA_arm1"], O["RobotA_hand1"], O["HammerGrip"], O["HammerHead"]])
    mag = pivot("MagPivot", O["RobotB"], (-0.42, -0.05, 0.82),
                [O["RobotB_arm-1"], O["RobotB_hand-1"], O["MagRim"], O["MagLens"], O["MagGrip"]])
    hide_all(O["GearB"])          # the desk spot is the travelling gear's destination
    hide_all(O["ShelfGear1"])     # its shelf slot takes the finished gear
    bz = tw + 0.85
    STORY["workshop"] = dict(
        ham=ham, mag=mag, RB=O["RobotB"], gear=O["GearT"], sparks=[O[f"Spark{i}"] for i in range(3)],
        sparkL=O["SparkL"], ok=own_bsdf(O["DeskOk"]), okL=O["DeskOkL"],
        path2=[Vector((-0.95, -0.35, bz)), Vector((2.0, -0.35, bz))],
        path3=[Vector((2.0, -0.35, bz)), Vector((2.85, -0.6, bz)), Vector((3.3, -0.4, tw + 1.9)),
               Vector((3.05, 1.3, tw + 1.25)), Vector((2.85, 1.5, tw + 0.62)), Vector((2.85, 2.05, tw + 0.62))])
    # lighthouse archive: the drawer group slides, one loose card floats into it, the drawer front glows
    ta = LAND_TOP + 0.22
    card = O["StoryCard"]
    STORY["lighthouse"] = dict(
        drw=O["DrwAnim"], front=own_bsdf(O["BigDrw"]), frontL=O["BigDrwL"], card=card, cardm=own_bsdf(card),
        cardr0=card.rotation_euler.copy(),
        path=[card.location.copy(), Vector((0.3, -0.95, ta + 1.85)), Vector((-0.95, -1.085, ta + 1.85)),
              Vector((-0.95, -1.085, ta + 1.0))])
    # port: the gantry drives along x, the hoist (spreader + slings) rides up and down under the trolley; the three
    # story houses wait left of their containers (the approved lifted house is not used in the film)
    port, crane = O["Port"], O["Crane"]
    bzc = crane["bz"]
    O["Trolley"].location.y = 0.0
    hoist = pivot("Hoist", crane, (0, -4.2, 4.3),
                  [O["Spreader"], O["HouseLiftedL"]] + [O[f"Sling{a}{b}"] for a in (-1, 1) for b in (-1, 1)])
    hide_all(O["HouseLifted"])
    for sx in (-1, 1):
        O[f"Cable{sx}"].hide_render = True
    cables = [rcyl(f"HoistCable{sx}", 0.04, 1.0, (HOIST_DX + sx * 0.4, -0.1, 0.0), toy_mat("dark"), r=0.0, parent=crane, seg=12)
              for sx in (-1, 1)]
    houses = []
    for i in range(3):
        h = O[f"HouseIn{i}"]
        bpy.context.view_layer.update()
        mw = h.matrix_world.copy()
        h.parent = port
        h.matrix_parent_inverse.identity()
        h.matrix_world = mw
        houses.append((h, h.location.copy()))
    STORY["port"] = dict(
        crane=crane, crane0=crane.location.copy(), hoist=hoist, cables=cables, cable_top=bzc - 0.91, houses=houses,
        inL=[O[f"Open{i}_inL"] for i in range(3)], ok=[own_bsdf(O[f"Open{i}_ok"]) for i in range(3)],
        okL=[O[f"Open{i}_okL"] for i in range(3)], beacon=own_bsdf(O["GuardTower_beacon"]),
        beaconL=O["GuardTower_beaconL"], keys=_port_keys())
    # subtle life: tug + boat bob; a few lit windows in the hero frame flicker on during the overview window
    STORY["bob"] = [(O["Tug"], O["Tug"].location.copy(), O["Tug"].rotation_euler.copy(), 0.0),
                    (O["Boat"], O["Boat"].location.copy(), O["Boat"].rotation_euler.copy(), 1.7)]
    from bpy_extras.object_utils import world_to_camera_view
    bpy.context.view_layer.update()
    cands = []
    for ob in O:
        if ob.type == "EMPTY" and ob.name[:6] == "HHouse" and ob.name[6:].isdigit():
            pr = world_to_camera_view(scene, scene.camera, ob.matrix_world.translation)
            if 0.45 < pr.x < 0.9 and 0.25 < pr.y < 0.75:
                cands.append((pr.z, ob))
    houses = []
    for i, (_, ob) in enumerate(sorted(cands, key=lambda c: c[0])[:5]):
        wins = [own_bsdf(k) for k in ob.children if k.name.rsplit("_", 1)[-1] in ("win0", "win1", "win2")]
        sp = O.get(f"{ob.name}_spill")
        houses.append((0.9 + 0.65 * i, wins, sp, sp.data.energy if sp else 0.0))
    STORY["windows"] = houses
    print(f"[story] init: flicker houses={[h[1] and len(h[1]) for h in houses]}", flush=True)


PORT_Z = dict(high=3.95, grab=2.63, box=2.71, transit=3.25)   # spreader height (world): carry, on a waiting
# house (slings reach its roof), on a house inside a container, empty move (slings clear the container walls)


def _port_keys():
    """Crane keys (r = s after the port window start, crane x, spreader z) and the lifts (house, start, landing).
    Phase 1: drive over the first house, lower the hook. Lifts 0.7 s each: hoist, drive 1.2, lower into its
    container, rise, drive to the next house, lower. The third lands early in phase 3; then the crane drives home."""
    z = PORT_Z
    H, C = PORT_HOUSE_X, PORT_CONT_X
    k = [(0.0, -2.9, z["high"]), (0.1, -2.9, z["high"]), (0.8, H[0], z["high"]), (1.3, H[0], z["grab"])]
    lifts = []
    for i in range(3):
        s = 1.45 + 0.7 * i
        k += [(s, H[i], z["grab"]), (s + 0.17, H[i], z["high"]), (s + 0.34, C[i], z["high"]), (s + 0.51, C[i], z["box"])]
        lifts.append((i, s, s + 0.51))
        if i < 2:
            k += [(s + 0.57, C[i], z["transit"]), (s + 0.65, H[i + 1], z["transit"])]
    k += [(3.55, C[2], z["high"]), (4.4, -1.7 + HOIST_DX, z["high"])]     # home: crane centre back at -1.7
    return k, lifts


def _keyed(keys, r):
    """Eased value between consecutive (r, x, z) keys (each segment eases in and out)."""
    if r <= keys[0][0]:
        return keys[0][1:]
    for a, b in zip(keys, keys[1:]):
        if r <= b[0]:
            u = smooth(a[0], b[0], r)
            return tuple(a[j] + (b[j] - a[j]) * u for j in (1, 2))
    return keys[-1][1:]


def _belt_d(t):
    """Belt travel since the gate window start: a snail-pace crawl in phases 1-2, fast in phase 3, easing to a stop
    at the window end (held after)."""
    t0, t1 = _win("gate")
    p3 = t0 + (t1 - t0) * 2 / 3
    if t <= t0:
        return 0.0
    T = min(t, t1)
    n = 240
    dt = (T - t0) / n
    s = 0.0
    for i in range(n):
        x = t0 + (i + 0.5) * dt
        s += (0.1 * smooth(t0, t0 + 0.3, x) + 1.4 * smooth(p3, p3 + 0.3, x) - 1.5 * smooth(t1 - 0.3, t1, x)) * dt
    return s


def _flicker(t, ts):
    if t < ts:
        return 0.0
    d = t - ts
    return 1.0 if d >= 0.45 else (1.0, 0.15, 1.0, 0.35, 1.0)[min(4, int(d / 0.09))]


def apply_story(t):
    if not STORY:
        return
    # ---- gate
    g = STORY["gate"]
    walk = ph(t, "gate", 0, 0.05, 0.9)                  # 1: both walk to the slot from opposite sides
    bob = 0.035 * abs(math.sin(math.pi * 4 * walk))
    lean = 0.08 + 0.14 * ph(t, "gate", 0, 0.8, 1.0)
    through = ph(t, "gate", 2, 0.1, 0.85)               # 3: A passes the gate, B steps back
    turn = ph(t, "gate", 2, 0.0, 0.2)
    a_x = -2.5 + 2.05 * walk + 0.37 * smooth(0.0, 0.2, through)
    a_y = -0.92 + 2.52 * through
    a_bob = bob + 0.035 * abs(math.sin(math.pi * 5 * through))
    g["A"].location = (a_x, a_y, LAND_TOP + 0.15 + a_bob)
    g["A"].rotation_euler = (0, lean - 0.14 * turn, math.pi / 2 * turn)
    back = ph(t, "gate", 2, 0.05, 0.6)
    g["B"].location = (2.5 - 2.05 * walk + 0.9 * back, -0.92, LAND_TOP + 0.15 + bob + 0.03 * abs(math.sin(math.pi * 2 * back)))
    g["B"].rotation_euler = (0, lean * (1 - ph(t, "gate", 2, 0.0, 0.25)), math.pi)
    g["hub"].rotation_euler = (0, 0, -2 * math.pi / 3 * smooth(-0.75, 0.35, a_y))
    t2 = _win("gate")[0] + (_win("gate")[1] - _win("gate")[0]) / 3
    alarm = ph(t, "gate", 1, 0.0, 0.1) * (1 - ph(t, "gate", 2, 0.05, 0.3))     # 2: the ring pulses amber/red
    pulse = 0.5 - 0.5 * math.cos(2 * math.pi * max(0.0, t - t2) / 0.6)
    calm = ph(t, "gate", 2, 0.05, 0.4)                                          # 3: calm green
    c = _mix(_mix(srgb("ff6a3a"), _col("ffb03a", "ff2a1a", pulse), alarm), srgb("5dff8a"), calm)
    g["ring"].inputs["Emission Color"].default_value = c
    g["ring"].inputs["Base Color"].default_value = c
    g["ring"].inputs["Emission Strength"].default_value = (6.0 + alarm * (pulse * 7.0 - 1.0)) * (1 - calm) + 4.5 * calm
    g["ringL"].data.color = _mix(_mix(srgb("ff7a40"), _col("ffb03a", "ff2a1a", pulse), alarm), srgb("5dff8a"), calm)[:3]
    g["ringL"].data.energy = 22.0 * (1 + alarm * pulse * 1.5)
    d = _belt_d(t)
    for ob, p0 in g["boxes"]:
        x = p0.x + d
        if x > 2.9:                  # into the store, then a new box rides in at the left end
            x -= 6.3
        sc = smooth(-3.45, -3.05, x) if p0.x + d > 2.9 else 1.0
        ob.location = (x, p0.y, p0.z - 0.24 * (1 - sc))
        ob.scale = (sc, sc, sc)
    sn, p0 = g["snail"]
    sn.location = (p0.x + d, p0.y, p0.z)
    # ---- workshop
    w = STORY["workshop"]
    t0w = _win("workshop")[0]
    dtw = t - t0w                                         # 1: A hammers: 3 strikes (0.5 s each) in phase 1
    strike = 0.5 - 0.5 * math.cos(2 * math.pi * dtw / 0.5) if 0.0 < dtw < 1.5 else 0.0
    w["ham"].rotation_euler = (0.38 * strike, 0, 0)
    spark = max(0.0, (strike - 0.6) / 0.4)                # sparks only flash at the hits (hidden otherwise)
    for s in w["sparks"]:
        s.scale = (spark, spark, spark)
        s.hide_render = spark < 0.01
    w["sparkL"].data.energy = 25.0 * spark
    ride = ph(t, "workshop", 1, 0.0, 0.55)                # 2: the gear rides the track to B, B raises the glass
    look = ph(t, "workshop", 1, 0.3, 0.85) * (1 - ph(t, "workshop", 2, 0.0, 0.3))
    w["mag"].rotation_euler = (0.1 - 0.22 * ph(t, "workshop", 1, 0.3, 0.85) + 0.12 * ph(t, "workshop", 2, 0.0, 0.3), 0, 0)
    w["RB"].rotation_euler = (0, 0, -0.18 * look)
    shelf = ph(t, "workshop", 2, 0.2, 0.95)               # 3: the green light, the gear goes to the shelf
    gp = polyline(w["path3"], shelf) if shelf > 0 else polyline(w["path2"], ride)
    w["gear"].location = gp
    w["gear"].rotation_euler = (math.radians(25) * smooth(0.8, 1.0, shelf), 0, 2.0 * ride + 1.5 * shelf)
    ok = ph(t, "workshop", 2, 0.0, 0.25)
    w["ok"].inputs["Emission Strength"].default_value = 8.0 * ok
    w["okL"].data.energy = 18.0 * ok
    # ---- port
    pt = STORY["port"]
    r = t - _win("port")[0]
    keys, lifts = pt["keys"]
    cx, sz = _keyed(keys, r)
    pt["crane"].location.x = cx - HOIST_DX         # keys give the hook x; the crane centre is HOIST_DX to its right
    top = pt["crane0"].z
    pt["hoist"].location = (HOIST_DX, -0.1, sz - top)
    for cb in pt["cables"]:
        z0, z1 = sz - top + 0.1, pt["cable_top"]
        cb.location.z = (z0 + z1) / 2
        cb.scale = (1, 1, z1 - z0)
    green_t = _win("port")[0] + (_win("port")[1] - _win("port")[0]) * 2 / 3
    for (h, p_in), (i, s, land) in zip(pt["houses"], lifts):
        wait = Vector((PORT_HOUSE_X[i], p_in.y, top))
        if r < s:
            h.location = wait
        elif r < land:
            h.location = (cx, p_in.y, sz - PORT_Z["grab"] + top)
        else:
            h.location = p_in
        on = smooth(land, land + 0.12, r)
        pt["inL"][i].data.energy = 30.0 * on
        g = smooth(max(green_t - _win("port")[0] + 0.15, land + 0.15), max(green_t - _win("port")[0] + 0.4, land + 0.4), r)
        pt["ok"][i].inputs["Emission Strength"].default_value = 12.0 * g
        pt["okL"][i].data.energy = 25.0 * g
    busy = ph(t, "port", 1, 0.0, 0.1) * (1 - ph(t, "port", 2, 0.15, 0.4))     # the tower blinks while busy, then steady
    blink = 0.5 - 0.5 * math.cos(2 * math.pi * max(0.0, r - 1.5) / 0.5)
    pt["beacon"].inputs["Emission Strength"].default_value = 3.0 * (1 - 0.75 * busy * blink)
    pt["beaconL"].data.energy = 120.0 * (1 - 0.75 * busy * blink)
    # ---- lighthouse archive (the beam keeps its sweep: apply_beam)
    a = STORY["lighthouse"]
    out = ph(t, "lighthouse", 1, 0.0, 0.3) * (1 - ph(t, "lighthouse", 2, 0.05, 0.55))   # 2: drawer out, card in
    a["drw"].location = (0, 0.6 * (1 - out), 0)
    fl = ph(t, "lighthouse", 1, 0.3, 0.95)
    p = polyline(a["path"], fl) + Vector((0, 0.6 * (1 - out), 0)) * (fl >= 1.0)
    a["card"].location = p
    up = smooth(0.0, 0.25, fl)
    a["card"].rotation_euler = (math.pi / 2 * up, 0, a["cardr0"].z * (1 - up))
    a["cardm"].inputs["Emission Strength"].default_value = 3.0 + 22.0 * math.sin(math.pi * fl)
    glow = ph(t, "lighthouse", 2, 0.45, 0.65) * (1 - ph(t, "lighthouse", 2, 0.7, 0.95))  # 3: closes, glows briefly
    a["front"].inputs["Emission Color"].default_value = srgb("fff0c0")
    a["front"].inputs["Emission Strength"].default_value = 6.0 * glow
    a["frontL"].data.energy = 40.0 * glow
    # ---- subtle life
    for ob, l0, r0, ph0 in STORY["bob"]:
        ob.location = (l0.x, l0.y, l0.z + 0.035 * math.sin(2 * math.pi * t / 3.1 + ph0))
        ob.rotation_euler = (r0.x + 0.02 * math.sin(2 * math.pi * t / 3.7 + ph0 + 1.0),
                             r0.y + 0.015 * math.sin(2 * math.pi * t / 2.9 + ph0), r0.z)
    for ts, wins, sp, e0 in STORY["windows"]:
        f = _flicker(t, ts)
        for b in wins:
            b.inputs["Emission Strength"].default_value = 7.0 * f
        if sp:
            sp.data.energy = e0 * f


# ---------------------------------------------------------------- water, sky, light
def build_water(col):
    me = bpy.data.meshes.new("Water")
    sz = 300
    me.from_pydata([(-sz, -sz, 0), (sz, -sz, 0), (sz, sz, 0), (-sz, sz, 0)], [], [(0, 1, 2, 3)])
    me.materials.append(water_mat(col))
    return link_obj(bpy.data.objects.new("Water", me))


LIGHTS = {
    # sky ramp (horizon -> zenith), sky strength, moon/sun colour, strength, elevation deg, azimuth deg, water colour
    "night": dict(sky=[(0.0, "2a3a70"), (0.25, "142050"), (1.0, "070c20")], sky_k=1.4,
                  sun="9fb4ff", sun_k=0.9, elev=38, azim=130, water="10285a", exposure=1.15,
                  rim="cfe0ff", rim_k=2.2, rim_elev=18, rim_azim=-81),
    "dusk": dict(sky=[(0.0, "ff9a72"), (0.12, "b0609a"), (0.35, "4a3a8a"), (1.0, "141a48")], sky_k=1.1,
                 sun="ffa47a", sun_k=1.4, elev=9, azim=200, water="1a1c48", exposure=0.6),
    # deep navy above, warm peach/pink at the horizon; low warm key from the east (azim 90 = light travels west)
    "dawn": dict(sky=[(0.0, "ffb48a"), (0.1, "f08aa0"), (0.3, "6a5aa0"), (1.0, "121a48")], sky_k=1.25,
                 sun="ffb27a", sun_k=1.8, elev=10, azim=90, water="1e2c62", exposure=0.75,
                 rim="b8c8ff", rim_k=0.6, rim_elev=25, rim_azim=-90, lamp_k=0.45),
}


SKY = {}       # sky ramp, background, sun and rim (the film blends night -> dawn)


def build_sky(scene, v):
    w = bpy.data.worlds.new("Sky")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputWorld", (800, 0))
    tc = node(nt, "ShaderNodeTexCoord", (-800, 0))
    nd = node(nt, "ShaderNodeVectorMath", (-600, 0))
    nd.operation = "NORMALIZE"
    link(nt, tc.outputs["Generated"], nd.inputs[0])
    sep = node(nt, "ShaderNodeSeparateXYZ", (-400, 0))
    link(nt, nd.outputs[0], sep.inputs[0])
    ramp = node(nt, "ShaderNodeValToRGB", (-200, 0))
    el = ramp.color_ramp.elements
    stops = v["sky"]
    el[0].position, el[0].color = stops[0][0], srgb(stops[0][1])
    el[1].position, el[1].color = stops[-1][0], srgb(stops[-1][1])
    for pos, col in stops[1:-1]:
        e = el.new(pos)
        e.color = srgb(col)
    link(nt, sep.outputs["Z"], ramp.inputs["Fac"])
    bg = node(nt, "ShaderNodeBackground", (400, 0))
    bg.inputs["Strength"].default_value = v["sky_k"]
    link(nt, ramp.outputs["Color"], bg.inputs["Color"])
    link(nt, bg.outputs[0], out.inputs["Surface"])
    SKY.update(ramp=ramp, bg=bg)
    sd = bpy.data.lights.new("Sun", "SUN")
    sd.color = srgb(v["sun"])[:3]
    sd.energy = v["sun_k"]
    sd.angle = math.radians(6)
    sun = link_obj(bpy.data.objects.new("Sun", sd))
    sun.rotation_euler = (math.radians(90 - v["elev"]), 0, math.radians(v["azim"]))
    SKY.update(sun=sun)
    if v.get("rim"):   # cool side-back light that separates the toy silhouettes from the navy water
        rd = bpy.data.lights.new("Rim", "SUN")
        rd.color = srgb(v["rim"])[:3]
        rd.energy = v["rim_k"]
        rd.angle = math.radians(4)
        rim = link_obj(bpy.data.objects.new("Rim", rd))
        rim.rotation_euler = (math.radians(90 - v["rim_elev"]), 0, math.radians(v["rim_azim"]))
        SKY.update(rim=rim)
    return w


def setup_render(scene, args):
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = RES
    scene.render.resolution_percentage = args.res_pct
    scene.render.fps = FPS
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_depth = "8"
    scene.render.dither_intensity = 1.0
    e = scene.eevee
    e.taa_render_samples = args.samples
    e.use_raytracing = True
    e.ray_tracing_method = "SCREEN"
    e.ray_tracing_options.resolution_scale = "2"
    e.ray_tracing_options.trace_max_roughness = 0.3
    e.use_shadows = True
    e.shadow_ray_count = 2
    e.shadow_step_count = 6
    try:                    # the filled world has ~250 lights: a bigger shadow pool avoids "Shadow buffer full"
        e.shadow_pool_size = str(getattr(args, "shadow_pool", 1024))
    except Exception:
        pass
    e.clamp_surface_indirect = 10.0
    vs = scene.view_settings
    vs.view_transform = "AgX"
    try:
        vs.look = "AgX - Medium High Contrast"
    except Exception:
        pass


def build_camera(frame, fstop):
    cd = bpy.data.cameras.new("Cam")
    cd.sensor_width = 36
    cd.lens = frame["lens"]
    cd.shift_x = frame.get("shift_x", 0.0)
    cd.clip_start = 0.05
    cd.clip_end = 500
    cam = link_obj(bpy.data.objects.new("Cam", cd))
    cam.location = frame["cam"]
    cam.rotation_euler = (Vector(frame["target"]) - Vector(frame["cam"])).to_track_quat("-Z", "Y").to_euler()
    fstop *= frame.get("fstop_k", 1.0)
    cd.dof.use_dof = fstop > 0
    if fstop > 0:
        cd.dof.aperture_fstop = fstop
        cd.dof.focus_distance = (Vector(frame["focus"]) - Vector(frame["cam"])).length
    bpy.context.scene.camera = cam
    return cam


FRAMES = {}


def setup(args, light):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    scene = bpy.context.scene
    setup_render(scene, args)
    setup_compositor(scene)
    v = LIGHTS[light]
    global LAMP_K
    LAMP_K = v.get("lamp_k", 1.0)
    build_sky(scene, v)
    build_water(v["water"])
    build_world()
    frames = {k: f() for k, f in STOPS.items()}     # one world: every stop is built, the camera frames one
    FRAMES.clear()
    FRAMES.update(frames)
    if args.stop == "map":
        frame = MAP_FRAME
    else:
        frame = frames[args.stop]
    cam = build_camera(frame, args.fstop)
    if args.stop == "overview":     # where each stop lands in the hero frame (0..1, x from the left, y from the bottom)
        from bpy_extras.object_utils import world_to_camera_view
        bpy.context.view_layer.update()
        for k, sv in (("overview", OVERVIEW), ("gate", GATE), ("port", PORT), ("workshop", WORKSHOP),
                     ("lighthouse", LIGHTHOUSE), ("pier", PIER)):
            pr = world_to_camera_view(scene, cam, Vector((sv.x, sv.y, LAND_TOP)))
            print(f"[proj] {k} x={pr.x:.2f} y={pr.y:.2f}", flush=True)
        for c in ((-62, 46), (64, 46), (-62, -34), (64, -36)):
            pr = world_to_camera_view(scene, cam, Vector((c[0], c[1], LAND_TOP)))
            print(f"[proj] corner{c} x={pr.x:.2f} y={pr.y:.2f}", flush=True)
    scene.view_settings.exposure = v["exposure"]
    return scene


def film(args, out):
    """The flight: build the world once (night), then per frame move the camera, sweep the beam, blend the light."""
    n = film_frames()
    a, b = (int(x) for x in args.frames.split("-")) if args.frames else (1, n)
    pick = ([int(x) for x in args.frame_list.split(",")] if args.frame_list
            else [f for f in range(max(1, a), min(b, n) + 1) if (f - 1) % args.step == 0])
    todo = [f for f in sorted(set(pick)) if 1 <= f <= n
            and not (os.path.exists(os.path.join(out, f"{f:05d}.png"))
                     and os.path.getsize(os.path.join(out, f"{f:05d}.png")) > 0)]
    if not todo and not args.report:
        print(f"[film] frames {a}-{b} step {args.step}: all present", flush=True)
        return
    _MATS.clear()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    args.stop = "overview"
    scene = setup(args, "night")
    LAMP_LIGHTS[:] = [ob for ob in bpy.data.objects if "lamp_base" in ob]
    keys, stop_key = cam_keys(FRAMES)
    path = (keys, stop_key, FRAMES)
    if args.report:
        report_path(scene, path)
        return
    cam = scene.camera
    if args.story != "off":
        story_init(scene)
    if args.story == "noshadow":     # diagnostics: the story's own new lights cast no shadow maps
        for nm in ["DeskOkL", "BigDrwL"] + [f"Open{i}_okL" for i in range(3)]:
            bpy.data.objects[nm].data.use_shadow = False
    if args.no_render:              # story check without rendering: print where the moving pieces are
        for f in todo:
            apply_film(scene, cam, path, (f - 1) / FPS, args.fstop)
            bpy.context.view_layer.update()
            W = lambda nm: tuple(round(v, 2) for v in bpy.data.objects[nm].matrix_world.translation)
            print(f"[story] f={f} A={W('RaceA')} B={W('RaceB')} box0={W('BeltBox0')} snail={W('Snail')} "
                  f"gear={W('GearT')} card={W('StoryCard')} crane={W('Crane')} h0={W('HouseIn0')} h2={W('HouseIn2')} drw={W('DrwAnim')} "
                  f"ham={STORY['workshop']['ham'].rotation_euler.x:.2f} mag={STORY['workshop']['mag'].rotation_euler.x:.2f}",
                  flush=True)
        return
    print(f"[film] {len(todo)} frames to render ({a}-{b} step {args.step}) lamps={len(LAMP_LIGHTS)}", flush=True)
    for f in todo:
        apply_film(scene, cam, path, (f - 1) / FPS, args.fstop)
        scene.render.filepath = os.path.join(out, f"{f:05d}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[frame] f={f} {time.time() - t0:.1f}s", flush=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--stop", default="port", choices=sorted(STOPS) + ["map"])
    p.add_argument("--light", default="night")
    p.add_argument("--res-pct", type=int, default=100)
    p.add_argument("--samples", type=int, default=24)
    p.add_argument("--fstop", type=float, default=0.035)
    p.add_argument("--out", default=os.path.join(HERE, "..", "lookdev", "v1"))
    p.add_argument("--save")
    p.add_argument("--no-render", action="store_true", help="build only (scene check, no lock needed)")
    p.add_argument("--film", action="store_true", help="render the flight frames <out>/#####.png (resumable)")
    p.add_argument("--frames", help="film frame range A-B (1-based, default all)")
    p.add_argument("--step", type=int, default=1, help="film: only every Nth frame (preview)")
    p.add_argument("--story", default="on", choices=("on", "off", "noshadow"), help="film: story animation")
    p.add_argument("--shadow-pool", type=int, default=1024, help="EEVEE shadow pool MB (512/1024/2048/4096)")
    p.add_argument("--frame-list", help="film: only these frames, comma separated (key-frame checks)")
    p.add_argument("--report", action="store_true", help="film: print the stop windows, path and clearance only")
    args = p.parse_args(argv)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    if args.film or args.report:
        return film(args, out)
    for light in args.light.split(","):
        if light not in LIGHTS:
            raise SystemExit(f"unknown --light {light}; choose from {sorted(LIGHTS)}")
        _MATS.clear()
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = setup(args, light)
        if args.save:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save))
        if args.no_render:
            print(f"[built] {args.stop}-{light} objects={len(bpy.data.objects)}", flush=True)
            continue
        name = "layout-map" if args.stop == "map" else f"{args.stop}-{light}"
        path = os.path.join(out, f"{name}.png")
        scene.render.filepath = path
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"[still] {args.stop}-{light} {time.time() - t0:.1f}s -> {path}", flush=True)


if __name__ == "__main__":
    main()
