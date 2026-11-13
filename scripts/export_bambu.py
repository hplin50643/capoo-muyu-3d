"""Add Bambu/Orca multipart and filament-slot metadata to Core 3MF.

Format based on BambuStudio's official src/libslic3r/Format/bbs_3mf.cpp.
Native final files are round-tripped by Orca CLI. They include generic defaults,
not a user-specific print profile; users must select their printer/materials.
"""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import xml.etree.ElementTree as E
import json, copy, uuid

C='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
P='http://schemas.microsoft.com/3dmanufacturing/production/2015/06'
CT='http://schemas.openxmlformats.org/package/2006/content-types'
E.register_namespace('',C)
E.register_namespace('p',P)
q=lambda s:'{'+C+'}'+s

def convert(source,target):
    with ZipFile(source) as z:files={n:z.read(n) for n in z.namelist()}
    root=E.fromstring(files['3D/3dmodel.model'])
    root.attrib['xmlns:BambuStudio']='http://schemas.bambulab.com/package/2021'
    version=E.Element(q('metadata'),{'name':'BambuStudio:3mfVersion'});version.text='1';root.insert(0,version)
    resources=root.find(q('resources')); objects={o.attrib['id']:o for o in resources.findall(q('object'))}
    colors=[b.attrib['displaycolor'][:7] for b in resources.find(q('basematerials')).findall(q('base'))]
    config=E.Element('config')
    for item in root.find(q('build')).findall(q('item')):
        oid=item.attrib['objectid'];o=objects[oid]
        obj=E.SubElement(config,'object',{'id':oid})
        E.SubElement(obj,'metadata',{'key':'name','value':o.attrib.get('name',oid)})
        E.SubElement(obj,'metadata',{'key':'extruder','value':'1'})
        for component in o.find(q('components')).findall(q('component')):
            pid=component.attrib['objectid'];p=objects[pid]
            part=E.SubElement(obj,'part',{'id':pid,'subtype':'normal_part'})
            E.SubElement(part,'metadata',{'key':'name','value':p.attrib.get('name',pid)})
            E.SubElement(part,'metadata',{'key':'matrix','value':'1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1'})
            E.SubElement(part,'metadata',{'key':'extruder','value':str(int(p.attrib['pindex'])+1)})
        item.attrib['printable']='1'
    plate=E.SubElement(config,'plate')
    E.SubElement(plate,'metadata',{'key':'plater_id','value':'1'})
    E.SubElement(plate,'metadata',{'key':'plater_name','value':'Capoo Muyu'})
    E.SubElement(plate,'metadata',{'key':'locked','value':'false'})
    for i,item in enumerate(root.find(q('build')).findall(q('item'))):
        ins=E.SubElement(plate,'model_instance')
        for k,v in [('object_id',item.attrib['objectid']),('instance_id','0'),('identify_id',str(i+1))]:E.SubElement(ins,'metadata',{'key':k,'value':v})
    # Match the native multi-file Production Extension representation.
    child=E.Element(q('model'),{'unit':'millimeter'})
    cr=E.SubElement(child,q('resources'))
    for obj in list(resources):
        if obj.tag==q('basematerials') or obj.find(q('mesh')) is not None:
            resources.remove(obj);cr.append(obj)
    root.attrib['requiredextensions']='p'
    root.find(q('build')).attrib['{'+P+'}UUID']=str(uuid.uuid4())
    for item in root.find(q('build')):item.attrib['{'+P+'}UUID']=str(uuid.uuid4())
    for obj in resources.findall(q('object')):
        obj.attrib['{'+P+'}UUID']=str(uuid.uuid4())
        for comp in obj.findall(q('components')+'/'+q('component')):
            comp.attrib['{'+P+'}path']='/3D/Objects/capoo_parts.model'
            comp.attrib['{'+P+'}UUID']=str(uuid.uuid4())
    files['3D/Objects/capoo_parts.model']=E.tostring(child,encoding='utf-8',xml_declaration=True)
    files['3D/_rels/3dmodel.model.rels']=b'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/Objects/capoo_parts.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
    files['3D/3dmodel.model']=E.tostring(root,encoding='utf-8',xml_declaration=True)
    files['Metadata/model_settings.config']=E.tostring(config,encoding='utf-8',xml_declaration=True)
    files.pop('Metadata/project_settings.config',None)
    ct=E.fromstring(files['[Content_Types].xml'])
    if not any(n.attrib.get('Extension')=='config' for n in ct):E.SubElement(ct,'{'+CT+'}Default',{'Extension':'config','ContentType':'application/octet-stream'})
    files['[Content_Types].xml']=E.tostring(ct,encoding='utf-8',xml_declaration=True)
    # Slicer relationship readers compare literal tag names; use default xmlns.
    for name in ['_rels/.rels','[Content_Types].xml']:
        files[name]=files[name].replace(b'ns0:',b'').replace(b'xmlns:ns0=',b'xmlns=')
    Path(target).parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(target,'w',ZIP_DEFLATED) as z:
        for n,data in files.items():z.writestr(n,data)
    return {'objects':len(config.findall('object')),'parts':len(config.findall('object/part')),'filament_colors':colors}

def export_native(source,target,exe):
    import tempfile, subprocess, shutil
    temp=Path(tempfile.mkdtemp(prefix='capoo_orca_'))
    meta=convert(source,temp/'input.3mf')
    args=[str(Path(exe).resolve()),str(temp/'input.3mf'),'--arrange','0']
    args += ['--filament-colour='+c for c in meta['filament_colors']]
    args += ['--export-3mf',str(temp/'output.3mf')]
    p=subprocess.run(args,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=45)
    if p.returncode or not (temp/'output.3mf').exists():raise RuntimeError((p.returncode,p.stdout,p.stderr))
    with ZipFile(temp/'output.3mf') as z:
        config=E.fromstring(z.read('Metadata/model_settings.config'))
        settings=json.loads(z.read('Metadata/project_settings.config'))
        actual={'objects':len(config.findall('object')),'parts':len(config.findall('object/part')),'filament_colors':settings['filament_colour']}
        assert meta==actual,(meta,actual)
        assert not any(n.lower().endswith('.gcode') for n in z.namelist())
    Path(target).parent.mkdir(parents=True,exist_ok=True)
    # Orca writes several unqualified custom metadata keys and an unofficial
    # printable item flag. Remove these optional fields for strict 3MF parsing.
    with ZipFile(temp/'output.3mf') as z:files={n:z.read(n) for n in z.namelist()}
    core_metadata={'Title','Designer','Description','Copyright','LicenseTerms','Rating','CreationDate','ModificationDate','Application'}
    for n in list(files):
        if not n.endswith('.model'):continue
        r=E.fromstring(files[n]);r.attrib['xmlns:BambuStudio']='http://schemas.bambulab.com/package/2021'
        for tag in list(r.findall(q('metadata'))):
            if tag.attrib.get('name') not in core_metadata and ':' not in tag.attrib.get('name',''):r.remove(tag)
            elif tag.attrib.get('name')=='Application':tag.text='OrcaSlicer-2.5.0'
        for it in r.findall(q('build')+'/'+q('item')):it.attrib.pop('printable',None)
        files[n]=E.tostring(r,encoding='utf-8',xml_declaration=True)
    with ZipFile(target,'w',ZIP_DEFLATED) as z:
        for n,data in files.items():z.writestr(n,data)
    return actual

if __name__=='__main__':
    import sys
    print(export_native(sys.argv[1],sys.argv[2],sys.argv[3]) if len(sys.argv)>3 else convert(sys.argv[1],sys.argv[2]))
