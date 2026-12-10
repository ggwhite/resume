"""Shared node/material helpers (copied from 05-star-tree-opening/blender/build.py)."""
import math
import os

import bpy
import numpy as np
from mathutils import Vector

ART_DIR = "/Users/white/github/snacky-isle/spike/video/art_png_pre_heic"
CARDS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cards")   # episode-only cards (talk variants)


def srgb(h):
    """hex -> linear RGBA."""
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*lin, 1.0)




# ---------------------------------------------------------------- args
# ---------------------------------------------------------------- helpers
def node(nt, kind, loc=(0, 0), **inputs):
    n = nt.nodes.new(kind)
    n.location = loc
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def link(nt, a, b):
    nt.links.new(a, b)


def math_node(nt, op, a=None, b=None, c=None):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def new_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (800, 0)
    return m, nt, out


def obj_attr(nt, name):
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_type = "OBJECT"
    a.attribute_name = name
    return a.outputs["Fac"]


def look_at(loc, target):
    d = Vector(target) - Vector(loc)
    return d.to_track_quat("-Z", "Y").to_euler()


def fcurves_of(action):
    """Blender 5 layered actions: collect fcurves from all channelbags."""
    if hasattr(action, "fcurves") and len(getattr(action, "fcurves", [])):
        return list(action.fcurves)
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out.extend(bag.fcurves)
    return out


def find_fcurve(idblock, path, index=0):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return None
    for fc in fcurves_of(ad.action):
        if fc.data_path == path and fc.array_index == index:
            return fc
    return None


def set_interp(idblock, kind="BEZIER", path=None):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return
    for fc in fcurves_of(ad.action):
        if path and fc.data_path != path:
            continue
        for kp in fc.keyframe_points:
            kp.interpolation = kind


def add_noise(idblock, path, index=0, strength=1.0, scale=10.0, phase=0.0, start=None):
    fc = find_fcurve(idblock, path, index)
    if fc is None:
        return
    m = fc.modifiers.new("NOISE")
    m.strength = strength
    m.scale = scale
    m.phase = phase
    if start is not None:
        m.use_restricted_range = True
        m.frame_start = start
        m.frame_end = 10000
        m.blend_in = 12


def key_prop(obj, prop, frame, value):
    obj[prop] = value
    obj.keyframe_insert(f'["{prop}"]', frame=frame)


def key_cam(cam, frame, loc, target, lens=None, focus=None):
    cam.location = loc
    cam.rotation_euler = look_at(loc, target)
    cam.keyframe_insert("location", frame=frame)
    cam.keyframe_insert("rotation_euler", frame=frame)
    if lens is not None:
        cam.data.lens = lens
        cam.data.keyframe_insert("lens", frame=frame)
    if focus is not None:
        cam.data.dof.focus_distance = focus
        cam.data.dof.keyframe_insert("focus_distance", frame=frame)


_FRAMES = None


def _art_frames():
    """canvas + frame per art file. The app art was cropped to its content (alpha bbox + 2 px) on 2026-12-08
    (App commit 3ba430e); art_frames.json (cast stills/poses) and each *_rig.json "frames" (rig layers) give the
    canvas size and the crop's place [x, y, w, h] (top-left origin). Read-only: the art files are never written."""
    global _FRAMES
    if _FRAMES is None:
        import glob
        import json
        _FRAMES = {}
        d = json.load(open(os.path.join(ART_DIR, "art_frames.json")))
        for k, fr in d["frames"].items():
            _FRAMES[k + ".png"] = (tuple(d["canvas"][k]), tuple(fr))
        for rp in glob.glob(os.path.join(ART_DIR, "*_rig.json")):
            r = json.load(open(rp))
            pre = os.path.basename(rp)[:-len("_rig.json")]
            for k, fr in r.get("frames", {}).items():
                fn = r.get("layers", {}).get(k, f"{pre}_{k}.png")
                _FRAMES.setdefault(fn, (tuple(r["canvas"]), tuple(fr)))
    return _FRAMES


def load_art(name):
    """art png as a Blender image on its ORIGINAL canvas (crops are padded back in memory, never saved), so
    every pixel coordinate measured on the full canvases (feet line, eye anchors, hand spots) stays valid."""
    if name in bpy.data.images:
        return bpy.data.images[name]
    path = os.path.join(ART_DIR, name)
    if not os.path.exists(path):   # episode-only cards (talk variants, kites): blender/cards/, full canvases
        return bpy.data.images.load(os.path.join(CARDS_DIR, name), check_existing=True)
    img = bpy.data.images.load(path, check_existing=True)
    fr = _art_frames().get(name)
    if fr is None:
        return img
    (cw, ch), (x, y, w, h) = fr
    iw, ih = img.size
    if (iw, ih) == (cw, ch):
        return img
    assert (iw, ih) == (w, h), (name, img.size, fr)
    src = np.empty(iw * ih * 4, np.float32)
    img.pixels.foreach_get(src)
    src = src.reshape(ih, iw, 4)                          # row 0 = bottom
    can = np.zeros((ch, cw, 4), np.float32)
    y0 = ch - (y + h)                                     # bottom-up row of the crop's bottom edge
    can[y0:y0 + h, x:x + w] = src
    img.name = name + ".crop"
    pad = bpy.data.images.new(name, cw, ch, alpha=True)   # byte image, sRGB like the loaded file
    pad.colorspace_settings.name = img.colorspace_settings.name
    pad.alpha_mode = img.alpha_mode
    pad.pixels.foreach_set(can.ravel())
    pad.pack()                                            # keep the padded pixels for the render (in memory)
    return pad


def image_rgba(img):
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(h, w, 4)  # row 0 = bottom


def link_obj(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob

def setup_compositor(scene):
    ng = bpy.data.node_groups.new("StarComp", "CompositorNodeTree")
    scene.compositing_node_group = ng
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = node(ng, "CompositorNodeRLayers", (-600, 0))
    bloom = node(ng, "CompositorNodeGlare", (-350, 0))
    bloom.inputs["Type"].default_value = "Bloom"
    bloom.inputs["Quality"].default_value = "High"
    bloom.inputs["Threshold"].default_value = 1.0
    bloom.inputs["Smoothness"].default_value = 0.7
    bloom.inputs["Strength"].default_value = 0.4
    bloom.inputs["Size"].default_value = 0.7
    link(ng, rl.outputs["Image"], bloom.inputs["Image"])
    glow = node(ng, "CompositorNodeGlare", (-150, 0))
    glow.inputs["Type"].default_value = "Fog Glow"
    glow.inputs["Quality"].default_value = "High"
    glow.inputs["Threshold"].default_value = 1.4
    glow.inputs["Strength"].default_value = 0.3
    glow.inputs["Size"].default_value = 0.45
    link(ng, bloom.outputs["Image"], glow.inputs["Image"])
    # soft vignette (kids: gentle, 0.78..1)
    ell = node(ng, "CompositorNodeEllipseMask", (-350, -300))
    ell.inputs["Size"].default_value = (1.0, 0.9)
    blur = node(ng, "CompositorNodeBlur", (-150, -300))
    try:
        blur.inputs["Size"].default_value = (300, 300)
    except Exception:
        pass
    link(ng, ell.outputs[0], blur.inputs["Image"])
    mr = ng.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.78
    link(ng, blur.outputs[0], mr.inputs["Value"])
    vig = ng.nodes.new("ShaderNodeMix")
    vig.data_type = "RGBA"
    vig.blend_type = "MULTIPLY"
    vig.inputs["Factor"].default_value = 1.0
    link(ng, glow.outputs["Image"], vig.inputs[6])
    link(ng, mr.outputs[0], vig.inputs[7])
    out = ng.nodes.new("NodeGroupOutput")
    link(ng, vig.outputs[2], out.inputs[0])

def sprite_material(name, img, color=(1, 1, 1, 1), strength=1.0, prop="glow", use_img_color=False):
    """Additive emissive sprite. Brightness = strength * object['glow'] * alpha."""
    m, nt, out = new_material(name)
    m.surface_render_method = "BLENDED"
    m.use_backface_culling = False
    tex = node(nt, "ShaderNodeTexImage", (-600, 0))
    tex.image = img
    tex.extension = "CLIP"
    g = obj_attr(nt, prop)
    k = math_node(nt, "MULTIPLY", g, strength)
    k = math_node(nt, "MULTIPLY", k, tex.outputs["Alpha"])
    em = node(nt, "ShaderNodeEmission", (200, 0))
    if use_img_color:
        cm = node(nt, "ShaderNodeMix", (0, 100))
        cm.data_type = "RGBA"
        cm.blend_type = "MULTIPLY"
        cm.inputs["Factor"].default_value = 1.0
        link(nt, tex.outputs["Color"], cm.inputs[6])
        cm.inputs[7].default_value = color
        link(nt, cm.outputs[2], em.inputs["Color"])
    else:
        # white sprites: luminance carries shape, tint by color
        cm = node(nt, "ShaderNodeMix", (0, 100))
        cm.data_type = "RGBA"
        cm.blend_type = "MULTIPLY"
        cm.inputs["Factor"].default_value = 1.0
        link(nt, tex.outputs["Color"], cm.inputs[6])
        cm.inputs[7].default_value = color
        link(nt, cm.outputs[2], em.inputs["Color"])
    link(nt, k, em.inputs["Strength"])
    tr = node(nt, "ShaderNodeBsdfTransparent", (200, -150))
    add = node(nt, "ShaderNodeAddShader", (500, 0))
    link(nt, tr.outputs[0], add.inputs[0])
    link(nt, em.outputs[0], add.inputs[1])
    link(nt, add.outputs[0], out.inputs["Surface"])
    return m


def quad_mesh(name, w, h, center=True):
    """Plane in XZ facing -Y; UV 0..1. center: origin at centre, else at bottom middle."""
    z0 = -h / 2 if center else 0.0
    verts = [(-w / 2, 0, z0), (w / 2, 0, z0), (w / 2, 0, z0 + h), (-w / 2, 0, z0 + h)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for i, co in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = co
    me.update()
    return me


def make_sprite(name, mesh, mat, loc, glow=0.0):
    ob = bpy.data.objects.new(name, mesh)
    ob.data.materials.append(mat) if not ob.data.materials else None
    ob.location = loc
    ob["glow"] = glow
    ob.visible_shadow = False
    link_obj(ob)
    return ob
