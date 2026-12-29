#!/usr/bin/env python3
"""
Shorts Studio — Headless Blender 4.2 Cycles Multi-Shot Cutaway Renderer.

Upgraded from the look-dev still to a full 3-shot animated 3D sequence matching
the Cat's Eye road stud reference reel:
  - Sculpted arched carrier with recessed dual-lens rubber bezel + Allen bolts
  - Dual ray-traced refractive glass lenses + glowing retro-reflective domes
  - Stainless wiper bar + transparent water tank cutaway with bubbles
  - Rolling treaded car tire compressing the rubber hood & inner carrier down
  - Wet pebble-aggregate asphalt road + glowing night-fog headlight approach
  - 3-shot animated 3D camera with locked-on DOF Empty (razor-sharp lenses!)
  - AgX tone mapping + Compositor Glare (FOG_GLOW)

Usage:
  # Render 1 test still (check framing before full animation):
  blender --background --python render_cutaway_cycles.py -- --out still.png --still 150 --samples 48

  # Render full 10s multi-shot animation (300 frames @ 30fps):
  blender --background --python render_cutaway_cycles.py -- --out out.mp4 --frames 300 --samples 48
"""
import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--frames", type=int, default=300)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--res", default="1080x1920")
    p.add_argument("--still", type=int, default=-1)
    p.add_argument("--glb", default="")
    p.add_argument("--cpu", action="store_true")
    return p.parse_args(argv)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def configure_cycles(scene, w, h, fps, samples, force_cpu=False):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transmission_bounces = 8
    scene.cycles.glossy_bounces = 4
    scene.cycles.transparent_max_bounces = 8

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
                        print(f"[Cycles] GPU backend: {backend} ({len(gpus)} device(s))")
                        break
                except Exception:
                    continue
        except Exception:
            pass
    if not use_gpu:
        scene.cycles.device = "CPU"
        print("[Cycles] CPU rendering")

    scene.render.resolution_x = w
    scene.render.resolution_y = h
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    vitems = [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
    scene.view_settings.view_transform = "AgX" if "AgX" in vitems else "Filmic"
    scene.view_settings.look = "AgX - Medium High Contrast" if scene.view_settings.view_transform == "AgX" else "None"
    scene.view_settings.exposure = 0.25


def setup_world(scene):
    world = bpy.data.worlds.new("NightRoad")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.022, 0.038, 0.082, 1.0)
    bg.inputs["Strength"].default_value = 1.05
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def setup_compositor(scene):
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.threshold = 1.05
    glare.size = 7
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
    nt.links.new(glare.outputs["Image"], comp.inputs["Image"])


def make_asphalt_mat():
    mat = bpy.data.materials.new("WetAsphalt")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 140.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.4
    noise.inputs["Detail"].default_value = 7.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    rr = nt.nodes.new("ShaderNodeValToRGB")
    rr.color_ramp.elements[0].position = 0.34
    rr.color_ramp.elements[0].color = (0.05, 0.05, 0.05, 1.0)
    rr.color_ramp.elements[1].position = 0.62
    rr.color_ramp.elements[1].color = (0.72, 0.72, 0.72, 1.0)
    nt.links.new(noise.outputs["Fac"], rr.inputs["Fac"])

    rc = nt.nodes.new("ShaderNodeValToRGB")
    rc.color_ramp.elements[0].position = 0.22
    rc.color_ramp.elements[0].color = (0.022, 0.026, 0.034, 1.0)
    rc.color_ramp.elements[1].position = 0.80
    rc.color_ramp.elements[1].color = (0.12, 0.13, 0.15, 1.0)
    nt.links.new(vor.outputs["Color"], rc.inputs["Fac"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.42
    bump.inputs["Distance"].default_value = 0.010
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])

    nt.links.new(rc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(rr.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_bsdf_mat(name, color, metallic=0.0, rough=0.4, trans=0.0, ior=1.49, emit=None, emit_str=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["IOR"].default_value = ior
    bsdf.inputs["Transmission Weight"].default_value = trans
    if emit is not None:
        bsdf.inputs["Emission Color"].default_value = emit
        bsdf.inputs["Emission Strength"].default_value = emit_str
    return mat


def add_bevel(obj, width=0.015, segments=4):
    m = obj.modifiers.new("Bevel", "BEVEL")
    m.width = width
    m.segments = segments
    try:
        bpy.ops.object.shade_smooth()
    except Exception:
        pass


def build_scene(args):
    n_frames = args.frames
    # 1. Wet asphalt road
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0, 0, 0))
    road = bpy.context.active_object
    road.name = "AsphaltRoad"
    road.data.materials.append(make_asphalt_mat())

    # Optional sculta GLB import
    if args.glb and Path(args.glb).exists():
        bpy.ops.import_scene.gltf(filepath=str(args.glb))

    # Materials
    rubber_dark = make_bsdf_mat("RubberDark", (0.032, 0.036, 0.044, 1.0), rough=0.58)
    rubber_tire = make_bsdf_mat("TireRubber", (0.024, 0.026, 0.030, 1.0), rough=0.68)
    iron_cast = make_bsdf_mat("CastIron", (0.09, 0.10, 0.12, 1.0), metallic=0.82, rough=0.42)
    cream_body = make_bsdf_mat("CreamCarrier", (0.76, 0.69, 0.50, 1.0), metallic=0.08, rough=0.48)
    steel_brushed = make_bsdf_mat("SteelBrushed", (0.72, 0.76, 0.80, 1.0), metallic=0.94, rough=0.22)
    lens_glass = make_bsdf_mat("LensGlass", (0.94, 0.98, 1.0, 1.0), rough=0.02, trans=1.0, ior=1.52)
    tank_glass = make_bsdf_mat("TankGlass", (0.82, 0.93, 1.0, 1.0), rough=0.03, trans=1.0, ior=1.49)
    water_mat = make_bsdf_mat("ClearWater", (0.58, 0.84, 0.96, 1.0), rough=0.04, trans=0.95, ior=1.333)
    refl_mat = make_bsdf_mat("AmberDome", (1.0, 0.80, 0.44, 1.0), metallic=0.96, rough=0.14, emit=(1.0, 0.76, 0.36, 1.0), emit_str=0.45)

    # 2. Recessed cast-iron base tray sitting flush on wet asphalt
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.045))
    tray = bpy.context.active_object
    tray.scale = (0.92, 0.52, 0.09)
    bpy.ops.object.transform_apply(scale=True)
    add_bevel(tray, 0.018, 4)
    tray.data.materials.append(iron_cast)

    # 3. Transparent water tank cutaway basin + subtle water volume + air bubbles
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.02, 0.135))
    water = bpy.context.active_object
    water.scale = (0.80, 0.38, 0.09)
    bpy.ops.object.transform_apply(scale=True)
    water.data.materials.append(water_mat)

    for bi, (bx, by, bz, br) in enumerate([(-0.28, -0.19, 0.14, 0.016), (-0.12, -0.20, 0.16, 0.012), (0.14, -0.19, 0.15, 0.015), (0.29, -0.20, 0.13, 0.011)]):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=br, location=(bx, by, bz))
        bub = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        bub.data.materials.append(tank_glass)
        bub.location.z = bz
        bub.keyframe_insert("location", index=2, frame=1)
        bub.location.z = bz + 0.055 + (bi % 2) * 0.02
        bub.keyframe_insert("location", index=2, frame=int(n_frames * 0.52))
        bub.location.z = bz
        bub.keyframe_insert("location", index=2, frame=n_frames)

    # Front glass cutaway pane (framed dark steel rim!)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.235, 0.135))
    front_glass = bpy.context.active_object
    front_glass.scale = (0.86, 0.016, 0.16)
    bpy.ops.object.transform_apply(scale=True)
    front_glass.data.materials.append(tank_glass)

    # 4. Parent Empty for moving inner carrier assembly (moves down cleanly under tire load!)
    carrier_rig = bpy.data.objects.new("CarrierRig", None)
    bpy.context.collection.objects.link(carrier_rig)
    carrier_rig.location = (0, 0, 0)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.02, 0.27))
    body = bpy.context.active_object
    body.scale = (0.68, 0.30, 0.24)
    bpy.ops.object.transform_apply(scale=True)
    add_bevel(body, 0.055, 6)
    body.data.materials.append(cream_body)
    body.parent = carrier_rig

    # Dark rubber dual-lens bezel plate
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.132, 0.275))
    bezel = bpy.context.active_object
    bezel.scale = (0.48, 0.032, 0.185)
    bpy.ops.object.transform_apply(scale=True)
    add_bevel(bezel, 0.045, 5)
    bezel.data.materials.append(rubber_dark)
    bezel.parent = carrier_rig

    # Dual retro-reflective glass lenses + warm internal metallic domes
    for side in (-1, 1):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.088, minor_radius=0.016, major_segments=40, minor_segments=16,
                                         location=(side * 0.125, -0.148, 0.275), rotation=(math.pi / 2, 0, 0))
        ring = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        ring.data.materials.append(steel_brushed)
        ring.parent = carrier_rig

        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=0.080, location=(side * 0.125, -0.136, 0.275))
        lens = bpy.context.active_object
        lens.scale = (1.0, 0.48, 1.0)
        bpy.ops.object.shade_smooth()
        lens.data.materials.append(lens_glass)
        lens.parent = carrier_rig

        bpy.ops.mesh.primitive_uv_sphere_add(segments=36, ring_count=24, radius=0.068, location=(side * 0.125, -0.105, 0.275))
        refl = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        refl.data.materials.append(refl_mat)
        refl.parent = carrier_rig

    # Stainless wiper bar + twin Allen socket bolts mounted across the front face
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.168, 0.365))
    wiper = bpy.context.active_object
    wiper.scale = (0.58, 0.020, 0.018)
    bpy.ops.object.transform_apply(scale=True)
    add_bevel(wiper, 0.004, 2)
    wiper.data.materials.append(steel_brushed)

    for side in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.016, depth=0.028,
                                            location=(side * 0.275, -0.172, 0.365), rotation=(math.pi / 2, 0, 0))
        bolt = bpy.context.active_object
        bpy.ops.object.shade_smooth()
        bolt.data.materials.append(steel_brushed)

    # 5. Overhead rolling treaded car tire compressing the stud!
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.38, depth=0.28,
                                        location=(-1.45, 0.02, 0.78), rotation=(math.pi / 2, 0, 0))
    tire = bpy.context.active_object
    tire.name = "CarTire"
    bpy.ops.object.shade_smooth()
    tire.data.materials.append(rubber_tire)

    # Molded rubber rib tread rings around the tire
    for tx in (-0.09, -0.03, 0.03, 0.09):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.382, minor_radius=0.012, major_segments=48, minor_segments=10,
                                         location=(0, tx, 0), rotation=(0, 0, 0))
        rib = bpy.context.active_object
        rib.data.materials.append(rubber_dark)
        rib.parent = tire

    # Animate tire rolling right across the Cat's Eye stud (compresses carrier down!)
    tire_keys = [
        (1, -1.65, 0.80, 0.0),
        (int(n_frames * 0.28), -1.15, 0.78, 1.4),
        (int(n_frames * 0.50), 0.0, 0.65, 4.4),    # right over the stud — squashing down!
        (int(n_frames * 0.72), 1.25, 0.78, 7.6),
        (n_frames, 1.85, 0.80, 9.2),
    ]
    for f, x, z, rot_z in tire_keys:
        tire.location = (x, 0.02, z)
        tire.rotation_euler = (math.pi / 2, 0, rot_z)
        tire.keyframe_insert("location", frame=f)
        tire.keyframe_insert("rotation_euler", frame=f)

    # Carrier ducks down cleanly as tire passes over, then springs back gleaming!
    for f, dz in [
        (1, 0.0),
        (int(n_frames * 0.36), 0.0),
        (int(n_frames * 0.50), -0.145),
        (int(n_frames * 0.64), 0.015),
        (int(n_frames * 0.72), 0.0),
        (n_frames, 0.0),
    ]:
        carrier_rig.location.z = dz
        carrier_rig.keyframe_insert("location", index=2, frame=f)

    # Reflectors flash brighter right after the tire clears & wiper cleans them!
    bsdf_refl = refl_mat.node_tree.nodes.get("Principled BSDF")
    if bsdf_refl and "Emission Strength" in bsdf_refl.inputs:
        for f, es in [(1, 0.35), (int(n_frames * 0.52), 0.15), (int(n_frames * 0.66), 4.2), (n_frames, 1.8)]:
            bsdf_refl.inputs["Emission Strength"].default_value = es
            bsdf_refl.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)

    # 6. Dramatic Cinematic Lighting (warm headlight key + cool moonlight rim + soft fill)
    def add_area(name, loc, tgt, energy, color, size):
        bpy.ops.object.light_add(type="AREA", location=loc)
        l = bpy.context.active_object
        l.name = name
        l.data.energy = energy
        l.data.color = color
        l.data.size = size
        l.rotation_euler = (tgt - l.location).to_track_quat("-Z", "Y").to_euler()
        return l

    focus_pt = Vector((0, -0.06, 0.25))
    add_area("HeadlightKey", Vector((-1.55, -2.35, 0.85)), focus_pt, 95.0, (1.0, 0.88, 0.68), 0.85)
    add_area("MoonRim", Vector((1.75, 1.95, 2.05)), focus_pt, 55.0, (0.48, 0.72, 1.0), 1.9)
    add_area("SoftFill", Vector((1.35, -1.85, 1.15)), focus_pt, 24.0, (0.82, 0.90, 1.0), 1.6)

    # 7. Locked-on Focus Empty + 3-Shot Cinematic 3D Camera Choreography!
    focus_empty = bpy.data.objects.new("CamFocus", None)
    bpy.context.collection.objects.link(focus_empty)
    focus_empty.location = (0, -0.10, 0.26)

    bpy.ops.object.camera_add(location=(-0.85, -2.35, 0.62))
    cam = bpy.context.active_object
    cam.data.lens = 42
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = focus_empty
    cam.data.dof.aperture_fstop = 4.0
    bpy.context.scene.camera = cam

    cam_keys = [
        # Shot 1: Wide low-angle 3/4 establishing approach showing full stud + wet asphalt road!
        (1,                      (-0.88, -2.42, 0.58)),
        (int(n_frames * 0.28),   (-0.42, -1.95, 0.48)),
        # Shot 2: Tight dynamic orbit right into the cutaway as tire squashes lenses down!
        (int(n_frames * 0.50),   ( 0.16, -1.62, 0.36)),
        # Shot 3: Hero low pullback revealing sparkling clean dual lenses as tire clears!
        (int(n_frames * 0.76),   ( 0.64, -1.92, 0.46)),
        (n_frames,               ( 0.42, -2.18, 0.54)),
    ]
    for f, pos in cam_keys:
        cam.location = pos
        cam.rotation_euler = (focus_pt - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_euler", frame=f)


def main():
    args = parse_args()
    w, h = map(int, args.res.lower().split("x"))
    clear_scene()
    scene = bpy.context.scene
    configure_cycles(scene, w, h, args.fps, args.samples, force_cpu=args.cpu)
    setup_world(scene)
    setup_compositor(scene)
    build_scene(args)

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
