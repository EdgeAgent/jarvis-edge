"""
Avatar Studio 3D — parametric robot-head builder (Blender, headless).

Builds ONE crew member as a real parametric 3D model from crew_params.py:
rounded-square TV head, face screen with a true pixel-grid texture, glowing
eyes, ear knobs, bezel screws, antenna. Every dimension is a named parameter
— change the numbers (or pick another crew member) and rebuild. No sculpting,
no 2D tricks: this is geometry, lit and rendered in Cycles.

Usage (via build.sh, or directly):
  blender -b --factory-startup -noaudio --python model_robot_head.py -- \
      --member blue-manager --mode still|turntable|all --outdir renders
Outputs: <member>_still.png / <member>_turntable.mp4 / models/<member>.blend
"""

import argparse
import math
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crew_params import get_params  # noqa: E402


# ---------------------------------------------------------------- materials
def srgb(color):
    """crew_params colours are sRGB (picked off the reference art); Blender
    node inputs want linear. Convert, or everything renders washed-out."""
    def conv(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return tuple(conv(c) for c in color[0:3]) + (color[3],)


def principled(name, color, roughness=0.35, metallic=0.0, clearcoat=0.0,
               emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = srgb(color)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Coat Weight" in bsdf.inputs:  # Blender >= 4.0 naming
        bsdf.inputs["Coat Weight"].default_value = clearcoat
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = srgb(emission)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def grid_texture(p):
    """Generate the face-screen pixel grid as a real image texture:
    dark cells, slightly lighter grid lines, rounded-corner alpha mask."""
    w, h = 600, 560
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[..., 0:3] = p["screen_color"][0:3]
    img[..., 3] = 1.0
    rng = np.random.default_rng(7)
    cell_w = w / p["grid_cells_x"]
    cell_h = h / p["grid_cells_y"]
    # subtle per-cell brightness variation so the screen reads as LED cells
    for gy in range(p["grid_cells_y"]):
        for gx in range(p["grid_cells_x"]):
            jitter = rng.uniform(0.0, 0.012)
            y0, y1 = int(gy * cell_h) + 1, int((gy + 1) * cell_h) - 1
            x0, x1 = int(gx * cell_w) + 1, int((gx + 1) * cell_w) - 1
            img[y0:y1, x0:x1, 0:3] += jitter
    lc = p["grid_line_color"][0:3]
    for gx in range(p["grid_cells_x"] + 1):
        x = min(w - 1, int(gx * cell_w))
        img[:, x, 0:3] = lc
    for gy in range(p["grid_cells_y"] + 1):
        y = min(h - 1, int(gy * cell_h))
        img[y, :, 0:3] = lc
    # rounded-corner alpha mask
    r = 0.16 * min(w, h)
    yy, xx = np.mgrid[0:h, 0:w]
    dx = np.maximum(np.maximum(r - xx, xx - (w - 1 - r)), 0)
    dy = np.maximum(np.maximum(r - yy, yy - (h - 1 - r)), 0)
    dist = np.sqrt(dx ** 2 + dy ** 2)
    img[..., 3] = np.where((dx > 0) | (dy > 0), np.clip(r - dist, 0, 1), 1.0)
    image = bpy.data.images.new("screen_grid", w, h, alpha=True)
    image.pixels = img.ravel()
    return image


def grid_material(p):
    mat = bpy.data.materials.new("ScreenGrid")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.32
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = grid_texture(p)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    if hasattr(mat, "surface_render_method"):  # Blender >= 4.2
        mat.surface_render_method = "DITHERED"
    return mat


# ---------------------------------------------------------------- geometry
def rounded_box(name, dims, radius, material, location=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.dimensions = dims
    bpy.ops.object.transform_apply(scale=True)
    bev = obj.modifiers.new("soft-corners", "BEVEL")
    bev.width = radius
    bev.segments = 6
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=bev.name)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    if hasattr(obj.data, "use_auto_smooth"):  # Blender <= 4.0
        obj.data.use_auto_smooth = True
        obj.data.auto_smooth_angle = math.radians(50)
    else:  # Blender >= 4.1: smooth-by-angle operator does the same job
        bpy.context.view_layer.objects.active = obj
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(50))
        except Exception as exc:  # headless builds vary; flat shading is OK
            print(f"smooth-by-angle skipped: {exc}")
    if material:
        obj.data.materials.append(material)
    return obj


def cylinder(name, radius, depth, material, location, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(
        radius=radius, depth=depth, location=location, rotation=rotation,
        vertices=48)
    obj = bpy.context.active_object
    obj.name = name
    if material:
        obj.data.materials.append(material)
    return obj


def build_head(p):
    if p.get("antenna") != "ball" or p.get("eye_style", "rect") != "rect":
        raise NotImplementedError(
            f"{p['member']}: only the ball-antenna / rect-eye variant is "
            "modelled so far (the rest are specified in crew_params.py)")
    root = bpy.data.objects.new("HEAD", None)
    bpy.context.collection.objects.link(root)
    parts = []

    shell_mat = principled("Shell", p["shell_color"],
                           roughness=p["shell_roughness"],
                           clearcoat=p["shell_clearcoat"])
    shell_dark = principled("ShellDark",
                            tuple(c * 0.82 for c in p["shell_color"][0:3]) + (1.0,),
                            roughness=p["shell_roughness"],
                            clearcoat=p["shell_clearcoat"])
    ear_mat = principled("EarKnob", p["ear_color"], roughness=0.3, clearcoat=0.4)
    stem_mat = principled("Stem", p["stem_color"], roughness=0.3,
                          metallic=p["stem_metallic"])
    ball_mat = principled("AntennaBall", p["ball_color"], roughness=0.18,
                          clearcoat=0.7)
    screw_mat = principled("Screw", p["screw_color"], roughness=0.35,
                           metallic=0.8)
    screen_mat = principled("ScreenBody", p["screen_color"], roughness=0.4)
    eye_mat = principled("Eyes", p["eye_color"], roughness=0.4,
                         emission=p["eye_color"],
                         emission_strength=p["eye_emission"])

    W, H, D = p["head_width"], p["head_height"], p["head_depth"]
    front_y = -D / 2  # head faces -Y

    parts.append(rounded_box("Shell", (W, D, H), p["head_corner_radius"],
                             shell_mat))
    # bezel rim the screen sits in
    rim = rounded_box("BezelRim",
                      (p["screen_width"] + 0.12, 0.10, p["screen_height"] + 0.12),
                      p["screen_corner_radius"] + 0.03, shell_dark,
                      location=(0, front_y + 0.01, 0))
    parts.append(rim)
    # screen body + grid face
    screen = rounded_box("Screen", (p["screen_width"], 0.07, p["screen_height"]),
                         p["screen_corner_radius"], screen_mat,
                         location=(0, front_y - 0.005, 0))
    parts.append(screen)
    bpy.ops.mesh.primitive_plane_add(
        size=2, location=(0, front_y - 0.045, 0), rotation=(math.radians(90), 0, 0))
    grid = bpy.context.active_object
    grid.name = "ScreenGrid"
    grid.dimensions = (p["screen_width"], p["screen_height"], 0)
    grid.data.materials.append(grid_material(p))
    parts.append(grid)
    # glowing rectangular eyes
    for side in (-1, 1):
        eye = rounded_box("Eye", (p["eye_width"], 0.03, p["eye_height"]),
                          p["eye_corner_radius"], eye_mat,
                          location=(side * p["eye_gap"] / 2, front_y - 0.055,
                                    p["eye_raise"]))
        parts.append(eye)
    # ear knobs
    for side in (-1, 1):
        ear = cylinder("EarKnob", p["ear_radius"], p["ear_thickness"], ear_mat,
                       location=(side * (W / 2 + p["ear_thickness"] / 2 - 0.03),
                                 0, 0),
                       rotation=(0, math.radians(90), 0))
        parts.append(ear)
    # bezel screws: little dark dots ON the face, just outside the screen's
    # bottom corners, half-embedded so they sit on the curved shell surface
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(
            radius=p["screw_radius"], segments=24, ring_count=16,
            location=(side * 0.68, front_y + 0.028,
                      -(p["screen_height"] / 2 + 0.02)))
        screw = bpy.context.active_object
        screw.name = "Screw"
        screw.data.materials.append(screw_mat)
        for poly in screw.data.polygons:
            poly.use_smooth = True
        parts.append(screw)
    # ball antenna: silver stem + glossy white ball
    stem = cylinder("AntennaStem", p["stem_radius"], p["stem_height"], stem_mat,
                    location=(0, 0, H / 2 + p["stem_height"] / 2 - 0.02))
    parts.append(stem)
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=p["ball_radius"], segments=48, ring_count=32,
        location=(0, 0, H / 2 + p["stem_height"] + p["ball_radius"] - 0.04))
    ball = bpy.context.active_object
    ball.name = "AntennaBall"
    ball.data.materials.append(ball_mat)
    for poly in ball.data.polygons:
        poly.use_smooth = True
    parts.append(ball)

    for part in parts:
        part.parent = root
    return root


# ---------------------------------------------------------------- studio
def setup_studio(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    # NOTE: Ubuntu's Blender build ships without OpenImageDenoise, so
    # denoising stays OFF and sample counts compensate (see main()).
    scene.cycles.use_denoising = False
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.012, 0.014, 0.022, 1.0)  # near-black blue
    bg.inputs[1].default_value = 0.55

    def area(name, location, energy, size, color=(1, 1, 1)):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.shape = "DISK"
        data.size = size
        data.color = color
        obj = bpy.data.objects.new(name, data)
        bpy.context.collection.objects.link(obj)
        obj.location = location
        return obj

    def aim(obj, target=(0, 0, 0)):
        import mathutils
        direction = mathutils.Vector(target) - obj.location
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    aim(area("KeyLight", (-3.2, -3.6, 4.2), 900, 3.0))
    aim(area("FillLight", (3.6, -2.2, 1.2), 260, 2.6, color=(0.82, 0.88, 1.0)))
    aim(area("RimLight", (0.6, 3.4, 3.8), 700, 2.2, color=(0.9, 0.95, 1.0)))

    cam_data = bpy.data.cameras.new("StudioCam")
    cam_data.lens = 55
    cam = bpy.data.objects.new("StudioCam", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam
    return cam


def aim_camera(cam, location, target=(0, 0, 0.05)):
    import mathutils
    cam.location = location
    direction = mathutils.Vector(target) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def enable_glow(scene):
    scene.use_nodes = True
    nt = scene.node_tree
    rl = nt.nodes.new("CompositorNodeRLayers")
    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.threshold = 0.75
    glare.size = 7
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
    nt.links.new(glare.outputs["Image"], comp.inputs["Image"])


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--member", default="blue-manager")
    ap.add_argument("--mode", default="all",
                    choices=["still", "turntable", "all"])
    ap.add_argument("--outdir", default="renders")
    ap.add_argument("--modeldir", default="models")
    ap.add_argument("--framerange", default=None,
                    help="turntable only: 'START-END' frame chunk to render "
                         "as a PNG sequence (for chunked rendering)")
    args = ap.parse_args(argv)

    p = get_params(args.member)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    root = build_head(p)
    cam = setup_studio(scene)
    os.makedirs(args.outdir, exist_ok=True)
    os.makedirs(args.modeldir, exist_ok=True)

    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False

    if args.mode in ("still", "all"):
        enable_glow(scene)
        scene.cycles.samples = 256
        scene.render.resolution_x = 1000
        scene.render.resolution_y = 1000
        scene.render.image_settings.file_format = "PNG"
        aim_camera(cam, (2.35, -4.35, 1.45))  # front three-quarter
        scene.render.filepath = os.path.join(
            args.outdir, f"{args.member}_still.png")
        bpy.ops.render.render(write_still=True)
        print(f"STILL -> {scene.render.filepath}")

    if args.mode in ("turntable", "all"):
        # PNG sequence, rendered in chunks by build.sh and stitched with
        # ffmpeg: a single 96-frame Cycles render runs ~40 min on this CPU
        # box, far past any single job window.
        scene.use_nodes = False  # glare off for the spin (speed)
        scene.cycles.samples = 40
        scene.render.resolution_x = 512
        scene.render.resolution_y = 512
        aim_camera(cam, (0.0, -4.6, 0.9))  # straight-on, head spins
        frames = 96  # 4 s at 24 fps
        scene.render.fps = 24
        root.rotation_euler = (0, 0, 0)
        root.keyframe_insert("rotation_euler", frame=1)
        root.rotation_euler = (0, 0, math.radians(360))
        root.keyframe_insert("rotation_euler", frame=frames + 1)
        for curve in root.animation_data.action.fcurves:
            for kp in curve.keyframe_points:
                kp.interpolation = "LINEAR"
        start, end = 1, frames
        if args.framerange:
            start, end = (int(x) for x in args.framerange.split("-"))
        scene.frame_start, scene.frame_end = start, end
        frames_dir = os.path.join(args.outdir, "turntable_frames")
        os.makedirs(frames_dir, exist_ok=True)
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = os.path.join(frames_dir, "frame_")
        bpy.ops.render.render(animation=True)
        print(f"TURNTABLE FRAMES {start}-{end} -> {frames_dir}")

    blend_path = os.path.join(args.modeldir, f"{args.member}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend_path))
    print(f"MODEL -> {blend_path}")


if __name__ == "__main__":
    main()
