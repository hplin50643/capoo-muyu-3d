"""Portable, dependency-free 3MF Core exporter for named, solid color parts.

This produces design-model 3MF, not machine-specific slicer settings or G-code.
Every mesh part retains its own material and assembly-relative coordinates.
Base-material display colors aid preview; assign actual filaments in the slicer.
"""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import xml.etree.ElementTree as ET

CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
ET.register_namespace("", CORE)


def _tag(name):
    return "{" + CORE + "}" + name


def _xml(element):
    return ET.tostring(element, encoding="utf-8", xml_declaration=True)


def _write_3mf(path, parts, assemblies, title="Capoo wooden fish", thumbnail=None):
    """Write solid mesh parts and grouped assemblies.

    parts: list of {name, color (#RRGGBB), vertices (Nx3), faces (Mx3)}.
    assemblies: list of {name, parts: [zero-based part indices], transform?:
      '1 0 0 0 1 0 0 0 1 tx ty tz'}; transform is for the entire build item.
    All part vertices in each assembly must use the same coordinates.
    """
    model = ET.Element(_tag("model"), {"unit": "millimeter",
                          "{http://www.w3.org/XML/1998/namespace}lang": "en-US"})
    ET.SubElement(model, _tag("metadata"), {"name": "Title"}).text = title
    ET.SubElement(model, _tag("metadata"), {"name": "Application"}).text = "Capoo parametric model generator"
    resources = ET.SubElement(model, _tag("resources"))
    materials = ET.SubElement(resources, _tag("basematerials"), {"id": "1"})
    colors = list(dict.fromkeys(p["color"].upper() for p in parts))
    for color in colors:
        if len(color) not in (7, 9) or not color.startswith("#"):
            raise ValueError("Color must be #RRGGBB or #RRGGBBAA")
        int(color[1:], 16)
        ET.SubElement(materials, _tag("base"), {"name": "Color " + color,
                                                   "displaycolor": color})
    for i, part in enumerate(parts):
        obj = ET.SubElement(resources, _tag("object"), {
            "id": str(i + 2), "name": part["name"], "type": "model",
            "pid": "1", "pindex": str(colors.index(part["color"].upper()))})
        mesh = ET.SubElement(obj, _tag("mesh"))
        verts = ET.SubElement(mesh, _tag("vertices"))
        for x, y, z in part["vertices"]:
            ET.SubElement(verts, _tag("vertex"), dict(zip("xyz", (format(float(v), ".8g") for v in (x, y, z)))))
        faces = ET.SubElement(mesh, _tag("triangles"))
        for a, b, c in part["faces"]:
            ET.SubElement(faces, _tag("triangle"), {"v1": str(int(a)), "v2": str(int(b)), "v3": str(int(c))})
    build = ET.SubElement(model, _tag("build"))
    for i, assembly in enumerate(assemblies):
        aid = len(parts) + 2 + i
        obj = ET.SubElement(resources, _tag("object"), {"id": str(aid), "name": assembly["name"], "type": "model"})
        components = ET.SubElement(obj, _tag("components"))
        for part_index in assembly["parts"]:
            if not 0 <= part_index < len(parts):
                raise ValueError("Assembly part index out of range")
            ET.SubElement(components, _tag("component"), {"objectid": str(part_index + 2)})
        attrs = {"objectid": str(aid)}
        if assembly.get("transform"):
            attrs["transform"] = assembly["transform"]
        ET.SubElement(build, _tag("item"), attrs)
    relationships = ET.Element("Relationships", {"xmlns": RELS})
    ET.SubElement(relationships, "Relationship", {"Target": "/3D/3dmodel.model", "Id": "rel-1",
        "Type": "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"})
    content_types = ET.Element("Types", {"xmlns": CT})
    ET.SubElement(content_types, "Default", {"Extension": "rels", "ContentType": "application/vnd.openxmlformats-package.relationships+xml"})
    ET.SubElement(content_types, "Default", {"Extension": "model", "ContentType": "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"})
    if thumbnail:
        ET.SubElement(content_types, "Default", {"Extension": "png", "ContentType": "image/png"})
        ET.SubElement(relationships, "Relationship", {"Target": "/Metadata/thumbnail.png", "Id": "rel-2",
            "Type": "http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"})
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w", ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", _xml(content_types))
        package.writestr("_rels/.rels", _xml(relationships))
        package.writestr("3D/3dmodel.model", _xml(model))
        if thumbnail:
            package.write(thumbnail, "Metadata/thumbnail.png")
    return str(path)


def export_three_mf(path, assemblies, thumbnail_path=None, prusa_native=False, component_source_path=None):
    """Export [{name, parts:[{name, mesh:Trimesh, color}], translation:(x,y,z)}].

    Parts keep local assembly coordinates; translation positions each assembly
    on the build plate without changing its color-part registration.
    """
    parts = []
    groups = []
    for assembly in assemblies:
        indices = []
        for part in assembly["parts"]:
            indices.append(len(parts))
            parts.append({"name": part["name"], "color": part["color"],
                "vertices": part["mesh"].vertices, "faces": part["mesh"].faces})
        tx, ty, tz = assembly.get("translation", (0, 0, 0))
        groups.append({"name": assembly["name"], "parts": indices,
            "transform": "1 0 0 0 1 0 0 0 1 " + " ".join(format(float(v), ".8g") for v in (tx, ty, tz))})
    # One build mesh per assembled object prevents slicers from dropping
    # individual facial inlays to Z=0. Triangle materials retain the colors.
    try:
        from .prusa_compat import convert
    except ImportError:
        from prusa_compat import convert
    path = Path(path)
    component_path = path.with_name(path.name + ".components.tmp")
    _write_3mf(component_path, parts, groups, thumbnail=thumbnail_path)
    try:
        if component_source_path is not None:
            import shutil
            source_path = Path(component_source_path)
            source_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(component_path, source_path)
        return convert(component_path, path, native=prusa_native)
    finally:
        component_path.unlink(missing_ok=True)


def export_prusa_three_mf(path, assemblies, thumbnail_path=None):
    """Export color volumes plus Prusa-native part and color-slot metadata."""
    return export_three_mf(path, assemblies, thumbnail_path, prusa_native=True)


def validate_3mf(path, strict=True):
    """Read back XML geometry, validate topology, and reference-reader warnings.

    Strict mode requires official lib3mf package and raises if any warning exists.
    This detects invalid XML/mesh topology, not all physical printing limitations.
    """
    import numpy as np
    import trimesh
    with ZipFile(path) as package:
        assert package.testzip() is None
        for entry in ("[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"):
            assert entry in package.namelist(), entry
        model = ET.fromstring(package.read("3D/3dmodel.model"))
    assert model.attrib.get("unit") == "millimeter"
    resources = model.find(_tag("resources"))
    ids = [x.attrib["id"] for x in resources]
    assert len(ids) == len(set(ids))
    objects = {x.attrib["id"]: x for x in resources.findall(_tag("object"))}
    counts = []
    for obj in objects.values():
        mesh = obj.find(_tag("mesh"))
        if mesh is None:
            assert "pid" not in obj.attrib and "pindex" not in obj.attrib
            for component in obj.find(_tag("components")):
                assert component.attrib["objectid"] in objects
            continue
        vertices = list(mesh.find(_tag("vertices")))
        triangles = list(mesh.find(_tag("triangles")))
        edges = {}
        for triangle in triangles:
            face = [int(triangle.attrib[k]) for k in ("v1", "v2", "v3")]
            assert len(set(face)) == 3
            assert all(0 <= v < len(vertices) for v in face)
            for a, b in zip(face, face[1:] + face[:1]):
                key = tuple(sorted((a, b)))
                n, orientation = edges.get(key, (0, 0))
                edges[key] = (n + 1, orientation + (1 if a < b else -1))
        assert all(n == 2 and orientation == 0 for n, orientation in edges.values()), obj.attrib.get("name")
        coords = np.asarray([[float(v.attrib[k]) for k in "xyz"] for v in vertices])
        faces = np.asarray([[int(t.attrib[k]) for k in ("v1", "v2", "v3")] for t in triangles])
        tm = trimesh.Trimesh(vertices=coords, faces=faces, process=False)
        assert tm.is_watertight and tm.is_winding_consistent
        assert tm.volume > 0
        counts.append({"name": obj.attrib.get("name"), "vertices": len(vertices), "triangles": len(triangles),
            "volume_mm3": float(tm.volume), "bounds_mm": tm.bounds.tolist(), "watertight": bool(tm.is_watertight),
            "connected_components": len(tm.split(only_watertight=False))})
    for item in model.find(_tag("build")):
        assert item.attrib["objectid"] in objects
    warnings = lib3mf_check(path) if strict else None
    if strict:
        assert not warnings, warnings
    return {"path": str(path), "mesh_parts": counts, "assembly_count": len(model.find(_tag("build"))),
        "lib3mf_strict": strict, "warnings": warnings}


def lib3mf_check(path):
    """Optional reference-reader check: install official PyPI package lib3mf."""
    from lib3mf import get_wrapper
    model = get_wrapper().CreateModel()
    reader = model.QueryReader("3mf")
    reader.SetStrictModeActive(True)
    reader.ReadFromFile(str(Path(path).resolve()))
    return [reader.GetWarning(i) for i in range(reader.GetWarningCount())]
