"""Create the initial four-layer 4 x 16 MFF2 placement from a KiCad XML netlist.

Run with the Python interpreter shipped with KiCad. This regenerates placement
and deliberately will not replace a PCB that already contains tracks.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

import pcbnew as pcb

HARDWARE = Path(__file__).resolve().parents[1] / "hardware" / "mff2"
NAME = "sim_strip"
ORIGIN = (25.0, 25.0)
SIZE = (250.0, 115.0)
FIRST_X, FIRST_Y = 104.0, 45.0
PITCH_X, PITCH_Y = 10.5, 27.0
CLEARANCE_MM = 0.14


def point(x, y):
    return pcb.VECTOR2I(pcb.FromMM(x), pcb.FromMM(y))


def with_angle(coords):
    return [(*xy, 0) if len(xy) == 2 else xy for xy in coords]


SLOT = {
    "MFF2": [(0, 0)],
    "C": [(4.65, -2.0, 90)],
    "R": [(4.65, 1.4, -90), (-5.28, 5.8, -90)],
    "TVS": [(-3.6, 5.2)],
}

BANK = {
    "CD74HC4067M_PassiveCOM": [(69, 0), (85, 0)],
    "C": [(69, -9.6), (85, -9.6)],
}

ROOT = {
    "STRIP_IN": [(29.5, 34)],
    "STRIP_OUT": [(29.5, 83)],
    "SN74HC595D": [(43, 45)],
    "C": [(39.0, 66), (39, 37), (39, 54), (32.9, 69)],
    "R": [(35 + (i % 4) * 4.8, 56 + (i // 4) * 3.0) for i in range(13)],
    "TestPoint": [(35, 114), (40, 114), (45, 114), (50, 114), (55, 114)],
}

INTERFACE = {
    "SN74HC595D": [(44, 74)],
    "SN74LVC1G17DBV": [(59.2, 92.0)],
    "C": [(37.5, 72), (42, 84.7), (62.15, 90.6, -90)],
    "R": [(56.2, 92.55, -90), (61.2, 95.9)],
    "TestPoint": [(58.5, 104)],
}


def placement_group(component):
    path = component.find("sheetpath").get("names")
    ref = component.get("ref")
    if path != "/":
        match = re.fullmatch(r"/SIM (\d{2})/", path)
        if match is None or int(match[1]) >= 64:
            raise ValueError(f"Unexpected sheet path {path}")
        bank, slot = divmod(int(match[1]), 16)
        return "slot", bank, slot
    # References are retained from the original root, interface and 16-slot sheets.
    for bank in range(4):
        if ref in {f"U{2 + 18 * bank}", f"U{3 + 18 * bank}", f"C{5 + 18 * bank}", f"C{6 + 18 * bank}"}:
            return "bank", bank, 0
    if ref in {"U1", "J1", "J2"} or re.fullmatch(r"(?:C[1-4]|R[1-9]|R1[0-3]|TP[1-5])", ref):
        return "root", 0, 0
    return "interface", 0, 0


def load_footprint(library, identity):
    namespace, name = identity.split(":", 1)
    directory = (HARDWARE if namespace == "MultiSIM" else library) / (namespace + ".pretty")
    item = pcb.FootprintLoad(str(directory), name)
    if item is None:
        raise ValueError(f"Could not load {identity}")
    item.SetFPIDAsString(identity)
    return item


def add_footprint(board, library, component, target, path_root):
    identity = component.findtext("footprint")
    if not identity:
        raise ValueError(f"{component.get('ref')} has no footprint")
    fp = load_footprint(library, identity)
    fp.SetReference(component.get("ref"))
    fp.SetValue(component.findtext("value"))
    fp.GetField("Datasheet").SetText(component.findtext("datasheet") or "")
    attributes = fp.GetAttributes() & ~pcb.FP_EXCLUDE_FROM_BOM
    if component.find("property[@name='dnp']") is not None:
        attributes |= pcb.FP_DNP
    fp.SetAttributes(attributes)
    path = pcb.KIID_PATH()
    path.push_back(pcb.KIID(path_root))
    for value in component.find("sheetpath").get("tstamps").strip("/").split("/"):
        if value:
            path.push_back(pcb.KIID(value))
    path.push_back(pcb.KIID(component.findtext("tstamps")))
    fp.SetPath(path)
    x, y, angle = target
    fp.SetPosition(point(x, y))
    fp.SetOrientationDegrees(angle)
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    board.Add(fp)
    return fp


def outline(board):
    x, y = ORIGIN
    width, height = SIZE
    shape = pcb.PCB_SHAPE(board)
    shape.SetShape(pcb.SHAPE_T_RECT)
    shape.SetStart(point(x, y))
    shape.SetEnd(point(x + width, y + height))
    shape.SetLayer(pcb.Edge_Cuts)
    shape.SetWidth(pcb.FromMM(0.05))
    board.Add(shape)


def ground_plane(board):
    x, y = ORIGIN
    width, height = SIZE
    edge = 0.6
    polygon = pcb.ZONE(board)
    polygon.SetLayer(pcb.In1_Cu)
    polygon.SetNet(board.FindNet("/GND"))
    polygon.SetLocalClearance(pcb.FromMM(CLEARANCE_MM))
    polygon.SetPadConnection(pcb.ZONE_CONNECTION_FULL)
    path = polygon.Outline()
    path.NewOutline()
    for px, py in ((x + edge, y + edge), (x + width - edge, y + edge),
                   (x + width - edge, y + height - edge), (x + edge, y + height - edge)):
        path.Append(pcb.FromMM(px), pcb.FromMM(py))
    board.Add(polygon)


def trace(board, net, *points, layer=pcb.F_Cu, width=0.2):
    for start, end in zip(points, points[1:]):
        segment = pcb.PCB_TRACK(board)
        segment.SetStart(start)
        segment.SetEnd(end)
        segment.SetLayer(layer)
        segment.SetWidth(pcb.FromMM(width))
        segment.SetNet(net)
        board.Add(segment)


def through_via(board, net, position):
    via = pcb.PCB_VIA(board)
    via.SetViaType(pcb.VIATYPE_THROUGH)
    via.SetLayerPair(pcb.F_Cu, pcb.B_Cu)
    via.SetPosition(position)
    via.SetWidth(pcb.FromMM(0.6))
    via.SetDrill(pcb.FromMM(0.3))
    via.SetNet(net)
    board.Add(via)


def stitch_ground(board, pad, via_position):
    through_via(board, pad.GetNet(), via_position)
    trace(board, pad.GetNet(), pad.GetPosition(), via_position)


def route_slot(board, card, pull_down, pull_up):
    ground = card.FindPadByNumber("1")
    start = ground.GetPosition()
    stitch_ground(board, ground, pcb.VECTOR2I(start.x - pcb.FromMM(1.55), start.y))

    rst = card.FindPadByNumber("7")
    resistor_input = pull_down.FindPadByNumber("1")
    if rst.GetNetCode() != resistor_input.GetNetCode():
        raise ValueError(f"{card.GetReference()}: RST pull-down on a different net")
    start, end = rst.GetPosition(), resistor_input.GetPosition()
    bend = pcb.VECTOR2I(end.x - (end.y - start.y), start.y)
    trace(board, rst.GetNet(), start, bend, end)
    resistor_ground = pull_down.FindPadByNumber("2")
    start = resistor_ground.GetPosition()
    stitch_ground(board, resistor_ground, pcb.VECTOR2I(start.x, start.y + pcb.FromMM(1.05)))

    center = card.GetPosition()
    x, y = pcb.ToMM(center.x), pcb.ToMM(center.y)
    dio = card.FindPadByNumber("3")
    pull_up_io = pull_up.FindPadByNumber("1")
    vcc = card.FindPadByNumber("8")
    pull_up_vcc = pull_up.FindPadByNumber("2")
    if dio.GetNetCode() != pull_up_io.GetNetCode() or vcc.GetNetCode() != pull_up_vcc.GetNetCode():
        raise ValueError(f"{card.GetReference()}: DIO pull-up must connect C7 to the SIM supply")
    trace(board, dio.GetNet(), dio.GetPosition(), point(x - 4.46, y + 0.635),
          point(x - 4.46, y + 4.155), pull_up_io.GetPosition())

    vcc_net = vcc.GetNet()
    card_via = point(x + 3.15, y - 3.63)
    resistor_via = point(x - 5.28, y + 7.65)
    through_via(board, vcc_net, card_via)
    through_via(board, vcc_net, resistor_via)
    trace(board, vcc_net, vcc.GetPosition(), point(x + 2.76, y - 3.24), card_via)
    trace(board, vcc_net, pull_up_vcc.GetPosition(), resistor_via)
    trace(board, vcc_net, resistor_via, point(x - 4.90, y + 7.27), point(x - 4.90, y + 2.0),
          point(x + 0.73, y - 3.63), card_via, layer=pcb.B_Cu)


def route_interface_options(board, footprints):
    def pad(ref, number):
        return footprints[ref].FindPadByNumber(str(number))

    def route(source, target, *waypoints, layer=pcb.F_Cu, width=0.2):
        start, end = pad(*source), pad(*target)
        if start.GetNetCode() != end.GetNetCode():
            raise ValueError(f"Cannot route different nets: {source} and {target}")
        trace(board, start.GetNet(), start.GetPosition(), *(point(*xy) for xy in waypoints), end.GetPosition(),
              layer=layer, width=width)

    # Pass the controller's 1.8 V clock to the next strip and tap it locally.
    route(("J1", 8), ("J2", 8), (30.5, 51.78), (31.3, 52.58), (31.3, 63.2), (31.3, 90.875),
          (31.3, 98.98), layer=pcb.In2_Cu)
    clk_net = pad("J1", 8).GetNet()
    for ref, via_position in (("R12", point(48.575, 63.2)), ("R79", point(55.35, 90.875))):
        terminal = pad(ref, 1)
        if terminal.GetNetCode() != clk_net.GetNetCode():
            raise ValueError(f"{ref}.1 must connect to the controller clock")
        through_via(board, clk_net, via_position)
        trace(board, clk_net, point(31.3, pcb.ToMM(via_position.y)), via_position, layer=pcb.In2_Cu)
        trace(board, clk_net, via_position, terminal.GetPosition())

    # Keep the bypass and Schmitt path close to the same series resistor.
    route(("R79", 1), ("U75", 2), (57.7875, 91.725))
    junction = (60.375, 94.6)
    route(("R79", 2), ("R80", 1), (56.72, 93.375), (57.055, 93.71), (59.485, 93.71), junction)
    clk_output = pad("U75", 4)
    trace(board, clk_output.GetNet(), clk_output.GetPosition(), point(60.3375, 94.5625), point(*junction))
    route(("U75", 5), ("C79", 1), (60.925, 91.05))
    stitch_ground(board, pad("U75", 3), point(58.85, 92.95))
    stitch_ground(board, pad("C79", 2), point(62.15, 92.15))

    # Direct connector pass-through for the regulated SIM rail and open-drain data.
    route(("J1", 7), ("J2", 7), (28.5, 49.24), (27.6, 50.14),
          (27.6, 97.34), (28.5, 98.24), layer=pcb.B_Cu, width=0.65)
    route(("J1", 10), ("J2", 10), (30.5, 56.86), (31.8, 58.16),
          (31.8, 104.56), (30.5, 105.86), layer=pcb.B_Cu, width=0.25)


def label(board, text, x, y, size=0.9):
    item = pcb.PCB_TEXT(board)
    item.SetText(text)
    item.SetTextSize(point(size, size))
    item.SetTextThickness(pcb.FromMM(0.13))
    item.SetPosition(point(x, y))
    item.SetLayer(pcb.F_SilkS)
    board.Add(item)


def make_board(document, library, path_root):
    board = pcb.BOARD()
    board.SetCopperLayerCount(4)
    board.GetAllNetClasses()["Default"].SetClearance(pcb.FromMM(CLEARANCE_MM))
    board.SetLayerName(pcb.In1_Cu, "GND plane")
    board.SetLayerType(pcb.In1_Cu, pcb.LT_POWER)
    board.SetLayerName(pcb.In2_Cu, "Power / signals")
    outline(board)
    groups = defaultdict(list)
    for item in document.findall("./components/comp"):
        groups[placement_group(item), item.find("libsource").get("part")].append(item)
    by_reference = {}
    templates = {"root": ROOT, "interface": INTERFACE, "bank": BANK, "slot": SLOT}
    for ((section, bank, slot), part), components in groups.items():
        targets = templates[section]
        x = FIRST_X + slot * PITCH_X if section == "slot" else 0
        y = FIRST_Y + bank * PITCH_Y if section in ("bank", "slot") else 0
        coordinates = with_angle(targets[part])
        if len(components) != len(coordinates):
            raise ValueError(f"{section} {bank}:{slot}: {part} placement count does not match netlist")
        components.sort(key=lambda item: int(re.search(r"\d+$", item.get("ref")).group()))
        for component, (dx, dy, angle) in zip(components, coordinates, strict=True):
            fp = add_footprint(board, library, component, (x + dx, y + dy, angle), path_root)
            by_reference[fp.GetReference()] = fp

    for record in document.findall("./nets/net"):
        net = pcb.NETINFO_ITEM(board, record.get("name"))
        board.Add(net)
        for pin in record.findall("node"):
            fp = by_reference[pin.get("ref")]
            matched = [pad for pad in fp.Pads() if pad.GetNumber() == pin.get("pin")]
            if not matched:
                raise ValueError(f"{pin.get('ref')}.{pin.get('pin')}: pad missing from footprint")
            for pad in matched:
                pad.SetNet(net)

    for i in range(64):
        x = FIRST_X + (i % 16) * PITCH_X
        y = FIRST_Y + (i // 16) * PITCH_Y
        label(board, f"SIM{i:02}", x, y + 9.65)
    ground_plane(board)
    for (path, part), components in groups.items():
        if part == "MFF2":
            card, = components
            pull_down, pull_up = sorted(groups[path, "R"], key=lambda item: item.findtext("value"))
            route_slot(board, by_reference[card.get("ref")], by_reference[pull_down.get("ref")],
                       by_reference[pull_up.get("ref")])
    route_interface_options(board, by_reference)
    label(board, "CTRL / IN", 36, 30.4)
    label(board, "CLK 1.8 V", 36, 51.8)
    label(board, "PIN 7: 1.8 V IN", 48, 52.0)
    label(board, "OUT / CASCADE", 45, 117)
    label(board, "SIM VCC: 1.8 V", 49, 110)
    label(board, "CH32V407  |  MFF2 SIM STRIP", 164, 27.4, 1.3)

    for i, (x, y) in enumerate(((42, 29.3), (29.2, 135.8), (270.8, 29.2), (270.8, 135.8)), 1):
        hole = load_footprint(library, "MountingHole:MountingHole_3.2mm_M3")
        hole.SetReference(f"MH{i}")
        hole.Reference().SetVisible(False)
        hole.Value().SetVisible(False)
        hole.SetPosition(point(x, y))
        hole.SetAttributes(hole.GetAttributes() | pcb.FP_BOARD_ONLY | pcb.FP_EXCLUDE_FROM_BOM |
                           pcb.FP_EXCLUDE_FROM_POS_FILES)
        board.Add(hole)
    return board


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist", type=Path, help="KiCad XML netlist of the MFF2 schematic")
    parser.add_argument("--footprints", type=Path, required=True, help="KiCad standard footprint library directory")
    parser.add_argument("--dsn", type=Path, help="also export the initial board as a router DSN")
    parser.add_argument("--output", type=Path, default=HARDWARE / (NAME + ".kicad_pcb"),
                        help="write a new placement file")
    args = parser.parse_args()
    filename = args.output
    if filename.exists() and pcb.LoadBoard(str(filename)).GetTracks():
        raise SystemExit("The PCB contains routes. Move it before regenerating placement.")
    schematic = (HARDWARE / (NAME + ".kicad_sch")).read_text(encoding="utf-8")
    path_root = re.search(r'\(uuid "([^"]+)"\)', schematic).group(1)
    board = make_board(ET.parse(args.netlist), args.footprints, path_root)
    if not pcb.SaveBoard(str(filename), board):
        raise SystemExit("PCB save failed")
    project = filename.with_suffix(".kicad_pro")
    if project.exists():
        settings = json.loads(project.read_text(encoding="utf-8"))
        classes = settings["net_settings"]["classes"]
        next(item for item in classes if item["name"] == "Default")["clearance"] = CLEARANCE_MM
        project.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Placed {len(board.GetFootprints())} footprints on a {SIZE[0]:g} x {SIZE[1]:g} mm four-layer PCB")
    if args.dsn and not pcb.ExportSpecctraDSN(board, str(args.dsn)):
        raise SystemExit("DSN export failed")


if __name__ == "__main__":
    main()
