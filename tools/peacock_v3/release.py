"""Validate and export the mainboard prototype with KiCad 10's Python.

Only copy completed outputs to PeacockMainV3 after all checks pass.
The KiCad source files are read-only inputs. Save any edits before running.
"""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
NAME = "PeacockMainV3"
PROJECT = HERE.parents[1] / NAME
BOARD = PROJECT / (NAME + ".kicad_pcb")
SCH = PROJECT / (NAME + ".kicad_sch")
CLI = Path(sys.executable).with_name("kicad-cli.exe")
LAYERS = "F.Cu,B.Cu,F.Paste,F.Mask,B.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts"


def kicad(*args):
    subprocess.run([CLI, *args], cwd=PROJECT, check=True)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def rows(path, key):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        entries = list(csv.DictReader(stream))
    result = {entry[key]: entry for entry in entries}
    check(entries and len(result) == len(entries), f"Empty or duplicate positions in {path}")
    return result


def assembly(out, native):
    subprocess.run([sys.executable, HERE / "assembly.py", BOARD, "-o", out], check=True)
    kicad("pcb", "export", "pos", "--side", "front", "--smd-only", "--exclude-dnp",
          "--use-drill-file-origin", "--format", "csv", "--units", "mm", "-o", native, BOARD)
    pos = rows(native, "Ref")
    cpl = rows(out / f"{NAME}-CPL.csv", "Designator")
    check(cpl.keys() == pos.keys(), f"Population mismatch: {cpl.keys() ^ pos.keys()}")
    for ref, placed in cpl.items():
        check(placed["Layer"].lower() == pos[ref]["Side"] == "top", f"Layer mismatch {ref}")
        for axis in "XY":
            coord = float(placed["Mid " + axis].removesuffix("mm"))
            check(abs(float(pos[ref]["Pos" + axis]) - coord) < 1e-5, f"{ref} {axis} mismatch")
    print(f"PASS: {len(pos)} positions match KiCad (references, side and XY only)", flush=True)


def fabrication(out, fab):
    fab.mkdir()
    kicad("pcb", "export", "gerbers", "--layers", LAYERS, "--use-drill-file-origin",
          "--subtract-soldermask", "--check-zones", "-o", fab, BOARD)
    kicad("pcb", "export", "drill", "--drill-origin", "plot", "--excellon-units", "mm",
          "--excellon-zeros-format", "decimal", "--excellon-oval-format", "route",
          "--excellon-separate-th", "-o", fab, BOARD)
    job = fab / f"{NAME}-job.gbrjob"
    manifest = json.loads(job.read_text(encoding="utf-8"))
    spec = manifest["GeneralSpecs"]
    check(spec["ProjectId"]["Revision"] == "V3" and spec["LayerNumber"] == 2
          and spec["BoardThickness"] == 1.6, "Check Gerber revision or layer stack")
    copper = [(l["Name"], l["Thickness"]) for l in manifest["MaterialStackup"]
              if l["Type"] == "Copper"]
    check(copper == [("F.Cu", 0.035), ("B.Cu", 0.035)], "Check copper thickness")
    layers = {entry["Path"] for entry in manifest["FilesAttributes"]}
    extensions = {".gtl", ".gbl", ".gtp", ".gts", ".gbs", ".gto", ".gbo", ".gm1"}
    check(len(layers) == 8 and {Path(f).suffix for f in layers} == extensions, "Gerber layers")
    # These fixed features check the auxiliary origin and routed slots in both drill sets.
    pth, npth = (fab / f"{NAME}-{kind}.drl" for kind in ("PTH", "NPTH"))
    for drill, points, slots in [(pth, {"X-3.9Y48.0", "X3.9Y48.0"}, 4),
                                 (npth, {"X50.41Y36.25", "X-65.7Y4.2", "X65.7Y4.2",
                                         "X-32.865Y53.631", "X32.865Y53.631"}, 1)]:
        lines = drill.read_text(encoding="utf-8").splitlines()
        check("METRIC" in lines and points.issubset(lines)
              and lines.count("M15") == lines.count("M16") == slots, f"Check {drill.name}")
    expected = layers | {job.name, pth.name, npth.name}
    check({f.name for f in fab.iterdir()} == expected, "Unexpected fabrication files")
    archive = out / f"{NAME}-Gerber.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        for filename in sorted(expected):
            item = fab / filename
            check(item.stat().st_size > 0, f"Empty {filename}")
            z.write(item, filename)
    with ZipFile(archive) as z:
        check(z.testzip() is None and set(z.namelist()) == expected, "Corrupt Gerber ZIP")
    print("PASS: 2 x 35 um, 1.60 mm, eight plots, PTH and NPTH, Gerber job", flush=True)


def main():
    with tempfile.TemporaryDirectory(prefix="peacock-v3-") as temp:
        work = Path(temp)
        out = work / "out"
        out.mkdir()
        regression = subprocess.run([sys.executable, HERE / "verify.py"], check=True,
                                    stdout=subprocess.PIPE)
        print(regression.stdout.decode("ascii").strip().replace("\r\n", "\n"), flush=True)
        (out / f"{NAME}-Checks.rpt").write_bytes(regression.stdout)
        flags = ("--severity-all", "--exit-code-violations")
        for fmt, suffix in (("report", "rpt"), ("json", "json")):
            kicad("sch", "erc", *flags, "--format", fmt, "-o", out / f"{NAME}-ERC.{suffix}", SCH)
            kicad("pcb", "drc", *flags, "--all-track-errors", "--schematic-parity",
                  "--refill-zones", "--format", fmt, "-o", out / f"{NAME}-DRC.{suffix}", BOARD)
        for kind in ("ERC", "DRC"):
            report = json.loads((out / f"{NAME}-{kind}.json").read_text(encoding="utf-8"))
            check(not report["ignored_checks"], f"Review disabled {kind} checks")
            if kind == "ERC":
                check(len(report["sheets"]) == 8, "Expected eight schematic sheets")
            else:
                check(not report["schematic_parity"] and not report["unconnected_items"],
                      "Schematic mismatch or unconnected items")
        assembly(out, work / "native.csv")
        fabrication(out, work / "fab")
        kicad("pcb", "export", "ipcd356", "-o", out / f"{NAME}.d356", BOARD)
        kicad("sch", "export", "pdf", "-o", out / f"{NAME}-Schematic.pdf", SCH)
        for side in ("top", "bottom"):
            kicad("pcb", "render", "--width", "2200", "--height", "1160", "--zoom", "1.74",
                  "--side", side, "--quality", "high", "--background", "transparent",
                  "-o", out / f"{NAME}-{side.title()}.png", BOARD)
        for file in out.iterdir():
            shutil.copyfile(file, PROJECT / file.name)
        print(f"Exported {len(list(out.iterdir()))} files to {PROJECT}")


if __name__ == "__main__":
    main()
