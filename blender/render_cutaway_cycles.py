#!/usr/bin/env python3
"""
Shorts Studio — Headless Blender 4.x Cycles Photorealistic Cutaway Renderer.

Inspired by the Cat's Eye road stud mechanical cutaway reference reel:
  - Ray-traced glass refraction (cutaway tank + dual retro-reflective lenses)
  - Wet aggregate asphalt with puddle roughness variation
  - Animated rubber wiper compressing down & springing back across the lenses
  - Dramatic low-angle warm headlight key + cool night rim + Depth of Field (f/2.8)
  - Compositor Glare (FOG_GLOW) + AgX tone mapping
  - Optional --glb flag to drop any sculta-generated .glb housing straight in!

Usage (Blender CLI):
  blender --background --python render_cutaway_cycles.py -- \
    --out /path/to/out.mp4 --frames 240 --samples 48 --res 1080x1920
  # Quick single-frame look-dev still:
  blender --background --python render_cutaway_cycles.py -- \
    --out /path/to/still.png --still 120 --samples 64 --res 1080x1920
"""
import argparse
import math
import os
import sys
from pathlib import Path

import bpy


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True, help="Output .mp4 or .png path")
    p.add_argument("--frames", type=int, default=240, help="Total animation frames @ 30fps")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--res", default="1080x1920", help="WIDTHxHEIGHT")
    p.add_argument("--still", type=int, default=-1, help="If >=0, render single PNG frame")
    p.add_argument("--glb", default="", help="Optional custom sculta .glb to import")
    p.add_argument("--cpu", action="store_true", help="Force CPU rendering")
    return p.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def configure_cycles(scene, width, height, fps, samples, force_cpu=False):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transmission_bounces = 8
    scene.cycles.glossy_bounces = 4
    scene.cycles.transparent_max_bounces = 8

    # Auto-detect GPU (OptiX / CUDA), fall back cleanly to CPU
    use_gpu = False
    if not force_cpu:
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for backend in ("OPTIX", "CUDA"):
                try:
                    prefs.compute_device_type = backend
                    prefs.get_devices()
                    gpus = [d for d in prefs.devices if d.type == backend]
                    if gpus:
                        for d in prefs.devices:
                            d.use = (d.type == backend)
                        scene.cycles.device = "GPU"
                        use_gpu = True
                        print(f"[Cycles] Enabled GPU backend: {backend} ({len(gpus)} device(s))")
                        break
                except Exception:
                    continue
        except Exception:
            pass
    if not use_gpu:
        scene.cycles.device = "CPU"
        print("[Cycles] Using CPU rendering")

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps

    # Cinematic AgX color management
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.look = "AgX - Medium High Contrast" if scene.view_settings.view_transform == "AgX" else "None"
    scene.view_settings.exposure = 0.15


def setup_world(scene):
    world = bpy.data.worlds.new("NightRoad")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.018, 0.032, 0.068, 1.0)
    bg.inputs["Strength"].default_value = 0.85
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def setup_compositor(scene):
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.threshold = 1.2
    glare.size = 7
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
    nt.links.new(glare.outputs["Image"], comp.inputs["Image"])


def make_asphalt_material():
    mat = bpy.data.materials.new("WetAsphalt")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    # Fine aggregate pebbles
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 180.0
    nt.links.new(tex_coord.outputs["Object"], vor.inputs["Vector"])

    # Puddle roughness mask
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.8
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

    ramp_rough = nt.nodes.new("ShaderNodeValToRGB")
    ramp_rough.color_ramp.elements[0].position = 0.36
    ramp_rough.color_ramp.elements[0].color = (0.06, 0.06, 0.06, 1.0)  # damp puddle
    ramp_rough.color_ramp.elements[1].position = 0.62
    ramp_rough.color_ramp.elements[1].color = (0.68, 0.68, 0.68, 1.0)  # rough aggregate
    nt.links.new(noise.outputs["Fac"], ramp_rough.inputs["Fac"])

    ramp_col = nt.nodes.new("ShaderNodeValToRGB")
    ramp_col.color_ramp.elements[0].position = 0.25
    ramp_col.color_ramp.elements[0].color = (0.025, 0.028, 0.035, 1.0)
    ramp_col.color_ramp.elements[1].position = 0.78
    ramp_col.color_ramp.elements[1].color = (0.11, 0.12, 0.135, 1.0)
    nt.links.new(vor.outputs["Color"], ramp_col.inputs["Fac"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.32
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])

    nt.links.new(ramp_col.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(ramp_rough.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_glass_material(name="CutawayGlass", color=(0.88, 0.95, 1.0, 1.0), ior=1.49, rough=0.04):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["IOR"].default_value = ior
    bsdf.inputs["Transmission Weight"].default_value = 1.0
    return mat


def make_metal_material(name="MachinedMetal", color=(0.74, 0.70, 0.56, 1.0), rough=0.28):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = 0.88
    bsdf.inputs["Roughness"].default_value = rough
    return mat


def make_rubber_material(name="MoldedRubber", color=(0.045, 0.048, 0.055, 1.0), rough=0.62):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = rough
    return mat


def build_cutaway_scene(args):
    # Wet asphalt road surface
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0, 0, 0))
    road = bpy.context.active_object
    road.name = "AsphaltRoad"
    road.data.materials.append(make_asphalt_material())

    # Optional custom sculta .glb import
    if args.glb and Path(args.glb).exists():
        bpy.ops.import_scene.gltf(filepath=str(args.glb))
        print(f"[Scene] Imported custom GLB: {args.glb}")

    # Cast-iron / rubber cutaway base housing
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.08))
    base = bpy.context.active_object
    base.scale = (0.72, 0.42, 0.16)
    bpy.ops.object.transform_apply(scale=True)
    bev = base.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.025
    bev.segments = 4
    base.data.materials.append(make_rubber_material("HousingRubber"))

    # Cream/tan machined inner carrier block (matches Cat's Eye cutaway aesthetic)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.02, 0.24))
    carrier = bpy.context.active_object
    carrier.scale = (0.58, 0.28, 0.22)
    bpy.ops.object.transform_apply(scale=True)
    bev_c = carrier.modifiers.new("Bevel", "BEVEL")
    bev_c.width = 0.04
    bev_c.segments = 5
    carrier_mat = make_metal_material("InnerCarrier", color=(0.76, 0.69, 0.50, 1.0), rough=0.45)
    carrier_mat.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.18
    carrier.data.materials.append(carrier_mat)

    # Dual retro-reflective glass lenses + warm internal metallic reflectors
    lens_glass = make_glass_material("LensGlass", color=(0.94, 0.97, 1.0, 1.0), ior=1.52, rough=0.025)
    reflector_mat = make_metal_material("WarmReflector", color=(0.98, 0.80, 0.48, 1.0), rough=0.14)
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=0.085, location=(side * 0.135, -0.105, 0.25))
        lens = bpy.context.active_object
        lens.scale = (1.0, 0.55, 1.0)
        bpy.ops.object.shade_smooth()
        lens.data.materials.append(lens_glass)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=36, ring_count=24, radius=0.072, location=(side * 0.135, -0.072, 0.25))
        refl = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        refl.data.materials.append(reflector_mat)

    # Rubber hood & animated wiper bar (compresses down under simulated tire load!)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.08, 0.41))
    hood = bpy.context.active_object
    hood.name = "RubberHood"
    hood.scale = (0.68, 0.34, 0.10)
    bpy.ops.object.transform_apply(scale=True)
    bev_h = hood.modifiers.new("Bevel", "BEVEL")
    bev_h.width = 0.03
    bev_h.segments = 4
    hood.data.materials.append(make_rubber_material("HoodRubber", (0.035, 0.038, 0.044, 1.0), 0.55))

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.155, 0.345))
    wiper = bpy.context.active_object
    wiper.name = "WiperBlade"
    wiper.scale = (0.50, 0.024, 0.024)
    wiper.data.materials.append(make_metal_material("WiperBar", (0.55, 0.62, 0.66, 1.0), 0.22))

    # Front glass cutaway tank pane (ray-traced edge reflections & refraction)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.23, 0.18))
    pane = bpy.context.active_object
    pane.scale = (0.86, 0.018, 0.28)
    pane.data.materials.append(make_glass_material("TankGlass", (0.80, 0.92, 1.0, 1.0), 1.49, 0.03))

    # Animate compression cycle (tire pushes hood & wiper smoothly across the lenses!)
    for obj, base_z, drop in ((hood, 0.41, 0.115), (wiper, 0.345, 0.165), (carrier, 0.24, 0.045)):
        obj.location.z = base_z
        obj.keyframe_insert(data_path="location", index=2, frame=1)
        obj.location.z = base_z - drop
        obj.keyframe_insert(data_path="location", index=2, frame=int(args.frames * 0.45))
        obj.location.z = base_z
        obj.keyframe_insert(data_path="location", index=2, frame=args.frames)

    # Dramatic lighting: warm car headlight key + cool night rim + overhead softbox
    def add_area(name, loc, target, energy, color, size):
        bpy.ops.object.light_add(type="AREA", location=loc)
        l = bpy.context.active_object
        l.name = name
        l.data.energy = energy
        l.data.color = color
        l.data.size = size
        direction = (target - l.location)
        l.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return l

    from mathutils import Vector
    focus = Vector((0, -0.08, 0.25))
    add_area("HeadlightKey", Vector((-1.4, -2.2, 0.85)), focus, 68.0, (1.0, 0.86, 0.64), 0.7)
    add_area("MoonRim", Vector((1.6, 1.8, 1.9)), focus, 42.0, (0.45, 0.70, 1.0), 1.8)
    add_area("SoftFill", Vector((1.2, -1.6, 1.1)), focus, 18.0, (0.78, 0.88, 1.0), 1.4)

    # Camera with smooth orbital sweep + shallow Depth of Field (f/2.8 focused on lenses!)
    bpy.ops.object.camera_add(location=(0.28, -1.42, 0.48))
    cam = bpy.context.active_object
    cam.data.lens = 58
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = 1.38
    cam.data.dof.aperture_fstop = 2.8
    bpy.context.scene.camera = cam

    for f in (1, int(args.frames * 0.5), args.frames):
        ang = -0.22 + 0.44 * ((f - 1) / max(1, args.frames - 1))
        rad = 1.40 - 0.14 * math.sin(math.pi * (f - 1) / max(1, args.frames - 1))
        cam.location = (math.sin(ang) * rad, -math.cos(ang) * rad, 0.42 + 0.08 * math.sin(ang * 2))
        cam.rotation_euler = (focus - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert(data_path="location", frame=f)
        cam.keyframe_insert(data_path="rotation_euler", frame=f)


def main():
    args = parse_args()
    w, h = map(int, args.res.lower().split("x"))
    clear_scene()
    scene = bpy.context.scene
    configure_cycles(scene, w, h, args.fps, args.samples, force_cpu=args.cpu)
    setup_world(scene)
    setup_compositor(scene)
    build_cutaway_scene(args)

    scene.frame_start = 1
    scene.frame_end = args.frames
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if args.still >= 0:
        scene.frame_set(args.still)
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        print(f"[Cycles] Still saved -> {out_path}")
    else:
        scene.render.image_settings.file_format = "FFMPEG"
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "HIGH"
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(animation=True)
        print(f"[Cycles] Animation saved -> {out_path}")


if __name__ == "__main__":
    main()
