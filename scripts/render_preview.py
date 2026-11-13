"""Render only the exported print meshes, using the scene manifest.

Usage: python scripts/render_preview.py [build/scene.json]
No generated artwork or substitute geometry is used in the product previews.
"""
from __future__ import annotations

import json
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.tools' / 'pythonlibs'))

import numpy as np
import pyvista as pv
import trimesh
from PIL import Image, ImageDraw, ImageFont


OUT = ROOT / 'output'
BG = '#edf3f5'
INK = '#183849'
MUTED = '#627d8a'


def font(size: int, bold: bool = False):
    candidates = [
        Path('C:/Windows/Fonts/msjhbd.ttc' if bold else 'C:/Windows/Fonts/msjh.ttc'),
        Path('C:/Windows/Fonts/arialbd.ttf' if bold else 'C:/Windows/Fonts/arial.ttf'),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def load_scene(path: Path):
    scene = json.loads(path.read_text(encoding='utf-8'))
    result = []
    for item in scene['assemblies']:
        parts = []
        for part in item['parts']:
            part_path = Path(part['file'])
            if not part_path.is_absolute():
                part_path = ROOT / part_path
            mesh = pv.read(str(part_path))
            if not isinstance(mesh, pv.PolyData):
                mesh = mesh.extract_surface()
            parts.append({**part, 'mesh': mesh})
        result.append({**item, 'parts': parts})
    return result


def transformed_parts(assemblies, for_preview=True):
    result = []
    for i, assembly in enumerate(assemblies):
        transform = np.array(assembly.get('preview_transform', np.eye(4)), dtype=float)
        if for_preview and i and 'preview_transform' not in assembly:
            transform[0, 3] = 85.0
        if (for_preview and assembly['name'] == 'Heart_Mallet'
                and 'preview_transform' not in assembly):
            # The print face (+z) must face the viewer (-y) in the display pose.
            # This is a rigid presentation transform; print meshes are untouched.
            tilt = np.deg2rad(-12.6)
            transform = np.array([
                [-np.cos(tilt), np.sin(tilt), 0, 100],
                [0, 0, -1, 0],
                [-np.sin(tilt), -np.cos(tilt), 0, 151],
                [0, 0, 0, 1],
            ])
            all_points = np.vstack([part['mesh'].points for part in assembly['parts']])
            transformed_z = all_points @ transform[2, :3] + transform[2, 3]
            transform[2, 3] -= transformed_z.min()
        if not for_preview:
            transform = np.eye(4)
        for part in assembly['parts']:
            mesh = part['mesh'].copy(deep=True)
            mesh.transform(transform, inplace=True)
            result.append({**part, 'mesh': mesh})
    return result


def render(parts, direction, size=(1700, 1250), floor=True, zoom=1.0):
    bounds = np.array([part['mesh'].bounds for part in parts])
    low = bounds[:, [0, 2, 4]].min(axis=0)
    high = bounds[:, [1, 3, 5]].max(axis=0)
    center = (low + high) / 2
    extent = max(high - low)
    p = pv.Plotter(off_screen=True, window_size=size, lighting='three lights')
    p.set_background(BG)
    p.enable_anti_aliasing('ssaa')
    for part in parts:
        # Angle-weighted vertex normals avoid shading streaks on skinny Boolean
        # triangles while preserving all exported vertices and surface geometry.
        surface = part['mesh'].compute_normals(split_vertices=True, feature_angle=35)
        tri = trimesh.Trimesh(vertices=np.asarray(surface.points),
                              faces=surface.faces.reshape(-1, 4)[:, 1:], process=False)
        surface.point_data['Normals'] = np.asarray(tri.vertex_normals, dtype=np.float32)
        p.add_mesh(
            surface, color=part.get('color', '#62bde4'),
            smooth_shading=True, split_sharp_edges=False,
            feature_angle=35, show_edges=False,
            ambient=0.35, diffuse=0.65, specular=0.12,
            specular_power=40,
        )
    if floor:
        pad = extent * 4
        p.add_mesh(
            pv.Plane(center=(center[0], center[1], low[2] - 0.15),
                     direction=(0, 0, 1), i_size=pad, j_size=pad),
            color=BG, lighting=False, smooth_shading=False,
        )
    p.enable_ssao(radius=7, bias=0.2, kernel_size=64, blur=True)
    direction = np.asarray(direction, dtype=float)
    direction /= np.linalg.norm(direction)
    eye = center + direction * extent * 4
    p.camera_position = [eye, center, (0, 0, 1)]
    p.enable_parallel_projection()
    # Fit just the product, ignoring the oversized shadow-receiving plane.
    p.reset_camera(bounds=(low[0], high[0], low[1], high[1], low[2], high[2]))
    p.camera.zoom(zoom)
    pixels = p.screenshot(return_img=True)
    p.close()
    return Image.fromarray(pixels)


def title(draw, text, xy, size=48):
    draw.text(xy, text, font=font(size, True), fill=INK)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('scene', nargs='?', type=Path, default=ROOT / 'build' / 'scene.json')
    parser.add_argument('--skip-hero', action='store_true', help='Refresh technical views without replacing the Cycles hero')
    args = parser.parse_args()
    assemblies = load_scene(args.scene)
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.skip_hero:
        hero = render(transformed_parts(assemblies), (-0.42, -1, 0.50), (1800, 1270), zoom=1.06)
        card = Image.new('RGB', (1800, 1450), BG)
        card.paste(hero, (0, 130))
        draw = ImageDraw.Draw(card)
        title(draw, '咖波木魚', (92, 46), 58)
        draw.text((96, 120), '木魚本體 ＋ 愛心敲棒', font=font(27), fill=MUTED)
        draw.text((96, 1377), '實際列印網格預覽  ·  單位 mm', font=font(25), fill=MUTED)
        card.save(OUT / 'preview.png')

    body = transformed_parts([assemblies[0]], for_preview=False)
    view_card = Image.new('RGB', (2250, 970), BG)
    view_draw = ImageDraw.Draw(view_card)
    title(view_draw, '造型與開口', (65, 40), 45)
    views = [('正面', (0, -1, 0.14)), ('側面', (1, 0, 0.14)), ('背面', (0, 1, 0.14))]
    for index, (label, direction) in enumerate(views):
        view = render(body, direction, (750, 740), floor=True, zoom=1.03)
        view_card.paste(view, (index * 750, 132))
        view_draw.text((index * 750 + 327, 878), label, font=font(32, True), fill=INK)
    view_card.save(OUT / 'views.png')

    section_path = ROOT / 'build' / 'section.ply'
    if section_path.exists():
        section = pv.read(str(section_path))
        section_image = render([{'mesh': section, 'color': '#58C4E8'}],
                               (0.12, 1, 0.25), (1600, 1200), floor=False, zoom=1.03)
        section_card = Image.new('RGB', (1600, 1410), BG)
        section_card.paste(section_image, (0, 150))
        section_draw = ImageDraw.Draw(section_card)
        title(section_draw, '中空結構剖面', (80, 42), 50)
        section_draw.text((84, 115), '從背面觀看保留的前半部網格', font=font(27), fill=MUTED)
        section_draw.text((84, 1345), '可見內腔、前方共鳴開口與底部清理孔', font=font(27), fill=MUTED)
        section_card.save(OUT / 'cutaway.png')
    print(json.dumps({'preview': None if args.skip_hero else str(OUT / 'preview.png'), 'views': str(OUT / 'views.png'),
                      'cutaway': str(OUT / 'cutaway.png')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
