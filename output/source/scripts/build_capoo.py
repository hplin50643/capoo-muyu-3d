"""Photo-guided Capoo percussion model, millimetres; reproducible mesh authoring."""
from pathlib import Path
import sys, json, math, time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.tools' / 'pythonlibs'))
import numpy as np
import trimesh
import manifold3d as m
from skimage.measure import marching_cubes
from shapely.geometry import Polygon, LineString, Point
from shapely import affinity, contains_xy, distance, points
from three_mf import export_three_mf, export_prusa_three_mf, validate_3mf
from body_shape_v6 import outer_sdf, inner_sdf, design_metadata as ear_design_metadata
from heart_shape_v2 import make_head, make_front_skin, EQUATOR_Z
from radial_circle_slot_v4 import rounded_radial_envelope_field, design_metadata as slot_design_metadata

OUT = ROOT / 'output'
BUILD = ROOT / 'build'
for p in [OUT, BUILD / 'parts', OUT / 'STL', OUT / 'color_parts']:
    p.mkdir(parents=True, exist_ok=True)
COLORS = {'blue':'#58C4E8', 'black':'#17222D', 'pink':'#F34F70', 'wood':'#D5A067', 'white':'#FFF9ED'}

def log(s): print(s, flush=True)
def tri(a):
    g = a.to_mesh64()
    return trimesh.Trimesh(np.asarray(g.vert_properties)[:,:3], np.asarray(g.tri_verts), process=False)
def manifold(mesh):
    return m.Manifold(m.Mesh64(np.ascontiguousarray(mesh.vertices, dtype=np.float64), np.ascontiguousarray(mesh.faces, dtype=np.uint64)))
def union(arr): return m.Manifold.batch_boolean(arr, m.OpType.Add)
def bilateral(solid):
    """Simplify one half, then mirror its actual surface over x=0."""
    half=solid.trim_by_plane((1,0,0),0).as_original().set_tolerance(.0002).simplify(.008)
    # Trigonometric primitive coordinates may leave 1e-15 mm at the plane.
    # Snap only that numerical noise so the mirrored join has no thin sheets.
    mesh=tri(half);vertices=mesh.vertices.copy()
    vertices[np.abs(vertices[:,0])<1e-8,0]=0
    mesh.vertices=vertices;half=manifold(mesh)
    return half+half.mirror((1,0,0))
def cube(size, origin): return m.Manifold.cube(size).translate(origin)
def cylinder(r, h, origin): return m.Manifold.cylinder(h,r,r,128).translate(origin)
def ellipsoid_sd(x,y,z,center,axes,p=2):
    d = (np.abs((x-center[0])/axes[0])**p + np.abs((y-center[1])/axes[1])**p + np.abs((z-center[2])/axes[2])**p)**(1/p)-1
    return d*min(axes)
def smin(a,b,k):
    h=np.maximum(k-np.abs(a-b),0)/k
    return np.minimum(a,b)-h*h*k*.25
def sdf_mesh(fn, bounds, step=.5):
    axes=[np.arange(bounds[0][i],bounds[1][i]+step*.51,step,dtype=np.float32) for i in range(3)]
    x,y,z=axes[0][:,None,None],axes[1][None,:,None],axes[2][None,None,:]
    field=np.asarray(fn(x,y,z),dtype=np.float32)
    v,f,_,_=marching_cubes(field,0,spacing=(step,step,step),allow_degenerate=False)
    v+=np.asarray(bounds[0])
    mesh=trimesh.Trimesh(v,f,process=True)
    if mesh.volume<0: mesh.invert()
    # Remove sub-voxel marching-cubes ripples in the actual print geometry.
    trimesh.smoothing.filter_taubin(mesh,lamb=.5,nu=.53,iterations=8)
    result=manifold(mesh)
    assert result.status()==m.Error.NoError, str(result.status())
    return result.simplify(.025)
def xz_prism(poly, front=-65, back=-12):
    if poly.geom_type=='MultiPolygon': return union([xz_prism(p,front,back) for p in poly.geoms])
    mesh=trimesh.creation.extrude_polygon(poly, back-front, engine='earcut')
    # XY polygon -> XZ, extrusion toward -Y, positive determinant.
    mesh.apply_transform(np.array([[1,0,0,0],[0,0,-1,back],[0,1,0,0],[0,0,0,1]]))
    return manifold(mesh)
def xy_prism(poly, bottom, top):
    if poly.geom_type=='MultiPolygon': return union([xy_prism(p,bottom,top) for p in poly.geoms])
    mesh=trimesh.creation.extrude_polygon(poly, top-bottom, engine='earcut')
    mesh.apply_translation([0,0,bottom]); return manifold(mesh)
def ellipse(cx,cz,rx,rz):
    return affinity.translate(affinity.scale(Point(0,0).buffer(1,quad_segs=64),rx,rz),cx,cz)
def bezier(p0,p1,p2,p3,n=65):
    t=np.linspace(0,1,n)[:,None]
    return (1-t)**3*np.array(p0)+3*(1-t)**2*t*np.array(p1)+3*(1-t)*t*t*np.array(p2)+t**3*np.array(p3)

def build_body():
    log('Sculpting rounded body and ears')
    outer=sdf_mesh(outer_sdf,((-55,-51,-14),(55,51,99)),.4)
    outer=bilateral(outer ^ cube((140,120,110),(-70,-60,0)))
    log('Hollowing chamber, opening sound slot and cleanout')
    inner=sdf_mesh(inner_sdf,((-49,-45,-10),(49,45,82)),.45)
    inner=bilateral(inner ^ cube((120,100,100),(-60,-50,4.0)))
    # True circular bores through the shell sides. Both axes are horizontal and
    # centred at the throat mid-height; the entire cutter is even in z-20.5.
    log('Meshing the shell and rounded lip as one continuous surface')
    rounded_outer=sdf_mesh(lambda x,y,z:rounded_radial_envelope_field(x,y,z,outer_sdf,radius=.8),
                           ((-55,-51,-14),(55,51,99)),.3)
    rounded_outer=rounded_outer ^ cube((140,120,110),(-70,-60,0))
    access=cylinder(25.0,12,(0,0,-3))
    seat=cylinder(28.0,2.4,(0,0,0))
    body=bilateral(rounded_outer-inner-access-seat)
    # Surface-following inlays, 1.2 mm embedded and 0.45 mm relief.
    skin=outer.translate((0,-.45,0))-outer.translate((0,1.2,0))
    # The photographed eye tops lean toward the face centre. A global-upright
    # ellipse on this curved shell projects with the wrong apparent tilt.
    eyes=[affinity.rotate(ellipse(side*26,53.5,5.1,8.1),side*26,
                          origin=(side*26,53.5)) for side in [-1,1]]
    eye_skin=outer.translate((0,-.20,0))-outer.translate((0,1.2,0))
    black_polys=list(eyes)
    # Average the former left/right shape, then reflect one identical half.
    left=bezier((-9.6,52.4),(-8.95,46.65),(-.9,46.8),(0,52.2))
    right=left[::-1].copy(); right[:,0]*=-1
    curves=np.vstack([left,right[1:]])
    curves[:,0]*=.90
    black_polys.append(LineString(curves).buffer(1.12,quad_segs=16))
    # The mirrored 2D outlines and mirrored skin already define a bilateral
    # surface. Preserve their exact shared edges for the adjacent blood inlay.
    black=union([xz_prism(poly)^eye_skin for poly in eyes]+[xz_prism(black_polys[-1])^skin])
    # Both blood marks rise 3 mm on the same curved surface, rather than being
    # translated off that surface. This is the sole asymmetric feature.
    tongue=xz_prism(ellipse(9.6,50.5,3.4,4.8).difference(black_polys[-1]))^skin
    drop=xz_prism(ellipse(12.0,41.4,1.8,2.5))^skin
    pink=tongue+drop
    (BUILD/'symmetry').mkdir(exist_ok=True)
    tri(body+black).export(BUILD/'symmetry/Body_Without_Blood.stl')
    blue=body-black-pink
    parts=[('Body_Blue',blue,'blue'),('Eyes_Mouth_Black',black,'black'),('Tongue_Drop_Pink',pink,'pink')]
    full=(body+black+pink).as_original()
    # Slip-fit removable cap: 0.25 mm radial clearance, 0.4 mm recessed lip gap.
    flange=cylinder(27.75,2.0,(0,0,0))
    lip=cylinder(24.75,4.0,(0,0,2))-cylinder(22.55,4.2,(0,0,2))
    cap=bilateral(flange+lip)
    return parts,full,cap,inner

def build_mallet():
    log('Sculpting rounded heart mallet')
    head=bilateral(make_head())
    handle=m.Manifold.cylinder(123.2,4.8,4.8,128).rotate((-90,0,0)).translate((0,22,EQUATOR_Z))
    handle=handle+m.Manifold.sphere(4.8,128).translate((0,145.2,EQUATOR_Z))
    # Keep red heart outer skin intact; tan wood begins where the shaft exits.
    handle_solid=bilateral(handle)
    handle=handle_solid-head
    smile=bezier((-5.2,14.5),(-3.2,17.7),(3.2,17.7),(5.2,14.5))
    smile2=bezier((-2.7,18.5),(-1.0,19.6),(1.0,19.6),(2.7,18.5))
    logo=LineString(smile).buffer(.45,quad_segs=16)
    for side in [-1,1]:logo=logo.union(LineString([(side*4.5,13.0),(side*6.1,16.1)]).buffer(.4,quad_segs=12))
    logo=logo.union(LineString(smile2).buffer(.38,quad_segs=12))
    white=bilateral(xy_prism(logo,EQUATOR_Z,22)^make_front_skin(head,relief=.3,embed=.9))
    red=head-white
    parts=[('Heart_Pink',red,'pink'),('Handle_Wood',handle,'wood'),('Smile_White',white,'white')]
    return parts,bilateral(head+handle_solid+white).as_original()

def verify(name, solid):
    assert solid.status()==m.Error.NoError, (name,solid.status())
    mesh=tri(solid)
    assert mesh.is_watertight and mesh.is_winding_consistent and mesh.volume>0, name
    return {'name':name,'triangles':len(mesh.faces),'vertices':len(mesh.vertices),'watertight':bool(mesh.is_watertight),'winding_consistent':bool(mesh.is_winding_consistent),'volume_mm3':float(mesh.volume),'bounds_mm':mesh.bounds.tolist(),'size_mm':mesh.extents.tolist(),'components':len(mesh.split(only_watertight=False))}

def main():
    if '--reuse-cache' in sys.argv:
        cache=np.load(BUILD/'production_v6_raw.npz')
        def cached(label):
            return manifold(trimesh.Trimesh(cache[label+'_vertices'],cache[label+'_faces'],process=False))
        bodyparts=[(name,cached(name),color) for name,color in [('Body_Blue','blue'),('Eyes_Mouth_Black','black'),('Tongue_Drop_Pink','pink')]]
        malletparts=[(name,cached(name),color) for name,color in [('Heart_Pink','pink'),('Handle_Wood','wood'),('Smile_White','white')]]
        body,mallet,cap,inner=[cached(n) for n in ['Capoo_Body','Heart_Mallet','Cap_Blue','Inner_Chamber']]
    else:
        bodyparts,body,cap,inner=build_body()
        malletparts,mallet=build_mallet()
    # Preserve 64-bit source geometry for repeatable export diagnostics.
    raw={}
    for label,solid,_color in bodyparts+malletparts+[('Cap_Blue',cap,'blue'),('Capoo_Body',body,'blue'),('Heart_Mallet',mallet,'pink'),('Inner_Chamber',inner,'blue')]:
        mesh=tri(solid);raw[label+'_vertices']=mesh.vertices;raw[label+'_faces']=mesh.faces
    np.savez_compressed(BUILD/'production_v6_raw.npz',**raw)
    log('Exporting print meshes and color volumes')
    reports=[]; scene={'assemblies':[]}; assemblies=[]
    entries=[('Capoo_Body',bodyparts,body,(55,52,0)),('Heart_Mallet',malletparts,mallet,(132,5,0)),('Bottom_Cap',[('Cap_Blue',cap,'blue')],cap,(58,136,0))]
    for name,parts,whole,pos in entries:
        # Collapse microscopic Boolean slivers before STL's float32 conversion.
        # One-micron tolerance preserves bilateral geometry to print precision.
        whole=whole.as_original().set_tolerance(.0001).simplify(.001)
        rep=verify(name,whole); reports.append(rep)
        # Roundtrip STL to ensure triangle soup welds into a valid printable solid.
        dest=OUT/'STL'/(name+'.stl'); tri(whole).export(dest)
        reloaded=trimesh.load_mesh(dest,process=True)
        assert reloaded.is_watertight and reloaded.is_winding_consistent and len(reloaded.split())==1,(name,'STL reload')
        asm={'name':name,'parts':[],'translation':pos}; sc={'name':name,'parts':[]}
        for pname,solid,color in parts:
            reports.append(verify(pname,solid))
            mesh=tri(solid)
            export_tolerance=.0002 if pname in ['Body_Blue','Tongue_Drop_Pink'] else .001
            printmesh=tri(solid.as_original().set_tolerance(.0001).simplify(export_tolerance))
            printmesh.export(OUT/'color_parts'/(pname+'.stl'))
            check=trimesh.load_mesh(OUT/'color_parts'/(pname+'.stl'),process=True)
            assert check.is_watertight and check.is_winding_consistent,(pname,'color STL reload')
            rel='build/parts/'+pname+'.ply'; mesh.export(ROOT/rel)
            asm['parts'].append({'name':pname,'mesh':mesh,'color':COLORS[color]})
            sc['parts'].append({'name':pname,'file':rel,'color':COLORS[color]})
        assemblies.append(asm)
        if name=='Heart_Mallet':
            # Stand the mallet for the product view; print files remain flat on bed.
            # Head on top and handle lower: rotation x=-90 maps y->-z.
            R=np.array([[-1,0,0],[0,0,-1],[0,-1,0]])
            Ry=np.array([[np.cos(.22),0,np.sin(.22)],[0,1,0],[-np.sin(.22),0,np.cos(.22)]])
            T=np.eye(4); T[:3,:3]=Ry@R; T[:3,3]=[100,0,151]
            posed=tri(whole).vertices@T[:3,:3].T+T[:3,3]
            T[2,3]-=posed[:,2].min()
            sc['preview_transform']=T.tolist()
        if name=='Bottom_Cap':
            # Hidden in the assembled body; separate print file is on the plate.
            sc['preview_transform']=np.eye(4).tolist()
        scene['assemblies'].append(sc)
    (BUILD/'scene.json').write_text(json.dumps(scene,indent=2),encoding='utf-8')
    # All color solids use exact Boolean partitions. Reject volumetric overlaps.
    overlaps=[]
    for aname,parts,_,_ in entries:
        for i in range(len(parts)):
            for j in range(i+1,len(parts)):
                vol=(parts[i][1]^parts[j][1]).volume()
                assert vol<1e-5,(aname,'overlap',vol)
                overlaps.append({'assembly':aname,'parts':[parts[i][0],parts[j][0]],'overlap_mm3':float(vol)})
    plate=OUT/'Capoo_Muyu_Color.3mf'
    export_three_mf(plate,assemblies,component_source_path=BUILD/'component_source'/plate.name)
    export_prusa_three_mf(OUT/'Capoo_Muyu_Prusa.3mf',assemblies)
    log('Strict 3MF validation')
    report3mf=validate_3mf(plate)
    for asm in assemblies:
        single={**asm,'translation':(0,0,0)}
        export_three_mf(OUT/(asm['name']+'_Color.3mf'),[single],component_source_path=BUILD/'component_source'/(asm['name']+'_Color.3mf'))
        export_prusa_three_mf(OUT/(asm['name']+'_Prusa.3mf'),[single])
    (OUT/'validation.json').write_text(json.dumps({'revision':'v6_rounded_ear_roots','units':'mm','reference_images':['scimgn2QXCx.webp','20261110product00448..jpg','YSSRYEWcO19LNrIcAUo_m.webp'],'design':{'ear_geometry':ear_design_metadata(),'blood_shift_up_mm':3.0,'blood_centres_xz_mm':[[9.6,50.5],[12.0,41.4]],'bilateral_plane':'x=0; one simplified half mirrored before asymmetric blood inlay','body_nominal_wall_mm':4.0,'floor_mm':4.0,'front_slot_core_height_mm':4.6,'front_slot_outer_height_mm_approx':6.2,'slot_end_core_height_mm':16.0,'circular_bore_geometry':slot_design_metadata(),'rounded_envelope_grid_mm':.3,'slot_lip_nominal_radius_parameter_mm':.8,'eye_radii_mm':[5.1,8.1],'eye_top_inward_tilt_degrees':26,'eye_relief_mm':.2,'cleanout_diameter_mm':50,'cap_radial_clearance_mm':.25,'inlay_embed_mm':1.2,'facial_relief_mm':.45,'heart_face_relief_mm':.3,'heart_width_mm':34,'heart_length_mm':27.76,'heart_thickness_mm_approx':20},'meshes':reports,'color_part_overlaps':overlaps,'three_mf':report3mf},indent=2),encoding='utf-8')
    # Save an actual section for technical preview, with all visible colors retained.
    section=body^cube((120,60,120),(-60,-60,0))
    tri(section).export(BUILD/'section.ply')
    tri(inner).export(BUILD/'cavity.ply')
    log(json.dumps({'done':True,'sizes':{r['name']:r['size_mm'] for r in reports if r['name'] in ['Capoo_Body','Heart_Mallet','Bottom_Cap']}},indent=2))

if __name__=='__main__': main()
