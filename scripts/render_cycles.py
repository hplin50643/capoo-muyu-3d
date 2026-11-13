"""Physically lit Cycles preview of the exact exported print meshes.

Run with Python 3.13 and official bpy installed under .tools/blenderlibs:
  python scripts/render_cycles.py --output build/cycles_candidate.png
  python scripts/render_cycles.py --hero --output build/cycles_hero.png

Only rigid presentation transforms, unit scaling, and shading normals change.
No subdivision, bevel modifier, mesh smoothing, or replacement geometry is used.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".tools/pythonlibs"))
sys.path.insert(0, str(ROOT / ".tools/blenderlibs"))
import bpy
import numpy as np
import trimesh
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view


def srgb(value):
    return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4


def material(name, hex_color, roughness=.26):
    rgb = [srgb(int(hex_color[i:i+2], 16) / 255) for i in (1, 3, 5)]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    principled = mat.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = (*rgb, 1)
    ink = "black" in name.lower()
    principled.inputs["Roughness"].default_value = .50 if ink else roughness
    principled.inputs["IOR"].default_value = 1.46
    principled.inputs["Specular IOR Level"].default_value = .12 if ink else .32
    return mat


def smooth_loop_normals(vertices, faces, crease=30):
    """Angle-weighted loop normals, preserving geometric creases.

    Corner normals are shared by each edge-connected smooth face fan. Only
    adjacent faces whose dihedral is below the crease threshold join a fan.
    This avoids face-dependent averaging boundaries and never moves vertices.
    """
    tri = vertices[faces]
    cross = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    unit = cross / np.maximum(np.linalg.norm(cross, axis=1, keepdims=True), 1e-20)
    angles = []
    for i in range(3):
        a = tri[:, (i+1)%3]-tri[:, i]
        b = tri[:, (i+2)%3]-tri[:, i]
        cosine = np.einsum("ij,ij->i", a, b) / np.maximum(np.linalg.norm(a, axis=1)*np.linalg.norm(b, axis=1), 1e-20)
        angles.append(np.arccos(np.clip(cosine, -1, 1)))
    angles = np.stack(angles, axis=1).reshape(-1)
    corner_faces = np.repeat(np.arange(len(faces)), 3)
    flat = faces.reshape(-1)
    order = np.argsort(flat)
    boundaries = np.r_[0, np.flatnonzero(np.diff(flat[order]))+1, len(order)]
    result = np.zeros((len(flat), 3), dtype=np.float64)
    cutoff = math.cos(math.radians(crease))
    for start, end in zip(boundaries[:-1], boundaries[1:]):
        ids = order[start:end]
        face_ids = corner_faces[ids]
        normals = unit[face_ids]
        vertex = flat[ids[0]]
        parents = list(range(len(ids)))
        def find(index):
            while parents[index] != index:
                parents[index] = parents[parents[index]]
                index = parents[index]
            return index
        edge_faces = {}
        for local, face_id in enumerate(face_ids):
            for other in faces[face_id]:
                if other != vertex:
                    edge_faces.setdefault(int(other), []).append(local)
        for neighbors in edge_faces.values():
            for i in range(len(neighbors)):
                for j in range(i+1, len(neighbors)):
                    left, right = neighbors[i], neighbors[j]
                    if np.dot(normals[left], normals[right]) > cutoff:
                        parents[find(right)] = find(left)
        groups = {}
        for local in range(len(ids)):
            groups.setdefault(find(local), []).append(local)
        for group in groups.values():
            local = np.asarray(group)
            weighted = (normals[local] * angles[ids[local], None]).sum(axis=0)
            result[ids[local]] = weighted / max(np.linalg.norm(weighted), 1e-20)
    return result


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat('-Z', 'Y').to_euler()


def area(name, location, target, power, size, color=(1, 1, 1)):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.shape, data.size, data.color = power, "DISK", size, color
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    aim(obj, target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", type=Path, default=ROOT / "build/scene.json")
    parser.add_argument("--output", type=Path, default=ROOT / "build/cycles_candidate.png")
    parser.add_argument("--hero", action="store_true")
    parser.add_argument("--yaw", type=float, default=-18)
    parser.add_argument("--elevation", type=float, default=20)
    parser.add_argument("--samples", type=int, default=48)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=1200)
    parser.add_argument("--view-transform", choices=["Standard", "AgX"], default="Standard")
    parser.add_argument("--exposure", type=float, default=-.25)
    parser.add_argument("--key-power", type=float, default=1.5,
                        help="Key softbox watts normalized to a 100 mm object extent")
    parser.add_argument("--transparent", action="store_true")
    parser.add_argument("--save-blend", action="store_true")
    parser.add_argument("--fit-camera", type=Path, help="Landmark-fit JSON; preserves its full pixel projection")
    parser.add_argument("--fit-view", choices=["a", "b", "c"])
    parser.add_argument("--fit-scale", type=float, default=1.5, help="Supersampling relative to reference crop pixels")
    args = parser.parse_args()
    fitted = None
    if args.fit_camera:
        if args.hero or not args.fit_view:
            parser.error("--fit-camera requires --fit-view and a body-only render")
        fit_report = json.loads(args.fit_camera.read_text(encoding="utf-8"))
        fitted = fit_report["results"][args.fit_view][fit_report["selected_model"]]
        if fitted["parameters"]["inverse_distance_per_mm"] > 1e-7:
            parser.error("Full-pixel fitted renderer currently supports orthographic fits")
        args.yaw = fitted["parameters"]["yaw"]
        args.elevation = fitted["parameters"]["elevation"]
        image_sizes = fit_report.get("reference_image_sizes", {"a": (1040, 1024), "b": (910, 970)})
        crop_width, crop_height = image_sizes[args.fit_view]
        args.width, args.height = round(crop_width*args.fit_scale), round(crop_height*args.fit_scale)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.render.resolution_x, scene.render.resolution_y = args.width, args.height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = args.transparent
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 8
    scene.view_settings.view_transform = args.view_transform
    scene.view_settings.look = "None" if args.view_transform == "Standard" else "AgX - Medium High Contrast"
    scene.view_settings.exposure = args.exposure
    scene.world = bpy.data.worlds.new("Quiet studio")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (.72, .77, .81, 1)
    background.inputs["Strength"].default_value = .13
    scene.unit_settings.system = "METRIC"
    manifest = json.loads(args.scene.read_text(encoding="utf-8"))
    records, all_vertices = [], []
    for assembly in manifest["assemblies"]:
        if not args.hero and assembly["name"] not in ("Capoo_Body", "Bottom_Cap"):
            continue
        transform = np.array(assembly.get("preview_transform", np.eye(4)) if args.hero else np.eye(4))
        for part in assembly["parts"]:
            path = ROOT / part["file"]
            tm = trimesh.load(path, force="mesh", process=False)
            vertices, faces = np.asarray(tm.vertices), np.asarray(tm.faces)
            posed = vertices @ transform[:3, :3].T + transform[:3, 3]
            # Physical millimetres to metres; geometry topology is unchanged.
            posed = posed * .001
            normals = smooth_loop_normals(posed, faces)
            mesh = bpy.data.meshes.new(part["name"])
            mesh.from_pydata(posed.tolist(), [], faces.tolist())
            mesh.update()
            mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
            mesh.normals_split_custom_set(normals.tolist())
            obj = bpy.data.objects.new(part["name"], mesh)
            bpy.context.collection.objects.link(obj)
            obj.data.materials.append(material(part["name"]+" Material", part["color"]))
            all_vertices.append(posed)
            records.append({"name": part["name"], "file": str(path.relative_to(ROOT)),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "vertices": len(vertices), "triangles": len(faces),
                "rigid_preview_transform": transform.tolist()})
    points = np.concatenate(all_vertices)
    lo, hi = points.min(axis=0), points.max(axis=0)
    center = (lo + hi) / 2
    span = float(max(hi - lo))
    if not args.transparent:
        bpy.ops.mesh.primitive_plane_add(size=span*200, location=(center[0], center[1], lo[2]-.0003))
        bpy.context.object.name = "Studio floor, render only"
        bpy.context.object.data.materials.append(material("Studio pale gray", "#DCE1E4", .80))
    camera_data = bpy.data.cameras.new("Photo comparison camera")
    camera = bpy.data.objects.new("Photo comparison camera", camera_data)
    bpy.context.collection.objects.link(camera)
    yaw, elev = math.radians(args.yaw), math.radians(args.elevation)
    direction = np.array([math.sin(yaw)*math.cos(elev), -math.cos(yaw)*math.cos(elev), math.sin(elev)])
    camera.location = center + direction * span * 5
    aim(camera, center)
    camera_data.type = "ORTHO"
    rotation = np.array(camera.rotation_euler.to_matrix())
    projected = (points-center) @ rotation
    horizontal, vertical = np.ptp(projected[:, 0]), np.ptp(projected[:, 1])
    camera_data.ortho_scale = float(max(vertical, horizontal/(args.width/args.height))/.80)
    camera_data.clip_start, camera_data.clip_end = .0001, 100
    scene.camera = camera
    if fitted:
        p = fitted["parameters"]
        target = np.array(fitted["target_mm"])*.001
        camera.location = target + direction*span*5
        aim(camera, target)
        rotation = camera.rotation_euler.to_matrix() @ Matrix.Rotation(math.radians(p["roll"]), 3, "Z")
        camera.rotation_euler = rotation.to_euler()
        right, up = np.array(rotation)[:, 0], np.array(rotation)[:, 1]
        camera_data.ortho_scale = 1.0
        bpy.context.view_layer.update()
        # Query Blender's own sensor/aspect convention instead of assuming
        # ortho_scale is a vertical or horizontal extent.
        probe0 = world_to_camera_view(scene, camera, Vector(target))
        probe1 = world_to_camera_view(scene, camera, Vector(target+right*.001))
        requested_scale = p["pixels_per_mm_at_target"]*args.fit_scale
        camera_data.ortho_scale = (probe1.x-probe0.x)*args.width/requested_scale
        tx, ty = p["translation_x"]*args.fit_scale, p["translation_y"]*args.fit_scale
        displacement = (right*(args.width/2-tx)+up*(ty-args.height/2))/requested_scale*.001
        camera.location = np.array(camera.location)+displacement
        bpy.context.view_layer.update()
        projection_check = []
        for name, xyz in fit_report["fixed_face_xyz_mm"].items():
            uv = world_to_camera_view(scene, camera, Vector(np.array(xyz)*.001))
            projected = np.array([uv.x*args.width, (1-uv.y)*args.height])/args.fit_scale
            expected = next(v["predicted"] for v in fitted["landmarks"] if v["name"] == name)
            error = float(np.linalg.norm(projected-np.array(expected)))
            projection_check.append({"name": name, "camera_pixels": projected.tolist(), "analytic_error_pixels": error})
        if max(item["analytic_error_pixels"] for item in projection_check) > .05:
            raise RuntimeError("Fitted camera pixel mapping did not reproduce the analytic fit")
    c = center
    light_scale = (span / .1) ** 2
    area("Large softbox key", c+span*np.array([-1.6, -2.2, 2.9]), c, args.key_power*light_scale, span*2.4, (1.0,.97,.93))
    area("Soft frontal fill", c+span*np.array([2.0, -1.0, 1.3]), c, .38*light_scale, span*2.3, (.91,.96,1.0))
    area("Upper rim", c+span*np.array([.7, 1.5, 2.5]), c, 1.0*light_scale, span*1.8)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(args.output.resolve())
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(args.output.with_suffix(".blend").resolve()))
    print("CYCLES_RENDER_START", flush=True)
    bpy.ops.render.render(write_still=True)
    report = {"renderer": "Blender " + bpy.app.version_string + " / Cycles CPU", "samples": args.samples,
        "geometry_modified": False, "shading": "angle-weighted custom loop normals in edge-connected smooth fans; 30-degree crease", "hero": args.hero,
        "color_management": {"view_transform": args.view_transform, "exposure": args.exposure,
                             "key_power_w_per_100mm_extent": args.key_power,
                             "black_roughness": .50, "black_specular_ior_level": .12, "shell_roughness": .26},
        "view": {"yaw_degrees": args.yaw, "elevation_degrees": args.elevation, "projection": "orthographic"},
        "source_parts": records, "output": str(args.output)}
    if fitted:
        report["view"].update({"roll_degrees": fitted["parameters"]["roll"], "fitted_projection": fitted,
                              "reference_view": args.fit_view, "fit_supersampling": args.fit_scale,
                              "pixel_mapping_validation": projection_check})
    args.output.with_suffix(".json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("RENDER_COMPLETE " + str(args.output), flush=True)


if __name__ == "__main__":
    main()
