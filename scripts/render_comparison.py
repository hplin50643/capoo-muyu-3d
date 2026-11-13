"""Side-by-side visual review against the two supplied photographs.

Only the Capoo body is rendered. Photographs are cropped/resized without
retouching, and each model view is scaled by the photographed body's width.
All camera settings are approximate because source calibration is unavailable.
"""
from pathlib import Path
import sys
import argparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.tools' / 'pythonlibs'))

import numpy as np
import pyvista as pv
import trimesh
from PIL import Image, ImageDraw
from render_preview import load_scene, transformed_parts, font

BG = '#f2f5f7'
INK = '#193a4b'
MUTED = '#587382'


def model_image(parts, yaw, elevation, roll):
    bounds = np.array([p['mesh'].bounds for p in parts])
    lo, hi = bounds[:, [0, 2, 4]].min(0), bounds[:, [1, 3, 5]].max(0)
    center = (lo + hi) / 2
    plotter = pv.Plotter(off_screen=True, window_size=(1400, 1400), lighting='three lights')
    plotter.set_background(BG)
    plotter.enable_anti_aliasing('ssaa')
    for part in parts:
        mesh = part['mesh'].compute_normals(split_vertices=True, feature_angle=35)
        tri = trimesh.Trimesh(mesh.points, mesh.faces.reshape(-1, 4)[:, 1:], process=False)
        mesh.point_data['Normals'] = np.asarray(tri.vertex_normals, dtype=np.float32)
        plotter.add_mesh(mesh, color=part['color'], smooth_shading=True,
                         split_sharp_edges=False, ambient=.28, diffuse=.72,
                         specular=.18, specular_power=40)
    plotter.enable_ssao(radius=14, bias=.2, kernel_size=64, blur=True)
    az, el = np.deg2rad([yaw, elevation])
    direction = np.array([np.sin(az)*np.cos(el), -np.cos(az)*np.cos(el), np.sin(el)])
    plotter.camera_position = [center + direction * 450, center, (0, 0, 1)]
    plotter.enable_parallel_projection()
    plotter.reset_camera(bounds=(lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]))
    pixels = plotter.screenshot(transparent_background=True, return_img=True)
    plotter.close()
    image = Image.fromarray(pixels)
    if roll:
        image = image.rotate(-roll, resample=Image.Resampling.BICUBIC, expand=True)
    alpha = np.asarray(image.getchannel('A'))
    ys, xs = np.nonzero(alpha > 20)
    return image.crop((int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1))


def reference_crop(filename, crop):
    return Image.open(ROOT / filename).convert('RGB').crop(crop)


def rendered_image(path, roll=0):
    """Load a transparent Cycles view, applying only the declared image roll."""
    image = Image.open(path).convert('RGBA')
    if roll:
        image = image.rotate(-roll, resample=Image.Resampling.BICUBIC, expand=True)
    alpha = np.asarray(image.getchannel('A'))
    ys, xs = np.nonzero(alpha > 20)
    if not len(xs):
        raise ValueError(f'No visible geometry in {path}')
    return image.crop((int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1))


def pair(canvas, top, photo, photo_body_bbox, model, label, camera_label):
    """Fit photo to 870px wide; scale model to same measured body width."""
    draw = ImageDraw.Draw(canvas)
    x_left, x_right = 45, 985
    width = 870
    scale = width / photo.width
    resized = photo.resize((width, round(photo.height * scale)), Image.Resampling.LANCZOS)
    image_top = top + 67
    canvas.paste(resized, (x_left, image_top))
    left, upper, right, lower = [v * scale for v in photo_body_bbox]
    body_width = right - left
    body_bottom = image_top + lower
    model = model.resize((round(body_width), round(model.height * body_width / model.width)),
                         Image.Resampling.LANCZOS)
    model_x = round(x_right + (left + right) / 2 - model.width / 2)
    model_y = round(body_bottom - model.height)
    canvas.paste(model, (model_x, model_y), model)
    draw.text((x_left, top), f'參考照片 {label}', font=font(30, True), fill=INK)
    draw.text((x_right, top), f'目前模型 · {label} 視角', font=font(30, True), fill=INK)
    draw.text((x_right, top + 40), camera_label, font=font(20), fill=MUTED)
    # A thin shared baseline makes height/shape differences inspectable.
    baseline_y = round(body_bottom + 13)
    for x in (x_left, x_right):
        draw.line((x, baseline_y, x + width, baseline_y), fill='#b5c7d0', width=2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--label', default='候選模型')
    parser.add_argument('--scene', type=Path, default=ROOT / 'build' / 'scene.json')
    parser.add_argument('--out', type=Path, default=ROOT / 'output' / 'reference_comparison.png')
    parser.add_argument('--a-image', type=Path, help='Transparent render at the declared A yaw/elevation, without roll')
    parser.add_argument('--b-image', type=Path, help='Transparent render at the declared B yaw/elevation, without roll')
    parser.add_argument('--a-yaw', type=float, default=-20)
    parser.add_argument('--a-elevation', type=float, default=20)
    parser.add_argument('--a-roll', type=float, default=0)
    parser.add_argument('--b-yaw', type=float, default=12)
    parser.add_argument('--b-elevation', type=float, default=15)
    parser.add_argument('--b-roll', type=float, default=8)
    args = parser.parse_args()
    body = None
    if not (args.a_image and args.b_image):
        assemblies = load_scene(args.scene)
        body = transformed_parts([assembly for assembly in assemblies
                                  if assembly['name'] in ('Capoo_Body', 'Bottom_Cap')],
                                 for_preview=False)
    a = rendered_image(args.a_image, args.a_roll) if args.a_image else model_image(body, args.a_yaw, args.a_elevation, args.a_roll)
    b = rendered_image(args.b_image, args.b_roll) if args.b_image else model_image(body, args.b_yaw, args.b_elevation, args.b_roll)
    # Bounds are measured from the supplied photos; no content is retouched.
    # Photo A's heart partially occludes an ear; that source occlusion remains.
    photo_a = reference_crop('scimgn2QXCx.webp', (1650, 880, 4250, 3440))
    photo_b = reference_crop('20261110product00448..jpg', (460, 1140, 1370, 2110))
    canvas = Image.new('RGB', (1900, 2280), BG)
    draw = ImageDraw.Draw(canvas)
    draw.text((45, 35), '參考外觀逐項對照', font=font(45, True), fill=INK)
    draw.text((47, 100), args.label + '  ·  相同物件寬度對齊  ·  視角為估計值', font=font(23), fill=MUTED)
    pair(canvas, 164, photo_a, (112.5, 157.5, 2487.5, 2470), a, 'A',
         f'yaw {args.a_yaw:g}° / elevation {args.a_elevation:g}° / roll {args.a_roll:g}°')
    pair(canvas, 1195, photo_b, (18, 18, 900, 938), b, 'B',
         f'yaw {args.b_yaw:g}° / elevation {args.b_elevation:g}° / roll {args.b_roll:g}°')
    draw.text((47, 2203), '照片保留原始遮擋；模型僅顯示木魚本體。未將照片紋理貼到模型。',
              font=font(24), fill=MUTED)
    out = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    print(out)


if __name__ == '__main__':
    main()
