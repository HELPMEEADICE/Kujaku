"""Compare V3 interfaces, pad nets and exposed SMD lands with KiCad 10 pcbnew.

Run verify.py [v3.kicad_pcb] [--baseline v2_1.kicad_pcb]. The optional
--report-overlaps lists drill/land intersections without failing on them.
Run KiCad DRC with zone refill and schematic parity separately.
"""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

import pcbnew as pcb

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "PeacockMainV2_1" / "PeacockMainV2_1.kicad_pcb"
TARGET = ROOT / "PeacockMainV3" / "PeacockMainV3.kicad_pcb"
LOCKED = ({"H1", "H2", "H3", "H4", "SW1", "SW2", "U8", "U10"}
          | {f"J{i}" for i in range(1, 20) if i != 14})
RENAMED_NETS = {"/Control/A1_SDA": "/Control/A2_SDA",
                "/Control/A1_SCL": "/Control/A2_SCL"}


def footprints(board):
    result = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if not ref or ref in result:
            raise ValueError(f"Missing or duplicate reference: {ref!r}")
        result[ref] = fp
    return result


def graphics(board, layer):
    """Board profile and bus mask openings consist of arcs and lines."""
    items = list(board.GetDrawings())
    for fp in board.GetFootprints():
        items.extend(fp.GraphicalItems())
    result = Counter()
    for item in items:
        if item.GetLayer() != layer:
            continue
        if not isinstance(item, pcb.PCB_SHAPE) or item.GetShape() not in (
                pcb.SHAPE_T_ARC, pcb.SHAPE_T_SEGMENT):
            raise ValueError(f"Unexpected graphic on {item.GetLayerName()}")
        mid = tuple(item.GetArcMid()) if item.GetShape() == pcb.SHAPE_T_ARC else None
        result[tuple(item.GetStart()), mid, tuple(item.GetEnd()), item.GetWidth()] += 1
    return result


def keepouts(board):
    # U8 has an additional antenna keepout inside the footprint.
    result = Counter()
    for owner in [board, *board.GetFootprints()]:
        for zone in owner.Zones():
            if zone.GetIsRuleArea():
                result[zone.GetZoneName(), zone.GetLayerSet().FmtHex(),
                       zone.GetDoNotAllowTracks(), zone.GetDoNotAllowVias(),
                       zone.GetDoNotAllowPads(), zone.GetDoNotAllowFootprints(),
                       zone.GetDoNotAllowZoneFills(), zone.Outline().Format(False)] += 1
    return result


def geometry(fp):
    pads = Counter()
    for pad in fp.Pads():
        pads[pad.GetNumber(), tuple(pad.GetPosition()), pad.GetOrientationDegrees() % 360,
             pad.GetAttribute(), pad.GetLayerSet().FmtHex(), pad.GetDrillShape(),
             tuple(pad.GetDrillSize()), pad.GetEffectivePolygon(pcb.F_Cu).Format(False),
             pad.GetSolderMaskExpansion(pcb.F_Mask), pad.GetSolderMaskExpansion(pcb.B_Mask)] += 1
    return fp.GetLayer(), tuple(fp.GetPosition()), fp.GetOrientationDegrees() % 360, pads


def pad_nets(fp, migrate=False):
    # Preserve repeated MP, SH, exposed and unnumbered pads.
    nets = Counter()
    for pad in fp.Pads():
        number, net = pad.GetNumber(), pad.GetNetname()
        if migrate:
            net = RENAMED_NETS.get(net, net)
            if fp.GetReference() == "R51" and number == "2":
                net = "GND"
        nets[number, net] += 1
    return nets


def compare(old, new):
    errors = []
    for label, board in (("V2.1", old), ("V3", new)):
        settings = board.GetDesignSettings()
        if list(board.GetEnabledLayers().CuStack()) != [pcb.F_Cu, pcb.B_Cu]:
            errors.append(f"{label} must have only F.Cu and B.Cu")
        if settings.GetBoardThickness() != pcb.FromMM(1.60):
            errors.append(f"{label} thickness must be 1.60 mm")
        if pcb.ToMM(settings.GetAuxOrigin()) != (110, 115):
            errors.append(f"{label} auxiliary origin must be (110, 115) mm")
    if old.GetDesignSettings().GetGridOrigin() != new.GetDesignSettings().GetGridOrigin():
        errors.append("Grid origin changed")
    for layer in (pcb.Edge_Cuts, pcb.F_Mask, pcb.B_Mask):
        expected, actual = graphics(old, layer), graphics(new, layer)
        print(f"{new.GetLayerName(layer)} graphics: {actual.total()}")
        if actual != expected:
            errors.append(f"Changed geometry on {new.GetLayerName(layer)}")
    rules = keepouts(new)
    print(f"Rule areas including footprint keepouts: {rules.total()}")
    if rules != keepouts(old):
        errors.append("Rule areas, layers or keepout constraints changed")

    before, after = footprints(old), footprints(new)
    expected_refs = set(before) - {"J14"}
    if set(after) != expected_refs:
        errors.append(f"Unexpected references: {sorted(set(after) - expected_refs)}, "
                      f"missing: {sorted(expected_refs - set(after))}")
    for ref in sorted(LOCKED):
        if ref not in before or ref not in after or geometry(before[ref]) != geometry(after[ref]):
            errors.append(f"{ref} locked location, orientation, pads or drills changed")
    for ref in sorted(expected_refs & set(after)):
        expected = pad_nets(before[ref], migrate=True)
        actual = pad_nets(after[ref])
        if expected != actual:
            errors.append(f"{ref} missing {dict(expected - actual)}, added {dict(actual - expected)}")
        value = "INA226AIDGSR" if ref == "U7" else before[ref].GetValue()
        if after[ref].GetValue() != value:
            errors.append(f"{ref} expected {value}, got {after[ref].GetValue()}")
    if "U7" in after and after["U7"].GetFieldText("MPN") != "INA226AIDGSR":
        errors.append("U7 MPN must be INA226AIDGSR")
    print(f"{len(LOCKED)} locked footprints, {len(after)} references, "
          f"{sum(len(fp.Pads()) for fp in after.values())} pads")
    return errors


def drill_overlaps(board):
    """Test actual drill shapes (including slots), excluding via annular rings."""
    pads = [(fp.GetReference(), pad) for fp in board.GetFootprints() for pad in fp.Pads()]
    holes = [(f"{ref}.{pad.GetNumber()}", pad.GetEffectiveHoleShape())
             for ref, pad in pads if pad.HasHole()]
    holes.extend((f"via {via.GetNetname()}", via.GetEffectiveHoleShape())
                 for via in board.GetTracks() if isinstance(via, pcb.PCB_VIA))
    lands, hits = 0, []
    for ref, pad in pads:
        if pad.GetAttribute() != pcb.PAD_ATTRIB_SMD:
            continue
        for cu, mask in ((pcb.F_Cu, pcb.F_Mask), (pcb.B_Cu, pcb.B_Mask)):
            if not (pad.IsOnLayer(cu) and pad.IsOnLayer(mask)):
                continue
            # With zero expansion, exposed land and copper have identical outlines.
            if pad.GetSolderMaskExpansion(mask) != 0:
                raise ValueError(f"{ref}.{pad.GetNumber()} needs a nonzero mask expansion review")
            lands += 1
            shape = pad.GetEffectiveShape(cu)
            for label, hole in holes:
                if shape.Collide(hole):
                    hits.append(f"{ref}.{pad.GetNumber()} {board.GetLayerName(mask)} / "
                                f"{label} at {pcb.ToMM(hole.GetCenter())} mm")
    name = Path(board.GetFileName()).stem
    print(f"{name}: {len(holes)} via/pad drills vs {lands} exposed SMD lands, {len(hits)} overlaps")
    return sorted(hits)


def routing(board):
    """Planar track length only. No via barrels, pads or zones."""
    lengths, vias = Counter(), Counter()
    for item in board.GetTracks():
        name = item.GetNetname()
        if isinstance(item, pcb.PCB_VIA):
            vias[name] += 1
        else:
            lengths[name] += item.GetLength() / 1e6
    return lengths, vias


def compare_routing(old, new):
    before, after = routing(old), routing(new)
    groups = {
        "All": r".*",
        "Fused feeds": r"/Channels \d/CH\d+_POS",
        "Switched returns": r"/Channels \d/CH\d+_NEG",
        "CH5 feed": r"/Channels 2/CH5_POS",
        "ISENSE": r"/Channels \d/ISENSE_\d+",
        "ISENSE_9": r"/Channels 3/ISENSE_9",
        "PWM": r"PWM_\d+",
        "I2C": r"I2C_(SDA|SCL)",
        "3.3V_SYS": r"3\.3V_SYS",
        "BUCK_BOOT": r"/Power/BUCK_BOOT",
        "BUCK_FB": r"/Power/BUCK_FB",
        "5V_BUCK": r"/Power/5V_BUCK",
    }
    print("Track group             V2.1 mm  vias       V3 mm  vias")
    for label, pattern in groups.items():
        values = [sum(v for n, v in data.items() if re.fullmatch(pattern, n))
                  for data in (*before, *after)]
        print(f"{label:20} {values[0]:10.2f} {values[1]:5}  {values[2]:10.2f} {values[3]:5}")

    errors = []
    required = {f"/Power/BUCK_{name}": 0 for name in ("BOOT", "FB", "SW")}
    for channel in range(1, 13):
        base = f"/Channels {(channel + 2) // 3}/CH{channel}"
        required[base + "_POS"] = 1.00
        required[base + "_NEG"] = 0.75
    for net in required:
        if not after[0][net] or after[1][net]:
            errors.append(f"{net} needs a direct route without vias")
    for t in new.GetTracks():
        net = t.GetNetname()
        if net in required and not isinstance(t, pcb.PCB_VIA):
            if t.GetLayer() != pcb.F_Cu or t.GetWidth() < pcb.FromMM(required[net]):
                errors.append(f"{net} must stay on F.Cu with width >= {required[net]} mm")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", nargs="?", type=Path, default=TARGET)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--report-overlaps", action="store_true", help="only warn on drill/land overlaps")
    args = parser.parse_args()
    for path in (args.baseline, args.board):
        if not path.is_file():
            parser.error(f"Board not found: {path}")
    new = pcb.LoadBoard(str(args.board.resolve()))
    old = pcb.PCB_IO_KICAD_SEXPR().LoadBoard(str(args.baseline.resolve()), None)
    errors = compare(old, new)
    errors.extend(compare_routing(old, new))
    drill_overlaps(old)
    hits = drill_overlaps(new)
    for hit in hits:
        print("Overlap:", hit)
    if hits and not args.report_overlaps:
        errors.append(f"{len(hits)} drill/land overlaps")
    for error in errors:
        print("FAIL:", error, file=sys.stderr)
    if errors:
        return 1
    print("PASS: two copper layers, 1.60 mm, mechanical interfaces and migrated pad nets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
