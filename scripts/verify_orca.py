from pathlib import Path
import sys,json,xml.etree.ElementTree as E
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/pythonlibs'))
from lib3mf import get_wrapper
from export_bambu import export_native
import numpy as np, subprocess, tempfile
def world_boxes(path):
    C='http://schemas.microsoft.com/3dmanufacturing/core/2015/02';P='http://schemas.microsoft.com/3dmanufacturing/production/2015/06';q=lambda s:'{'+C+'}'+s
    result={}
    with ZipFile(path) as z:
        xml={n:E.fromstring(z.read(n)) for n in z.namelist() if n.endswith('.model')}
        lookup={n:{o.attrib['id']:o for o in r.findall(q('resources')+'/'+q('object'))}for n,r in xml.items()}
        labels={}
        if 'Metadata/model_settings.config' in z.namelist():
            cfg=E.fromstring(z.read('Metadata/model_settings.config'))
            for p in cfg.findall('object/part'):
                d={x.attrib['key']:x.attrib['value']for x in p.findall('metadata')};labels[p.attrib['id']]=d['name']
        def mat(value):
            v=np.array(list(map(float,value.split())));a=np.eye(4);a[:3,:3]=v[:9].reshape(3,3).T;a[:3,3]=v[9:];return a
        def visit(file,oid,tf):
            o=lookup[file][oid];mesh=o.find(q('mesh'))
            if mesh is not None:
                v=np.array([[float(x.attrib[k])for k in 'xyz']for x in mesh.findall(q('vertices')+'/'+q('vertex'))]);v=v@tf[:3,:3].T+tf[:3,3]
                result[labels.get(oid,o.attrib.get('name',oid))]=np.array([v.min(0),v.max(0)])
            else:
                for c in o.findall(q('components')+'/'+q('component')):
                    visit(c.attrib.get('{'+P+'}path',file).lstrip('/'),c.attrib['objectid'],tf@mat(c.attrib.get('transform','1 0 0 0 1 0 0 0 1 0 0 0')))
        for i in xml['3D/3dmodel.model'].findall(q('build')+'/'+q('item')):visit('3D/3dmodel.model',i.attrib['objectid'],mat(i.attrib.get('transform','1 0 0 0 1 0 0 0 1 0 0 0')))
    return result
names=['Capoo_Muyu','Capoo_Body','Heart_Mallet','Bottom_Cap']
results={};w=get_wrapper();ns={'c':'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
for name in names:
    path=ROOT/'output'/(name+'_Bambu_Orca.3mf')
    export_native(ROOT/'build/component_source'/(name+'_Color.3mf'),path,ROOT/'.tools/orca/orca-slicer.exe')
    model=w.CreateModel();r=model.QueryReader('3mf');r.SetStrictModeActive(True);r.ReadFromFile(str(path))
    with ZipFile(path) as z:
        cfg=E.fromstring(z.read('Metadata/model_settings.config'))
        root=E.fromstring(z.read('3D/3dmodel.model'))
        settings=json.loads(z.read('Metadata/project_settings.config'))
        parts=[]
        for p in cfg.findall('object/part'):
            d={x.attrib['key']:x.attrib['value'] for x in p.findall('metadata')}
            parts.append({'name':d.get('name'),'extruder':d.get('extruder','inherited')})
        results[name]={'strict_warnings':r.GetWarningCount(),'objects':len(cfg.findall('object')),'parts':len(parts),'colors':settings['filament_colour'],'build_transforms':[x.attrib.get('transform')for x in root.findall('c:build/c:item',ns)],'part_assignments':parts,'gcode_present':any(n.lower().endswith('.gcode') for n in z.namelist())}
    source=world_boxes(ROOT/'build/component_source'/(name+'_Color.3mf'));dest=world_boxes(path)
    error=max(float(np.abs(source[k]-dest[k]).max())for k in source)
    assert error<.0001,(name,error)
    results[name]['max_world_bbox_error_mm']=error
    results[name]['world_part_bounds_mm']={k:v.tolist()for k,v in dest.items()}
    test=Path(tempfile.mkdtemp(prefix='capoo_orca_check_'))/'reload.3mf'
    process=subprocess.run([str(ROOT/'.tools/orca/orca-slicer.exe'),str(path),'--arrange','0','--export-3mf',str(test)],capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=45)
    results[name]['final_project_cli_reload_exit_code']=process.returncode
    results[name]['final_file_orca_reload_verified']=process.returncode==0 and test.exists()
    assert process.returncode==0 and test.exists(),(process.returncode,process.stderr)
    with ZipFile(test) as z:
        reload_cfg=E.fromstring(z.read('Metadata/model_settings.config'))
        reload_colors=json.loads(z.read('Metadata/project_settings.config'))['filament_colour']
        assert len(reload_cfg.findall('object'))==results[name]['objects']
        assert len(reload_cfg.findall('object/part'))==len(parts)
        assert reload_colors==settings['filament_colour']
    reloaded=world_boxes(test)
    reload_error=max(float(np.abs(source[k]-reloaded[k]).max())for k in source)
    assert reload_error<.0001,(name,reload_error)
    results[name]['final_reload_world_bbox_error_mm']=reload_error
    results[name]['final_reload_objects_parts_palette_match']=True
    results[name]['profile_note']='Orca-generated generic defaults are not a user-specific printer profile. Select actual printer and material settings before slicing. No G-code; no physical print test.'
    results[name]['resolved_validation_issue']='Earlier -24 FILE_VERSION_NOT_SUPPORTED was caused by Orca export advertising BambuStudio 2.8 after removing nonstandard unqualified OrcaSlicer metadata for strict validation. Application is now accurately OrcaSlicer-2.5.0; strict parse and actual final-file CLI reload both pass.'
(ROOT/'output/bambu_compatibility.json').write_text(json.dumps(results,indent=2),encoding='utf8')
print(json.dumps(results,indent=2))
