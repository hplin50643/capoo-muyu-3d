"""Independent x=0 symmetry checks of actual exported meshes, excluding blood."""
from pathlib import Path
import argparse, hashlib, json, sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np
import trimesh
import vtk
from scipy.spatial import cKDTree

def load(path):
    return trimesh.load_mesh(path,process=True)

def implicit(mesh):
    pts=vtk.vtkPoints();pts.SetDataTypeToDouble()
    for p in mesh.vertices: pts.InsertNextPoint(*p)
    cells=vtk.vtkCellArray()
    for f in mesh.faces:
        cells.InsertNextCell(3)
        for i in f: cells.InsertCellPoint(int(i))
    data=vtk.vtkPolyData();data.SetPoints(pts);data.SetPolys(cells)
    distance=vtk.vtkImplicitPolyDataDistance();distance.SetInput(data)
    return distance

def in_box(points,bounds):
    return np.all((points>=bounds[0])&(points<=bounds[1]),axis=1)

def inspect(path,excluded_boxes=(),tolerance=.01):
    mesh=load(path);distance=implicit(mesh)
    # All vertices plus every triangle centroid cover curvature and flat faces.
    points=np.vstack([mesh.vertices,mesh.triangles_center])
    keep=np.ones(len(points),dtype=bool)
    for b in excluded_boxes: keep&=~in_box(points,b)
    tested=points[keep].copy();tested[:,0]*=-1
    errors=np.array([abs(distance.EvaluateFunction(p)) for p in tested])
    reflected_vertices=mesh.vertices*np.array([-1,1,1])
    vd=cKDTree(mesh.vertices).query(reflected_vertices)[0]
    q=np.quantile(errors,[.5,.95,.99,1])
    return {'file':str(path.relative_to(ROOT)),
        'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'mesh_vertices':len(mesh.vertices),'mesh_triangles':len(mesh.faces),
        'watertight':bool(mesh.is_watertight),
        'tested_vertices_and_triangle_centroids':len(tested),
        'excluded_sample_count':int((~keep).sum()),
        'reflected_surface_distance_p50_p95_p99_max_mm':q.tolist(),
        'worst_reflected_sample_xyz_mm':tested[int(np.argmax(errors))].tolist(),
        'max_reflected_vertex_to_vertex_distance_mm':float(vd.max()),
        'surface_distance_tolerance_mm':tolerance,
        'passed':bool(q[-1]<=tolerance and mesh.is_watertight)}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--report',default='output/bilateral_symmetry_v5.json')
    parser.add_argument('--enforce',action='store_true')
    args=parser.parse_args()
    pinkpath=ROOT/'output/color_parts/Tongue_Drop_Pink.stl'
    pink=load(pinkpath)
    # Exclude both the intentional blood region and its reflected counterpart,
    # with 0.5 mm margin for float conversion and surface-following boundaries.
    boxes=[]
    for component in pink.split(only_watertight=False):
        b=component.bounds.copy()+np.array([[-.5,-.5,-.5],[.5,.5,.5]])
        boxes.append(b)
        mirrored=b.copy();mirrored[:,0]=-b[::-1,0];boxes.append(mirrored)
    targets={
        'body_without_blood':ROOT/'build/symmetry/Body_Without_Blood.stl',
        'black_eyes_and_mouth':ROOT/'output/color_parts/Eyes_Mouth_Black.stl',
        'complete_mallet':ROOT/'output/STL/Heart_Mallet.stl',
        'heart_pink':ROOT/'output/color_parts/Heart_Pink.stl',
        'handle_wood':ROOT/'output/color_parts/Handle_Wood.stl',
        'mallet_smile_white':ROOT/'output/color_parts/Smile_White.stl',
        'bottom_cap':ROOT/'output/STL/Bottom_Cap.stl',
    }
    checks={name:inspect(path) for name,path in targets.items() if path.exists()}
    checks['delivered_body_outside_blood']=inspect(ROOT/'output/STL/Capoo_Body.stl',boxes)
    checks['blue_material_outside_blood']=inspect(ROOT/'output/color_parts/Body_Blue.stl',boxes)
    missing=[name for name,path in targets.items() if not path.exists()]
    report={'revision':'bilateral_symmetry_readback',
        'symmetry_plane':'x = 0 mm in each local assembly coordinate system',
        'method':'Reflect every vertex and triangle centroid over x=0; measure absolute closest distance to actual read-back triangle surface using VTK. Vertex-to-vertex distances are diagnostic only: triangulations can differ on the same surface.',
        'intentional_exception':'Mouth-corner blood patch and its separate drop, including their material recesses in blue.',
        'blood_source_sha256':hashlib.sha256(pinkpath.read_bytes()).hexdigest(),
        'blood_exclusion_boxes_mm':[b.tolist() for b in boxes],
        'missing_required_meshes':missing,'checks':checks,
        'passed':not missing and all(v['passed'] for v in checks.values())}
    dest=ROOT/args.report;dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'missing':missing,'max_surface_errors_mm':{k:v['reflected_surface_distance_p50_p95_p99_max_mm'][-1] for k,v in checks.items()}},indent=2))
    if args.enforce: assert report['passed'],'See symmetry report for failed checks.'

if __name__=='__main__':main()
