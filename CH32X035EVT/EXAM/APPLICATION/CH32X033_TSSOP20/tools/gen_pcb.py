#!/usr/bin/env python3
"""Generate a component-level KiCad 10 PCB for CH32X033_TSSOP20.

Reuses the schematic's net maps (`gen_kicad.py`) so the PCB netlist cannot
drift from the schematic. Footprints are simple but dimensionally-correct
enough to place and route; the MCU / USB-C / headers are the key ones.

Run:
  python tools/gen_pcb.py
"""

import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
OUT = os.path.join(PROJ, "hardware", "kicad")

sys.path.insert(0, HERE)
import gen_kicad as g  # noqa: E402


def q(s):
    return '"' + s.replace('"', '\\"') + '"'


def uid():
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# nets
# ---------------------------------------------------------------------------
NETS = set()

MCU_PINS = {}  # pin number -> net
for r in g.load_pins():
    MCU_PINS[int(r["pin"])] = r["net"]
    if r["net"] != "NC":
        NETS.add(r["net"])

COMPONENTS = []  # (ref, sym, value, x, y, nets)
for ref, sym, value, fp, x, y, nm in g.COMPONENTS:
    COMPONENTS.append((ref, sym, value, x, y, nm))
    for n in nm.values():
        if n != "NC":
            NETS.add(n)

NET_IDS = {name: i + 1 for i, name in enumerate(sorted(NETS))}


def net_id(name):
    return NET_IDS.get(name, 0)


# ---------------------------------------------------------------------------
# pad helpers
# ---------------------------------------------------------------------------
def smd(num, x, y, w, h, net, rot=0):
    nid = net_id(net)
    return (
        "    (pad %s smd roundrect (at %.3f %.3f %s) (size %.3f %.3f)\n"
        '      (layers "F.Cu" "F.Mask" "F.Paste") (roundrect_rratio 0.25)\n'
        "      (net %d %s) (uuid %s))"
        % (q(str(num)), x, y, rot, w, h, nid, q(net), q(uid()))
    )


def tht(num, x, y, w, h, drill, net):
    nid = net_id(net)
    return (
        "    (pad %s thru_hole circle (at %.3f %.3f) (size %.3f %.3f) (drill %.3f)\n"
        '      (layers "F.Cu" "B.Cu" "*.Mask") (net %d %s) (uuid %s))'
        % (q(str(num)), x, y, w, h, drill, nid, q(net), q(uid()))
    )


def fp_open(lib, ref, value, x, y, rot=0, attr="smd"):
    return [
        '  (footprint %s (layer "F.Cu")' % q(lib),
        "    (uuid %s)" % q(uid()),
        "    (at %.3f %.3f %s)" % (x, y, rot),
        "    (attr %s)" % attr,
        '    (fp_text reference %s (at 0 -1.27 0) (layer "F.SilkS")'
        " (effects (font (size 1 1) (thickness 0.15))))" % q(ref),
        '    (fp_text value %s (at 0 1.27 0) (layer "F.Fab")'
        " (effects (font (size 1 1) (thickness 0.15))))" % q(value),
    ]


def fp_close():
    return ["  )"]


# ---------------------------------------------------------------------------
# footprint builders
# ---------------------------------------------------------------------------
def build_tssop20(x, y, rot):
    lines = fp_open(
        "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm", "U1", "CH32X033F8P6", x, y, rot
    )
    pitch = 0.65
    top = (10 - 1) * pitch / 2  # 2.925
    for i in range(10):  # pins 1..10 left
        pin = i + 1
        py = top - i * pitch
        lines.append(smd(pin, -3.25, py, 1.4, 0.3, MCU_PINS[pin]))
    for i in range(10):  # pins 11..20 right
        pin = 11 + i
        py = top - i * pitch
        lines.append(smd(pin, 3.25, py, 1.4, 0.3, MCU_PINS[pin]))
    lines.append(
        '    (fp_rect (start -4.5 -3.4) (end 4.5 3.4) (layer "F.Fab")'
        " (stroke (width 0.12) (type default)) (fill none))"
    )
    lines += fp_close()
    return lines


def build_sot89(x, y, rot, nets):
    lines = fp_open("Package_TO_SOT_SMD:SOT-89-3", "U2", "HT7533-3.3", x, y, rot)
    lines.append(smd(1, -1.15, 1.5, 1.2, 0.8, nets["1"]))  # VIN
    lines.append(smd(2, -1.15, 0.0, 1.2, 0.8, nets["2"]))  # GND
    lines.append(smd(3, -1.15, -1.5, 1.2, 0.8, nets["3"]))  # VOUT
    lines.append(smd(3, 0.7, 0.0, 2.2, 1.6, nets["3"]))  # tab = VOUT
    lines.append(
        '    (fp_rect (start -2.3 -2.3) (end 2.3 2.3) (layer "F.Fab")'
        " (stroke (width 0.12) (type default)) (fill none))"
    )
    lines += fp_close()
    return lines


def build_sot236(x, y, rot, nets):
    lines = fp_open("Package_TO_SOT_SMD:SOT-23-6", "U3", "CH412K", x, y, rot)
    for i, pin in enumerate([1, 2, 3]):
        lines.append(smd(pin, -0.95, 0.95 - i * 0.95, 1.2, 0.5, nets[str(pin)]))
    for i, pin in enumerate([4, 5, 6]):
        lines.append(smd(pin, 0.95, 0.95 - i * 0.95, 1.2, 0.5, nets[str(pin)]))
    lines += fp_close()
    return lines


def build_usbc(x, y, rot, nets):
    lines = fp_open("Connector_USB:USB_C_Receptacle_LOGICAL", "J1", "USB_C", x, y, rot)
    order = [1, 2, 3, 4, 5, 6]
    for i, pin in enumerate(order):
        lines.append(smd(pin, -4.0, 3.0 - i * 1.2, 0.6, 0.35, nets[str(pin)]))
    lines.append(
        '    (fp_rect (start -5.5 -2.2) (end 5.5 2.2) (layer "F.Fab")'
        " (stroke (width 0.12) (type default)) (fill none))"
    )
    lines += fp_close()
    return lines


def build_2pad(ref, value, lib, x, y, rot, nets, w, h, gap):
    lines = fp_open(lib, ref, value, x, y, rot)
    lines.append(smd(1, -gap, 0, w, h, nets["1"]))
    lines.append(smd(2, gap, 0, w, h, nets["2"]))
    lines += fp_close()
    return lines


def build_header(ref, value, x, y, rot, nets, n):
    lines = fp_open(
        "Connector_PinHeader_2.54mm:PinHeader_1x%02d_P2.54mm_Vertical" % n,
        ref,
        value,
        x,
        y,
        rot,
        attr="through_hole",
    )
    top = (n - 1) * 2.54 / 2
    for i in range(n):
        lines.append(tht(i + 1, 0, top - i * 2.54, 1.7, 1.7, 1.0, nets[str(i + 1)]))
    lines += fp_close()
    return lines


# ---------------------------------------------------------------------------
# board outline (Edge.Cuts)
# ---------------------------------------------------------------------------
BOARD_W = 62.0
BOARD_H = 40.0


def outline():
    o = 0.0
    pts = [(o, o), (BOARD_W, o), (BOARD_W, BOARD_H), (o, BOARD_H), (o, o)]
    out = []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        out.append(
            "  (gr_line (start %.2f %.2f) (end %.2f %.2f)"
            ' (layer "Edge.Cuts") (width 0.15) (uuid %s))' % (x1, y1, x2, y2, q(uid()))
        )
    return out


# ---------------------------------------------------------------------------
# placement (clean, 2.54 mm grid, generous spacing)
# ---------------------------------------------------------------------------
def build():
    blocks = []

    # MCU center
    blocks += build_tssop20(32.0, 20.0, 0)

    # power chain (left)
    blocks += build_usbc(
        6.0,
        20.0,
        90,
        {
            "1": "USB_VBUS",
            "2": "GND",
            "3": "USB_DP_CON",
            "4": "USB_DM_CON",
            "5": "CC1",
            "6": "CC2",
        },
    )
    blocks += build_2pad(
        "F1",
        "500mA",
        "Fuse:Fuse_1206_3216Metric",
        11.0,
        7.0,
        0,
        {"1": "USB_VBUS", "2": "V5"},
        2.0,
        1.0,
        1.6,
    )
    blocks += build_sot89(16.0, 7.0, 0, {"1": "V5", "2": "GND", "3": "VDD_3V3"})
    blocks += build_sot236(
        22.0,
        7.0,
        0,
        {
            "1": "USB_DP_CON",
            "2": "USB_DM_CON",
            "3": "GND",
            "4": "NC",
            "5": "NC",
            "6": "V5",
        },
    )
    blocks += build_2pad(
        "R_CC1",
        "5.1k",
        "Resistor_SMD:R_0402_1005Metric",
        13.0,
        12.0,
        0,
        {"1": "CC1", "2": "GND"},
        0.5,
        0.55,
        0.55,
    )
    blocks += build_2pad(
        "R_CC2",
        "5.1k",
        "Resistor_SMD:R_0402_1005Metric",
        17.0,
        12.0,
        0,
        {"1": "CC2", "2": "GND"},
        0.5,
        0.55,
        0.55,
    )
    blocks += build_2pad(
        "R_DP",
        "22R",
        "Resistor_SMD:R_0402_1005Metric",
        13.0,
        16.0,
        0,
        {"1": "USB_DP_MCU", "2": "USB_DP_CON"},
        0.5,
        0.55,
        0.55,
    )
    blocks += build_2pad(
        "R_DM",
        "22R",
        "Resistor_SMD:R_0402_1005Metric",
        17.0,
        16.0,
        0,
        {"1": "USB_DM_MCU", "2": "USB_DM_CON"},
        0.5,
        0.55,
        0.55,
    )

    # decoupling near MCU VDD (right side of MCU)
    blocks += build_2pad(
        "C1",
        "100nF",
        "Capacitor_SMD:C_0402_1005Metric",
        28.0,
        12.0,
        0,
        {"1": "VDD_3V3", "2": "GND"},
        0.5,
        0.55,
        0.55,
    )
    blocks += build_2pad(
        "C2",
        "10uF",
        "Capacitor_SMD:C_0603_1608Metric",
        28.0,
        16.0,
        0,
        {"1": "VDD_3V3", "2": "GND"},
        0.9,
        0.9,
        0.8,
    )

    # reset / boot / key / LED (bottom-right)
    blocks += build_2pad(
        "R2",
        "10k",
        "Resistor_SMD:R_0402_1005Metric",
        24.0,
        27.0,
        0,
        {"1": "NRST", "2": "VDD_3V3"},
        0.5,
        0.55,
        0.55,
    )
    blocks += build_2pad(
        "C3",
        "100nF",
        "Capacitor_SMD:C_0402_1005Metric",
        24.0,
        31.0,
        0,
        {"1": "NRST", "2": "GND"},
        0.5,
        0.55,
        0.55,
    )
    blocks += build_2pad(
        "S1",
        "RST",
        "Button_Switch_SMD:SW_SPST_TL3342",
        30.0,
        29.0,
        0,
        {"1": "NRST", "2": "GND"},
        1.6,
        1.6,
        2.3,
    )
    blocks += build_2pad(
        "S4",
        "BOOT",
        "Button_Switch_SMD:SW_SPST_TL3342",
        37.0,
        31.0,
        0,
        {"1": "USB_DP_MCU", "2": "VDD_3V3"},
        1.6,
        1.6,
        2.3,
    )
    blocks += build_2pad(
        "S2",
        "KEY",
        "Button_Switch_SMD:SW_SPST_TL3342",
        45.0,
        31.0,
        0,
        {"1": "KEY", "2": "GND"},
        1.6,
        1.6,
        2.3,
    )
    blocks += build_2pad(
        "D1",
        "LED",
        "LED_SMD:LED_0805_2012Metric",
        46.0,
        20.0,
        0,
        {"1": "LED_K", "2": "VDD_3V3"},
        1.2,
        1.2,
        1.0,
    )
    blocks += build_2pad(
        "R_LED",
        "1k",
        "Resistor_SMD:R_0402_1005Metric",
        46.0,
        25.0,
        0,
        {"1": "LED_K", "2": "LED"},
        0.5,
        0.55,
        0.55,
    )

    # headers (edges)
    blocks += build_header(
        "J2",
        "SWD",
        58.0,
        8.0,
        90,
        {"1": "VDD_3V3", "2": "GND", "3": "NRST", "4": "SWDIO", "5": "SWCLK"},
        5,
    )
    blocks += build_header(
        "J3",
        "UART2",
        58.0,
        24.0,
        90,
        {"1": "PA2", "2": "PA3", "3": "GND", "4": "VDD_3V3"},
        4,
    )
    blocks += build_header(
        "P1",
        "P1_1-10",
        8.0,
        2.0,
        90,
        {
            "1": "LED",
            "2": "PA7",
            "3": "PB1",
            "4": "NRST",
            "5": "USB_DM_MCU",
            "6": "USB_DP_MCU",
            "7": "GND",
            "8": "SWDIO",
            "9": "VDD_3V3",
            "10": "PA9",
        },
        10,
    )
    blocks += build_header(
        "P2",
        "P2_11-20",
        8.0,
        38.0,
        90,
        {
            "1": "PA11",
            "2": "PA10",
            "3": "PC3",
            "4": "PA0",
            "5": "PA1",
            "6": "PA2",
            "7": "PA3",
            "8": "SWCLK",
            "9": "PA4",
            "10": "KEY",
        },
        10,
    )

    return blocks


# ---------------------------------------------------------------------------
# assemble
# ---------------------------------------------------------------------------
LAYERS = [
    (0, "F.Cu", "signal"),
    (4, "In1.Cu", "signal"),
    (6, "In2.Cu", "signal"),
    (8, "In3.Cu", "signal"),
    (10, "In4.Cu", "signal"),
    (2, "B.Cu", "signal"),
    (9, "F.Adhes", "user", "F.Adhesive"),
    (11, "B.Adhes", "user", "B.Adhesive"),
    (13, "F.Paste", "user"),
    (15, "B.Paste", "user"),
    (5, "F.SilkS", "user", "F.Silkscreen"),
    (7, "B.SilkS", "user", "B.Silkscreen"),
    (1, "F.Mask", "user"),
    (3, "B.Mask", "user"),
    (17, "Dwgs.User", "user", "User.Drawings"),
    (19, "Cmts.User", "user", "User.Comments"),
    (21, "Eco1.User", "user", "User.Eco1"),
    (23, "Eco2.User", "user", "User.Eco2"),
    (25, "Edge.Cuts", "user"),
    (27, "Margin", "user"),
    (31, "F.CrtYd", "user", "F.Courtyard"),
    (29, "B.CrtYd", "user", "B.Courtyard"),
    (35, "F.Fab", "user"),
    (33, "B.Fab", "user"),
    (39, "User.1", "user"),
    (41, "User.2", "user"),
    (43, "User.3", "user"),
    (45, "User.4", "user"),
    (47, "User.5", "user"),
    (49, "User.6", "user"),
    (51, "User.7", "user"),
    (53, "User.8", "user"),
    (55, "User.9", "user"),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    parts = []
    parts.append("(kicad_pcb (version 20250513) (generator pcbnew)")
    parts.append("  (general (thickness 1.6))")
    parts.append('  (paper "A4")')
    parts.append(
        '  (title_block (title "CH32X033F8P6 TSSOP20 core board")'
        ' (date "2026-12-06") (rev "0.1"))'
    )
    parts.append("  (layers")
    for lid, name, kind, *rest in LAYERS:
        extra = " %s" % q(rest[0]) if rest else ""
        parts.append("    (%d %s %s%s)" % (lid, q(name), kind, extra))
    parts.append("  )")
    parts.append("  (setup (pad_to_mask_clearance 0))")
    parts.append('  (net 0 "")')
    for name, nid in sorted(NET_IDS.items(), key=lambda kv: kv[1]):
        parts.append("  (net %d %s)" % (nid, q(name)))
    parts.append('  (net_class Default "")')

    parts.extend(build())
    parts.extend(outline())
    parts.append(")")
    path = os.path.join(OUT, "CH32X033_TSSOP20.kicad_pcb")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts) + "\n")
    print("wrote %s" % path)
    print("  nets   : %d" % len(NET_IDS))
    print("  parts  : %d" % (1 + len(COMPONENTS)))


if __name__ == "__main__":
    main()
