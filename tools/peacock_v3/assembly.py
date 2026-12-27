"""Export Peacock top-side assembly files with KiCad 10's Python and pcbnew.

Run assembly.py [board.kicad_pcb] [-o output_dir] [--check]. The PCB supplies
all part identities, population flags, and positions. Only library categories
and reference-specific assembly instructions may come from the V2.1 BOM.
"""

import argparse
import csv
import io
import re
from collections import defaultdict
from pathlib import Path

import pcbnew

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / "PeacockMainV3" / "PeacockMainV3.kicad_pcb"
REFERENCE_BOM = ROOT / "PeacockMainV2_1" / "PeacockMainV2_1-BOM.csv"
PART_FIELDS = ("Value", "Footprint", "Manufacturer", "MPN", "LCSC", "SMT_Populate",
               "JLCPCB Library", "Datasheet", "Assembly Notes")

# Assumed JLC rotations relative to KiCad, from the existing V2.1 CPL.
# Apply the Q1-Q12 convention to *all* identical AO3400A packages, including
# Q15/Q16 which were inconsistent in V2.1. Verify orientation in order preview.
ROTATION_OFFSETS = {
    ("C20917", "SOT-23"): 180,
    ("C5180249", "SOT-23-6"): 180,
    ("C509068", "SOT-23-6"): 180,
    ("C82942", "SOT-23-5"): 180,
    ("C2678753", "TSSOP-28_4.4x9.7mm_P0.65mm"): -90,
}

# Reuse library classes for reference only. Don't propagate old stock claims.
V3_NOTES = {
    ("J15", "FLASH"): "Optional remote FLASH switch. Hand solder wiring to bare pads.",
    ("J16", "USB4145-03-0170-C"): (
        "Manual assembly, no stencil apertures. Apply paste locally to 16 bottom contacts. "
        "Check joints and four plated shell slots. Vertical mating direction +Z."),
    ("U8", "ESP32-C3-MINI-1-N4"): (
        "Confirm stock, assembly and X-ray inspection with supplier. Respect antenna keepout."),
    ("U10", "MSM261S3526Z0CM"): (
        "Confirm stock and assembly process. Keep 0.80 mm bottom port free of solder and flux."),
}


def part_key(fields):
    # A project-local library can be renamed between revisions.
    return (fields["Footprint"].split(":")[-1], fields["Manufacturer"],
            fields["MPN"], fields["LCSC"])


def catalog():
    categories, notes = {}, {}
    with REFERENCE_BOM.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = part_key(row)
            categories[key] = row["JLCPCB Library"]
            for ref in row["Reference"].split(","):
                notes[ref, key, row["Value"], row["SMT_Populate"]] = row["Assembly Notes"]
    return categories, notes


def reference_key(fp):
    return [int(s) if s.isdigit() else s for s in re.split(r"(\d+)", fp.GetReference())]


def export(board):
    categories, notes = catalog()
    origin = board.GetDesignSettings().GetAuxOrigin()
    full, smt = defaultdict(list), defaultdict(list)
    cpl = [("Designator", "Mid X", "Mid Y", "Layer", "Rotation")]
    seen = set()
    parts = {}
    for fp in sorted(board.GetFootprints(), key=reference_key):
        ref = fp.GetReference()
        if not ref or "?" in ref or "," in ref or ref in seen:
            raise ValueError(f"Invalid or duplicate reference {ref!r}")
        seen.add(ref)
        fields = {field.GetName(): field.GetText() for field in fp.GetFields()}
        fields["Value"] = fp.GetValue()
        fields["Footprint"] = fp.GetFPIDAsString()
        for name in ("Manufacturer", "MPN", "LCSC", "Datasheet"):
            fields.setdefault(name, "")
        populate = fields.get("SMT_Populate")
        if populate not in ("Yes", "No"):
            raise ValueError(f"{ref} needs an explicit Yes/No SMT_Populate field")
        key = part_key(fields)
        value = fields["Value"]
        fields.setdefault("JLCPCB Library", categories.get(key, "Unknown" if fields["LCSC"] else "N/A"))
        inherited = notes.get((ref, key, value, populate), "")
        fields.setdefault("Assembly Notes", V3_NOTES.get((ref, value), inherited))
        # Keep mechanical parts, bare contacts and hand-solder parts in the full list.
        full[tuple(fields[name] for name in PART_FIELDS)].append(ref)
        if any(pad.IsOnLayer(pcbnew.B_Paste) for pad in fp.Pads()):
            raise ValueError(f"{ref} has bottom paste on a top-only assembly")
        pasted = any(pad.IsOnLayer(pcbnew.F_Paste) for pad in fp.Pads())
        if populate == "No":
            if pasted:
                raise ValueError(f"{ref} has paste apertures but SMT_Populate=No")
            continue
        if fp.IsDNP() or fp.IsExcludedFromBOM() or fp.IsExcludedFromPosFiles():
            raise ValueError(f"{ref} SMT_Populate=Yes contradicts KiCad exclusions")
        if fp.GetLayer() != pcbnew.F_Cu or not (fp.GetAttributes() & pcbnew.FP_SMD) or not pasted:
            raise ValueError(f"{ref} is not a top-side SMD part with paste")
        package, manufacturer, mpn, lcsc = key
        if not all((value, package, manufacturer, mpn)) or not re.fullmatch(r"C\d+", lcsc):
            raise ValueError(f"{ref} lacks a complete SMT part identity")
        if parts.setdefault(lcsc, key) != key:
            raise ValueError(f"{ref} conflicting MPN, manufacturer or package for {lcsc}")
        smt[value, package, lcsc].append(ref)
        pos = fp.GetPosition() - origin
        offset = ROTATION_OFFSETS.get((lcsc, package), 0)
        angle = round(fp.GetOrientationDegrees() + offset, 4) % 360
        cpl.append((ref, f"{pcbnew.ToMM(pos.x):.6f}mm", f"{pcbnew.ToMM(-pos.y):.6f}mm",
                    "Top", f"{angle:.4f}"))

    if not parts:
        raise ValueError("No SMT placements on board")
    print(f"{len(seen)} references, {len(cpl) - 1} top placements, {len(parts)} SMT part numbers")
    bom = [("Reference", "Qty", *PART_FIELDS)]
    bom.extend((",".join(refs), len(refs), *key) for key, refs in full.items())
    order = [("Comment", "Designator", "Footprint", "JLCPCB Part #")]
    order.extend((value, ",".join(refs), package, lcsc)
                 for (value, package, lcsc), refs in smt.items())
    return {"BOM": bom, "SMT-BOM": order, "CPL": cpl}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path, nargs="?", default=BOARD)
    parser.add_argument("-o", "--output-dir", type=Path, help="default: directory containing board")
    parser.add_argument("--check", action="store_true", help="report stale files without writing")
    args = parser.parse_args()
    if not args.board.is_file():
        parser.error(f"Board not found: {args.board}")
    dest = args.output_dir or args.board.parent
    try:
        files = export(pcbnew.LoadBoard(str(args.board.resolve())))
    except ValueError as error:
        parser.error(str(error))
    if not args.check:
        dest.mkdir(parents=True, exist_ok=True)
    stale = []
    for name, rows in files.items():
        path = dest / f"{args.board.stem}-{name}.csv"
        buf = io.StringIO(newline="")
        csv.writer(buf).writerows(rows)
        if args.check:
            expected = buf.getvalue().replace("\r\n", "\n")
            if not path.is_file() or path.read_text(encoding="utf-8-sig") != expected:
                stale.append(path.name)
        else:
            path.write_bytes(buf.getvalue().encode("utf-8"))
    if stale:
        parser.error("Missing or stale exports: " + ", ".join(stale))


if __name__ == "__main__":
    main()
