"""Generic mesh-to-toolpath smoke check; generated G-code is NOT for printing.

Uses the official portable PrusaSlicer 2.9.7 Windows release and its documented
--help / --help-fff CLI. No printer profile or machine compatibility is claimed.
Run with Python from the project root. Artifacts remain under build/slice_check.
"""
from pathlib import Path
import collections
import json
import os
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / ".tools/slicer/PrusaSlicer-2.9.7/prusa-slicer-console.exe"
OUT = ROOT / "build/slice_check"


def toolpath_analysis(code):
    """Estimate extrusion by feature using XY extrusion moves (omit unretracts)."""
    feature, previous_e, x, y, z = "Unknown", 0.0, 0.0, 0.0, 0.0
    totals, support_z = collections.defaultdict(float), []
    for line in code.splitlines():
        if line.startswith(";TYPE:"):
            feature = line[6:].strip()
            continue
        if not line.startswith(("G1 ", "G0 ", "G92 ")):
            continue
        fields = {k: float(v) for k, v in re.findall(r"([XYZE])([-+]?[0-9]*\.?[0-9]+)", line.split(";")[0])}
        if line.startswith("G92 "):
            previous_e = fields.get("E", previous_e)
            continue
        x, y, z = fields.get("X", x), fields.get("Y", y), fields.get("Z", z)
        if "E" in fields:
            delta = fields["E"] - previous_e
            previous_e = fields["E"]
            if delta > 0 and ("X" in fields or "Y" in fields):
                totals[feature] += delta
                if feature.startswith("Support material"):
                    support_z.append(z)
    return {"extrusion_mm_by_feature": {k: round(v, 2) for k, v in totals.items()},
            "support_extrusion_fraction": round(sum(v for k, v in totals.items() if k.startswith("Support material")) / sum(totals.values()), 4),
            "support_z_range_mm": [min(support_z), max(support_z)] if support_z else None}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not EXE.exists():
        raise FileNotFoundError("Download and extract official https://github.com/prusa3d/PrusaSlicer/releases/download/version_2.9.7/PrusaSlicer-2.9.7.zip into .tools/slicer")
    common = ["--export-gcode", "--nozzle-diameter", "0.4", "--layer-height", "0.2",
              "--first-layer-height", "0.2", "--perimeters", "3", "--fill-density", "15%",
              "--top-solid-layers", "5", "--bottom-solid-layers", "5", "--no-binary-gcode",
              "--gcode-comments", "--center", "110,110", "--bed-shape", "0x0,220x0,220x220,0x220",
              "--threads", "4", "--datadir", str(OUT / "config")]
    report = {"slicer": "PrusaSlicer 2.9.7 portable", "purpose": "Generic mesh slicing smoke test only; G-code is NOT approved for a physical printer", "settings": {"nozzle_mm": 0.4, "layer_mm": 0.2, "perimeters": 3, "infill": "15%", "bed_mm": [220, 220], "body_supports": "automatic snug, 45 degree threshold", "mallet_supports": "automatic snug, 45 degree threshold; rounded shaft suspended above the bed", "cap_supports": "disabled"}, "results": []}
    for name in ["Capoo_Body", "Heart_Mallet", "Bottom_Cap"]:
        source = ROOT / "output/STL" / (name + ".stl")
        dest = OUT / (name + "_CHECK_ONLY.gcode")
        command = [str(EXE), str(source)] + common + ["--output", str(dest)]
        supports_enabled = name in {"Capoo_Body", "Heart_Mallet"}
        if supports_enabled:
            command += ["--support-material", "--support-material-auto", "--support-material-style", "snug",
                        "--support-material-threshold", "45", "--support-material-contact-distance", "0.2"]
        proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=180, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        log = proc.stdout + "\n" + proc.stderr
        (OUT / (name + ".log")).write_text(log, encoding="utf-8")
        (OUT / (name + "_command.json")).write_text(json.dumps(command, ensure_ascii=False, indent=2), encoding="utf-8")
        item = {"name": name, "supports_enabled": supports_enabled, "support_threshold_degrees": 45 if supports_enabled else None, "exit_code": proc.returncode, "gcode_exists": dest.exists(), "warnings": [line for line in log.splitlines() if re.search(r"warning|error|thin|repair", line, re.I)]}
        if dest.exists():
            code = dest.read_text(encoding="utf-8", errors="replace")
            item.update({"bytes": dest.stat().st_size, "layer_change_markers_including_support": code.count(";LAYER_CHANGE"),
                         "toolpath_feature_blocks": dict(collections.Counter(re.findall(r"^;TYPE:(.+)$", code, re.M))),
                         "estimates": re.findall(r"^; (?:estimated printing time|filament used|total filament used)[^\r\n]*", code, re.M)})
            item.update(toolpath_analysis(code))
        report["results"].append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)
    (OUT / "slice_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "DO_NOT_PRINT.txt").write_text("Diagnostic G-code only. Generated with generic defaults, not a verified machine profile. Never send these files to a printer.\n", encoding="utf-8")
    assert all(item["exit_code"] == 0 and item["gcode_exists"] for item in report["results"]), report


if __name__ == "__main__":
    main()
