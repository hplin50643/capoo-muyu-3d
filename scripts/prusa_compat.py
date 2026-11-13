"""Flatten standard component assemblies into Prusa-compatible color volumes.

Preserves standard Core base colors and adds Prusa's native volume-range metadata.
Does not add a machine profile or G-code. Actual filaments must be assigned in UI.
"""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import copy
import xml.etree.ElementTree as E

C = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
R = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
E.register_namespace("", C)
q = lambda s: "{" + C + "}" + s


def opc_xml(element, namespace):
    """Use default OPC namespaces; some slicer parsers reject ns0 prefixes."""
    element = copy.deepcopy(element)
    for child in element.iter():
        child.tag = child.tag.rsplit("}", 1)[-1]
    element.set("xmlns", namespace)
    return E.tostring(element, encoding="utf-8", xml_declaration=True)


def convert(source, target, native=True):
    with ZipFile(source) as z:
        files = {n: z.read(n) for n in z.namelist()}
    old = E.fromstring(files["3D/3dmodel.model"])
    old_res = old.find(q("resources"))
    objects = {x.attrib["id"]: x for x in old_res.findall(q("object"))}
    root_attrs = {"unit": "millimeter", "{http://www.w3.org/XML/1998/namespace}lang": "en-US"}
    if native:
        root_attrs["xmlns:slic3rpe"] = "http://schemas.slic3r.org/3mf/2017/06"
    root = E.Element(q("model"), root_attrs)
    if native:
        E.SubElement(root, q("metadata"), {"name": "slic3rpe:Version3mf"}).text = "1"
    E.SubElement(root, q("metadata"), {"name": "Application"}).text = "Capoo model generator with Prusa-compatible volume metadata"
    res, build = E.SubElement(root, q("resources")), E.SubElement(root, q("build"))
    for materials in old_res.findall(q("basematerials")):
        res.append(copy.deepcopy(materials))
    config = E.Element("config")
    for ai, item in enumerate(old.find(q("build"))):
        assembly = objects[item.attrib["objectid"]]
        oid = str(ai + 20)
        parts = [objects[c.attrib["objectid"]] for c in assembly.find(q("components"))]
        obj = E.SubElement(res, q("object"), {"id": oid, "name": assembly.attrib.get("name", "Assembly"),
            "type": "model", "pid": parts[0].attrib["pid"], "pindex": parts[0].attrib["pindex"]})
        mesh = E.SubElement(obj, q("mesh"))
        vv, tt = E.SubElement(mesh, q("vertices")), E.SubElement(mesh, q("triangles"))
        cfg_obj = E.SubElement(config, "object", {"id": oid, "instances_count": "1"})
        E.SubElement(cfg_obj, "metadata", {"type": "object", "key": "name", "value": obj.attrib["name"]})
        for part in parts:
            vbase, first = len(vv), len(tt)
            for vertex in part.find(q("mesh")).find(q("vertices")):
                vert = copy.deepcopy(vertex)
                if native:
                    # Bake assembly placement into vertices so Prusa's native
                    # origin restoration cannot discard build translations.
                    transform = [float(v) for v in item.attrib.get("transform", "1 0 0 0 1 0 0 0 1 0 0 0").split()]
                    x, y, z = (float(vert.attrib[k]) for k in "xyz")
                    for axis, key in enumerate("xyz"):
                        vert.attrib[key] = format(x*transform[axis] + y*transform[axis+3] + z*transform[axis+6] + transform[axis+9], ".9g")
                vv.append(vert)
            for face in part.find(q("mesh")).find(q("triangles")):
                attrs = {k: str(int(face.attrib[k]) + vbase) for k in ("v1", "v2", "v3")}
                attrs.update({"pid": part.attrib["pid"], "p1": part.attrib["pindex"]})
                E.SubElement(tt, q("triangle"), attrs)
            vol = E.SubElement(cfg_obj, "volume", {"firstid": str(first), "lastid": str(len(tt) - 1)})
            for key, value in (("name", part.attrib.get("name", "Part")), ("volume_type", "ModelPart"),
                               ("extruder", str(int(part.attrib["pindex"]) + 1)),
                               ("matrix", "1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1")):
                E.SubElement(vol, "metadata", {"type": "volume", "key": key, "value": value})
        attrs = dict(item.attrib)
        attrs["objectid"] = oid
        if native:
            attrs["transform"] = "1 0 0 0 1 0 0 0 1 0 0 0"
        E.SubElement(build, q("item"), attrs)
    files["3D/3dmodel.model"] = E.tostring(root, encoding="utf-8", xml_declaration=True)
    if native:
        files["Metadata/Slic3r_PE_model.config"] = E.tostring(config, encoding="utf-8", xml_declaration=True)
        colors = [b.attrib["displaycolor"] for b in old_res.find(q("basematerials"))]
        # Sparse palette settings only: these are virtual color slots, not a
        # validated printer preset. Select the actual printer before slicing.
        palette = {"printer_technology": "FFF", "nozzle_diameter": ",".join(["0.4"]*len(colors)),
            "extruder_colour": ";".join(colors), "filament_colour": ";".join(colors),
            "single_extruder_multi_material": "1", "bed_shape": "0x0,220x0,220x220,0x220"}
        files["Metadata/Slic3r_PE.config"] = ("; Palette slots only - select actual printer before slicing\n" +
            "".join("; " + k + " = " + v + "\n" for k, v in palette.items())).encode("utf-8")
        ctypes = E.fromstring(files["[Content_Types].xml"])
        E.SubElement(ctypes, "{"+CT+"}Default", {"Extension": "config", "ContentType": "application/octet-stream"})
        files["[Content_Types].xml"] = opc_xml(ctypes, CT)
        rels = E.fromstring(files["_rels/.rels"])
        for i, path in enumerate(("Slic3r_PE_model.config", "Slic3r_PE.config")):
            E.SubElement(rels, "{"+R+"}Relationship", {"Target": "/Metadata/"+path, "Id": "rel-prusa-"+str(i),
                "Type": "http://schemas.openxmlformats.org/package/2006/relationships/mustpreserve"})
        files["_rels/.rels"] = opc_xml(rels, R)
    # Also normalize packages coming from thumbnail editors or other exporters.
    files["[Content_Types].xml"] = opc_xml(E.fromstring(files["[Content_Types].xml"]), CT)
    files["_rels/.rels"] = opc_xml(E.fromstring(files["_rels/.rels"]), R)
    with ZipFile(target, "w", ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return str(target)


if __name__ == "__main__":
    import sys
    print(convert(sys.argv[1], sys.argv[2]))
