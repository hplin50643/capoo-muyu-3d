"""Prusa CLI readback checks for assembled positions, color volumes and palette."""
from pathlib import Path
from zipfile import ZipFile
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as E

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".tools/pythonlibs"))
import numpy as np
from three_mf import validate_3mf

C = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
EXE = ROOT / ".tools/slicer/PrusaSlicer-2.9.7/prusa-slicer-console.exe"
OUT = ROOT / "build/slice_check"


def parts(path):
    with ZipFile(path) as z:
        model = E.fromstring(z.read("3D/3dmodel.model"))
        config = E.fromstring(z.read("Metadata/Slic3r_PE_model.config"))
    configs = {o.attrib["id"]: o for o in config}
    objects = {o.attrib["id"]: o for o in model.find(C+"resources") if o.tag == C+"object"}
    result = {}
    for item in model.find(C+"build"):
        oid = item.attrib["objectid"]
        mesh = objects[oid].find(C+"mesh")
        vertices = np.array([[float(v.attrib[k]) for k in "xyz"] for v in mesh.find(C+"vertices")])
        vals = [float(x) for x in item.attrib.get("transform", "1 0 0 0 1 0 0 0 1 0 0 0").split()]
        matrix = np.array(vals[:9]).reshape(3, 3)
        vertices = vertices @ matrix + vals[9:12]
        faces = np.array([[int(t.attrib[k]) for k in ("v1", "v2", "v3")] for t in mesh.find(C+"triangles")])
        for vol in configs[oid].findall("volume"):
            meta = {m.attrib["key"]: m.attrib["value"] for m in vol.findall("metadata")}
            subset = faces[int(vol.attrib["firstid"]):int(vol.attrib["lastid"])+1]
            points = vertices[np.unique(subset)]
            result[meta["name"]] = {"bounds_mm": [points.min(axis=0).tolist(), points.max(axis=0).tolist()],
                                    "extruder": int(meta["extruder"]), "triangles": len(subset)}
    return result, len(model.find(C+"build"))


def main():
    results = {"slicer": "PrusaSlicer 2.9.7 portable CLI", "printer_profile_validated": False, "native_files": [], "standard_files": []}
    for p in sorted((ROOT / "output").glob("*_Prusa.3mf")):
        readback = OUT / (p.stem + "_readback.3mf")
        ini = OUT / (p.stem + "_palette.ini")
        cmd = [str(EXE), str(p), "--dont-arrange", "--export-3mf", "--output", str(readback), "--save", str(ini)]
        proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        before, count1 = parts(p)
        after, count2 = parts(readback)
        assert before.keys() == after.keys() and count1 == count2
        errors = {name: float(np.abs(np.array(before[name]["bounds_mm"]) - after[name]["bounds_mm"]).max()) for name in before}
        assert max(errors.values()) < 0.001
        assert all(before[n]["extruder"] == after[n]["extruder"] and before[n]["triangles"] == after[n]["triangles"] for n in before)
        with ZipFile(p) as z:
            model = E.fromstring(z.read("3D/3dmodel.model"))
            palette = [b.attrib["displaycolor"] for b in model.find(C+"resources").find(C+"basematerials")]
        text = ini.read_text(encoding="utf-8")
        imported_colors = re.search(r"^filament_colour = (.+)$", text, re.M).group(1).split(";")
        assert imported_colors == palette
        check = validate_3mf(p)
        results["native_files"].append({"file": p.name, "assembly_count": count1, "color_volumes": before,
            "palette": palette, "palette_readback_matches": True, "max_world_bounds_error_mm": max(errors.values()),
            "lib3mf_strict_warnings": check["warnings"], "prusa_exit_code": proc.returncode})
    for p in sorted((ROOT / "output").glob("*_Color.3mf")):
        proc = subprocess.run([str(EXE), str(p), "--info"], capture_output=True, encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        assert proc.returncode == 0
        check = validate_3mf(p)
        objects = proc.stdout.count("number_of_facets")
        assert objects == check["assembly_count"]
        assert proc.stdout.count("manifold = yes") == objects
        (OUT / (p.stem + "_info.log")).write_text(proc.stdout + proc.stderr, encoding="utf-8")
        results["standard_files"].append({"file": p.name, "assembly_count": objects, "all_manifold": True,
            "lib3mf_strict_warnings": check["warnings"], "prusa_exit_code": proc.returncode,
            "note": "One mesh per assembled object retains facial height. Prusa native companion carries editable color volumes and palette."})
    dest = ROOT / "output/prusa_compatibility.json"
    dest.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({"native_files": len(results["native_files"]), "standard_files": len(results["standard_files"]),
        "max_world_bounds_error_mm": max(x["max_world_bounds_error_mm"] for x in results["native_files"])}))


if __name__ == "__main__":
    main()
