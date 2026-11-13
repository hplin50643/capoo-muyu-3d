"""Compare actual v5/v6 STL horizontal outlines at the ear/body shoulders.

The profile uses the outermost x coordinates of mesh-plane intersection
segments, not the author's implicit field or a rendered silhouette.
"""
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import argparse, hashlib, json, sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np
import trimesh

LEVELS=[50,55,60,65,70,75,83,89,93]
SHOULDER_LEVELS=np.arange(50.,76.,1.)
NOISE_ALLOWANCE_MM=.03

def outline_at(mesh,z):
    segments=trimesh.intersections.mesh_plane(
        mesh,plane_normal=[0,0,1],plane_origin=[0,0,float(z)])
    assert len(segments),f'No horizontal section at z={z}'
    points=segments.reshape(-1,3)
    xmin=float(points[:,0].min());xmax=float(points[:,0].max())
    return {'z_mm':float(z),'left_x_mm':xmin,'right_x_mm':xmax,
            'max_abs_x_mm':max(-xmin,xmax),'width_mm':xmax-xmin,
            'intersection_segments':len(segments)}

def profile(mesh):
    rows=[outline_at(mesh,z) for z in LEVELS]
    dense=[outline_at(mesh,z) for z in SHOULDER_LEVELS]
    coarse=np.array([row['max_abs_x_mm'] for row in rows[:6]])
    fine=np.array([row['max_abs_x_mm'] for row in dense])
    # Equal 5 mm intervals: a convex shoulder has increasingly negative
    # width changes as it rises. Retain a 0.03 mm tessellation allowance.
    steps=np.diff(coarse)
    second=np.diff(steps)
    return {'table':rows,'shoulder_1mm_samples':dense,
            'overall_width_mm':float(mesh.extents[0]),
            'overall_height_mm':float(mesh.extents[2]),
            'coarse_outward_changes_per_5mm_mm':steps.tolist(),
            'coarse_second_differences_mm':second.tolist(),
            'max_outward_change_per_1mm_mm':float(np.diff(fine).max()),
            'inward_taper_z50_to_z75_mm':float(coarse[0]-coarse[-1]),
            'monotonically_recedes_within_mesh_tolerance':bool(np.diff(fine).max()<=NOISE_ALLOWANCE_MM),
            'convex_shoulder_within_mesh_tolerance':bool(second.max()<=NOISE_ALLOWANCE_MM)}

def main():
    ap=argparse.ArgumentParser()
    old_archive=ROOT/'revisions/v5/Capoo_Muyu_Print_Package_v5.zip'
    if not old_archive.exists():
        old_archive=ROOT/'output/Capoo_Muyu_Print_Package_v5.zip'
    ap.add_argument('--old-archive',type=Path,default=old_archive)
    ap.add_argument('--new-stl',type=Path,default=ROOT/'output/STL/Capoo_Body.stl')
    ap.add_argument('--report',type=Path,default=ROOT/'output/ear_profile_v6.json')
    args=ap.parse_args()
    member='STL/Capoo_Body.stl'
    with ZipFile(args.old_archive) as z:old_bytes=z.read(member)
    new_bytes=args.new_stl.read_bytes()
    old=trimesh.load_mesh(BytesIO(old_bytes),file_type='stl',process=True)
    new=trimesh.load_mesh(BytesIO(new_bytes),file_type='stl',process=True)
    previous=profile(old);current=profile(new)
    checks={
        'actual_new_stl_watertight':bool(new.is_watertight),
        'nominal_100mm_width_within_0_1mm':bool(abs(current['overall_width_mm']-100)<=.1),
        'shoulder_recedes_upward':current['monotonically_recedes_within_mesh_tolerance'],
        'shoulder_convexity':current['convex_shoulder_within_mesh_tolerance'],
        'taper_improved_over_v5_by_at_least_0_5mm':bool(current['inward_taper_z50_to_z75_mm']>=previous['inward_taper_z50_to_z75_mm']+.5),
    }
    report={'revision':'v6_curved_ear_body_transition',
        'source_path':args.new_stl.relative_to(ROOT).as_posix(),
        'source_sha256':hashlib.sha256(new_bytes).hexdigest(),
        'method':'Read back both STL triangle meshes; intersect horizontal planes and take the outermost absolute x of all intersection-segment endpoints. Sample z=50..75 every 1 mm, plus the listed upper-ear sections. Blood and facial details lie inside these outermost bounds.',
        'scope':'Front outline x(z), including all y depths. This checks shoulder curvature; it is not a claim of an exact 3D match to the reference photograph.',
        'tessellation_noise_allowance_mm':NOISE_ALLOWANCE_MM,
        'convexity_basis':'Second differences of max|x| at equal 5 mm shoulder intervals must be <=0.03 mm; values below zero indicate a convex outer shoulder.',
        'old_source':{'archive':str(args.old_archive.relative_to(ROOT)),'member':member,'stl_sha256':hashlib.sha256(old_bytes).hexdigest()},
        'new_source':{'file':str(args.new_stl.relative_to(ROOT)),'stl_sha256':hashlib.sha256(new_bytes).hexdigest()},
        'old_v5':previous,'new_v6':current,'checks':checks,'passed':all(checks.values())}
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'checks':checks,
        'old_inward_taper_mm':previous['inward_taper_z50_to_z75_mm'],
        'new_inward_taper_mm':current['inward_taper_z50_to_z75_mm'],
        'new_second_differences_mm':current['coarse_second_differences_mm'],
        'new_width_mm':current['overall_width_mm']},indent=2))
    assert report['passed'],'See ear_profile_v6.json for failed actual-STL profile checks.'

if __name__=='__main__':main()
