"""Independent read-back QA of the delivered geometry, not generator assertions."""
from pathlib import Path
import json, sys, itertools, xml.etree.ElementTree as ET
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
import numpy as np
import trimesh
import manifold3d as mf
from lib3mf import get_wrapper

def solid(mesh):
    return mf.Manifold(mf.Mesh64(np.ascontiguousarray(mesh.vertices,dtype=np.float64), np.ascontiguousarray(mesh.faces,dtype=np.uint64)))

def inspect(mesh):
    counts=np.bincount(mesh.edges_unique_inverse)
    return {'watertight':bool(mesh.is_watertight),'consistent_winding':bool(mesh.is_winding_consistent),
            'components':len(mesh.split(only_watertight=False)),'volume_mm3':float(mesh.volume),
            'vertices':len(mesh.vertices),'triangles':len(mesh.faces),
            'non_two_manifold_edges':int(np.count_nonzero(counts!=2)),
            'triangles_area_below_1e_10_mm2':int(np.count_nonzero(mesh.area_faces<1e-10)),
            'min_triangle_area_mm2':float(mesh.area_faces.min()),'bounds_mm':mesh.bounds.tolist()}

def hits(m,a,b): return [list(h.position) for h in m.ray_cast(a,b)]

def main():
    report={'basis':'Read-back of STL triangles and XML geometry from the delivered 3MF; no physical printing or slicer simulation performed.'}
    stls={}
    loaded={}
    for p in sorted((ROOT/'output').glob('**/*.stl')):
        mesh=trimesh.load_mesh(p,process=True)
        stls[str(p.relative_to(ROOT/'output'))]=inspect(mesh)
        loaded[p.stem]=mesh
    report['stl']=stls
    path=ROOT/'output/Capoo_Muyu_Prusa.3mf'
    w=get_wrapper(); model=w.CreateModel(); reader=model.QueryReader('3mf'); reader.SetStrictModeActive(True);reader.ReadFromFile(str(path))
    report['lib3mf']={'strict_read_success':True,'warning_count':reader.GetWarningCount()}
    ns={'c':'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
    with ZipFile(path) as z:
        root=ET.fromstring(z.read('3D/3dmodel.model'))
        config=ET.fromstring(z.read('Metadata/Slic3r_PE_model.config'))
    volume_config={obj.attrib['id']:obj.findall('volume') for obj in config.findall('object')}
    report['three_mf_file']=path.name
    meshes={}; assemblies={}; part_reports={}
    for obj in root.findall('c:resources/c:object',ns):
        oid=obj.attrib['id'];name=obj.attrib.get('name',oid)
        node=obj.find('c:mesh',ns)
        if node is not None:
            vertices=np.array([[float(v.attrib[a]) for a in 'xyz'] for v in node.findall('c:vertices/c:vertex',ns)])
            faces=np.array([[int(v.attrib[a]) for a in ['v1','v2','v3']] for v in node.findall('c:triangles/c:triangle',ns)])
            if oid in volume_config:
                assemblies[name]=[]
                for vi,vol in enumerate(volume_config[oid]):
                    info={x.attrib['key']:x.attrib['value'] for x in vol.findall('metadata')}
                    part_name=info.get('name',name+'_'+str(vi)); key=oid+':'+str(vi)
                    mesh=trimesh.Trimesh(vertices,faces[int(vol.attrib['firstid']):int(vol.attrib['lastid'])+1],process=False)
                    mesh.remove_unreferenced_vertices()
                    meshes[key]=(part_name,mesh,solid(mesh)); assemblies[name].append(key)
                    part_reports[part_name]=inspect(mesh)
                    part_reports[part_name]['manifold_status']=str(meshes[key][2].status())
            else:
                mesh=trimesh.Trimesh(vertices,faces,process=False)
                meshes[oid]=(name,mesh,solid(mesh))
                part_reports[name]=inspect(mesh)
                part_reports[name]['manifold_status']=str(meshes[oid][2].status())
                assemblies[name]=[oid]
        else: assemblies[name]=[c.attrib['objectid'] for c in obj.findall('c:components/c:component',ns)]
    report['three_mf_parts']=part_reports
    object_names={o.attrib['id']:o.attrib.get('name',o.attrib['id']) for o in root.findall('c:resources/c:object',ns)}
    plate_boxes=[]
    for item in root.findall('c:build/c:item',ns):
        name=object_names[item.attrib['objectid']]
        refs=assemblies[name]
        base=np.stack([meshes[r][1].bounds for r in refs])
        local=np.array([base[:,0,:].min(axis=0),base[:,1,:].max(axis=0)])
        values=[float(v) for v in item.attrib.get('transform','1 0 0 0 1 0 0 0 1 0 0 0').split()]
        linear=np.array(values[:9]).reshape(3,3).T
        shift=np.array(values[9:])
        corners=np.array(list(itertools.product(*zip(local[0],local[1]))))@linear.T+shift
        bounds=np.array([corners.min(axis=0),corners.max(axis=0)])
        plate_boxes.append({'name':name,'bounds_mm':bounds.tolist(),'starts_on_bed':bool(abs(bounds[0,2])<1e-6),'positive_xy':bool(np.all(bounds[0,:2]>=0))})
    report['print_plate']=plate_boxes
    assembly_reports={}
    for name,refs in assemblies.items():
        parts=[meshes[r] for r in refs]
        intersections=[]
        for a,b in itertools.combinations(parts,2):
            inter=a[2]^b[2]
            intersections.append({'parts':[a[0],b[0]],'volume_mm3':float(inter.volume()),'status':str(inter.status())})
        combined=mf.Manifold.batch_boolean([p[2] for p in parts],mf.OpType.Add).as_original().simplify(.008)
        component_volumes=[float(c.volume()) for c in combined.decompose()]
        orig=loaded[name]
        assembly_reports[name]={'sum_part_volume_mm3':sum(float(p[1].volume) for p in parts),'union_volume_mm3':float(combined.volume()),
            'union_components':len(combined.decompose()),'union_status':str(combined.status()),
            'union_component_volumes_mm3':component_volumes,
            'stl_volume_mm3':float(orig.volume),'stl_relative_volume_difference':abs(float(orig.volume)-combined.volume())/combined.volume(),
            'pairwise_intersections':intersections}
    report['assemblies']=assembly_reports
    body=solid(loaded['Capoo_Body']);cap=solid(loaded['Bottom_Cap'])
    report['cap_fit']={'assembled_body_cap_overlap_mm3':float((body^cap).volume()),'cross_sections':{}}
    for z in [1.0,3.0]:
        bh=hits(body,[0,0,z],[70,0,z]);ch=hits(cap,[0,0,z],[70,0,z])
        body_inner=min(v[0] for v in bh if v[0]>0)
        cap_outer=max(v[0] for v in ch if v[0]>0)
        report['cap_fit']['cross_sections'][str(z)]={'body_inner_radius_mm':body_inner,'cap_outer_radius_mm':cap_outer,'radial_clearance_mm':body_inner-cap_outer}
    report['opening_rays']={
        'cavity_to_front_slot':hits(body,[0,0,20.5],[0,-65,20.5]),
        'cavity_to_bottom_cleanout':hits(body,[0,0,30],[0,0,-5])}
    samples=[]
    for z in [12,34,55,68]:
        for d in [(70,0,z),(0,65,z)]:
            h=hits(body,[0,0,z],d)
            if len(h)==2:samples.append({'z':z,'direction':'x' if d[0] else 'back_y','thickness_mm':float(np.linalg.norm(np.array(h[1])-h[0]))})
    h=hits(body,[0,0,34],[0,0,110])
    if len(h)==2:samples.append({'direction':'top_z','thickness_mm':float(h[1][2]-h[0][2])})
    report['axis_wall_samples']=samples
    report['manufacturing_review']=[
        'Body, mallet and cap are each a single connected solid; separately named facial/color islands are intentional and unite with their parent assembly.',
        'Body and cap have flat bed contact. The mallet touches z=0 only at the small flattened bottom of its puffed heart head; its round shaft is suspended above the bed and requires supports. All three build items have nonnegative plate coordinates.',
        'The internal domed ceiling and front slot roof require supports. The 50 mm bottom access reaches the same cavity as the front slot and allows access to support material.',
        'Support extraction feasibility depends on the actual support pattern and material; it has not been confirmed by physical printing. Generic slicer checks are reported separately.',
        'Cap is a clearance/slip fit (0.25 mm radial), not a locking or press-fit mechanism; retention may need a little adhesive or tape.',
        'Mallet has an approximately 9.6 mm diameter round shaft with its axis at z=9.85 mm. Use automatic supports under the shaft and puffed heart, with the supplied orientation. Light tapping is intended; impact life and sound are untested.'
    ]
    report['passed_primary_geometry']=all(v['watertight'] and v['consistent_winding'] and v['components']==1 for k,v in stls.items() if k.startswith('STL'))
    report['passed_color_stls']=all(v['watertight'] and v['consistent_winding'] for k,v in stls.items() if k.startswith('color_parts'))
    report['max_3mf_color_overlap_mm3']=max([p['volume_mm3'] for a in assembly_reports.values() for p in a['pairwise_intersections']] or [0])
    (ROOT/'output/independent_qa.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({k:report[k] for k in ['passed_primary_geometry','passed_color_stls','max_3mf_color_overlap_mm3','cap_fit','opening_rays','axis_wall_samples']},indent=2))

if __name__=='__main__':main()
