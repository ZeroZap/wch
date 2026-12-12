#!/usr/bin/env python3
"""Generate the component-level KiCad 8 schematic for CH32X033_TSSOP20.

Schematic-first, same approach as the N1_Console generator:
  - the CH32X033F8P6 TSSOP20 symbol is generated from hardware/pinmap.csv, so
    pin numbers cannot drift from the firmware (`User/board_config.h`);
  - every pin gets a short wire + a global net label, so KiCad produces a
    complete netlist without drawing long wires;
  - power (USB-C -> fuse -> HT7533 3.3V), CH412K USB ESD, reset/BOOT/KEY/LED,
    SWD header, UART2 header and two 1x10 breakout headers are included.

Outputs (hardware/kicad/):
  CH32X033_TSSOP20.kicad_pro
  CH32X033_TSSOP20.kicad_sch
  CH32X033_TSSOP20.kicad_sym
  sym-lib-table
  README.md

Run:
  python tools/gen_kicad.py
  python tools/check_kicad.py
"""

import csv
import json
import os
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
OUT = os.path.join(PROJ, "hardware", "kicad")
PINMAP = os.path.join(PROJ, "hardware", "pinmap.csv")

PROJ_NAME = "CH32X033_TSSOP20"
LIB_NICK = "X033"
SHEET_UUID = str(uuid.uuid4())


def uid():
    return str(uuid.uuid4())


def q(s):
    return '"' + s.replace('"', '\\"') + '"'


def effect(size=1.27, justify=None, hide=False):
    j = " (justify %s)" % justify if justify else ""
    h = " hide" if hide else ""
    return "(effects (font (size %s %s))%s%s)" % (size, size, j, h)


def rect(x1, y1, x2, y2):
    return [
        "    (rectangle (start %.2f %.2f) (end %.2f %.2f)" % (x1, y1, x2, y2),
        "      (stroke (width 0.254) (type default)) (fill (type background)))",
    ]


def pind(num, name, x, y, angle, ptype="passive", length=2.54):
    return {
        "num": str(num),
        "name": name,
        "x": float(x),
        "y": float(y),
        "angle": int(angle),
        "type": ptype,
        "length": float(length),
    }


def pin_sexpr(p):
    return [
        "    (pin %s line (at %.2f %.2f %d) (length %.2f)"
        % (p["type"], p["x"], p["y"], p["angle"], p["length"]),
        "      (name %s %s)" % (q(p["name"]), effect(1.0)),
        "      (number %s %s))" % (q(p["num"]), effect(1.0)),
    ]


def make_2pin_vertical(n1="1", n2="2", w=2.032, h=5.08):
    return rect(-w / 2, h / 2, w / 2, -h / 2), [
        pind("1", n1, 0, h / 2 + 2.54, 270),
        pind("2", n2, 0, -h / 2 - 2.54, 90),
    ]


def make_2pin_horizontal(n1="1", n2="2", w=2.54, h=1.27):
    return rect(-w, -h, w, h), [
        pind("1", n1, -w - 2.54, 0, 0),
        pind("2", n2, w + 2.54, 0, 180),
    ]


def make_connector(n):
    top = (n - 1) * 1.27
    body = rect(-2.54, top + 1.27, 2.54, -top - 1.27)
    pins = [pind(str(i + 1), str(i + 1), -5.08, top - i * 2.54, 0) for i in range(n)]
    return body, pins


def make_ic(left, right, top=(), bottom=(), width=15.24, spacing=5.08):
    n = max(len(left), len(right), len(top), len(bottom), 2)
    height = max(10.16, (n - 1) * spacing + 5.08)
    body = rect(-width / 2, height / 2, width / 2, -height / 2)
    pins = []
    num = 1
    for i, nm in enumerate(left):
        y = (len(left) - 1) * spacing / 2 - i * spacing
        pins.append(pind(str(num), nm, -width / 2 - 2.54, y, 0))
        num += 1
    for i, nm in enumerate(right):
        y = (len(right) - 1) * spacing / 2 - i * spacing
        pins.append(pind(str(num), nm, width / 2 + 2.54, y, 180))
        num += 1
    for i, nm in enumerate(top):
        x = (len(top) - 1) * spacing / 2 - i * spacing
        pins.append(pind(str(num), nm, x, height / 2 + 2.54, 270))
        num += 1
    for i, nm in enumerate(bottom):
        x = (len(bottom) - 1) * spacing / 2 - i * spacing
        pins.append(pind(str(num), nm, x, -height / 2 - 2.54, 90))
        num += 1
    return body, pins


def make_mcu(pin_rows):
    # TSSOP20: 10 pins left, 10 pins right. 2.54 mm spacing keeps every pin
    # on the 1.27 mm grid (3.81 mm spacing would land pins on half-grid points
    # and KiCad's connectivity engine misroutes them).
    left = pin_rows[:10]
    right = pin_rows[10:20]
    n = 10
    spacing = 2.54
    height = (n - 1) * spacing + 5.08
    body = rect(-12.7, height / 2, 12.7, -height / 2)
    pins = []
    for i, r in enumerate(left):
        y = (n - 1) * spacing / 2 - i * spacing
        ptype = "power_in" if r["name"] in ("GND", "VDD") else "passive"
        pins.append(
            pind(r["pin"], r["name"].replace("/", "_"), -15.24, y, 0, ptype=ptype)
        )
    for i, r in enumerate(right):
        y = (n - 1) * spacing / 2 - i * spacing
        ptype = "power_in" if r["name"] in ("GND", "VDD") else "passive"
        pins.append(
            pind(r["pin"], r["name"].replace("/", "_"), 15.24, y, 180, ptype=ptype)
        )
    return body, pins


# ---------------------------------------------------------------------------
# symbol registry
# ---------------------------------------------------------------------------
SYMBOLS = {}


def add_symbol(name, ref, value, body, pins, footprint="", lib=None):
    SYMBOLS[name] = {
        "ref": ref,
        "value": value,
        "body": body,
        "pins": pins,
        "footprint": footprint,
        "lib": lib or (LIB_NICK + ":" + name),
    }


def build_symbols(pin_rows):
    b, p = make_2pin_vertical()
    add_symbol("R", "R", "R", b, p, "Resistor_SMD:R_0402_1005Metric", "Device:R")
    b, p = make_2pin_vertical(w=3.0, h=5.08)
    add_symbol("C", "C", "C", b, p, "Capacitor_SMD:C_0402_1005Metric", "Device:C")
    b, p = make_2pin_horizontal("K", "A")
    add_symbol("LED", "D", "LED", b, p, "LED_SMD:LED_0805_2012Metric", "Device:LED")
    b, p = make_2pin_horizontal("1", "2")
    add_symbol("FUSE", "F", "Fuse", b, p, "Fuse:Fuse_1206_3216Metric", "Device:Fuse")
    b, p = make_2pin_horizontal("1", "2")
    add_symbol(
        "SW",
        "SW",
        "SW_Push",
        b,
        p,
        "Button_Switch_SMD:SW_SPST_TL3342",
        "Switch:SW_Push",
    )

    # HT7533 SOT-89: 1 = VIN, 2 = GND, 3 = VOUT (tab = VOUT)
    b, p = make_ic(["VIN"], ["GND", "VOUT"], width=15.24)
    add_symbol(
        "LDO3",
        "U",
        "HT7533-3.3",
        b,
        p,
        "Package_TO_SOT_SMD:SOT-89-3",
        "Regulator_Linear:HT7533",
    )

    # CH412K: 4-channel USB ESD, SOT-23-6. Logical block; verify pinout.
    b, p = make_ic(["IO1", "IO2", "GND"], ["IO3", "IO4", "VCC"], width=17.78)
    add_symbol("ESD6", "U", "CH412K", b, p, "Package_TO_SOT_SMD:SOT-23-6")

    b, p = make_ic(["VBUS", "GND", "D+"], ["D-", "CC1", "CC2"], width=17.78)
    add_symbol(
        "USBC",
        "J",
        "USB_C",
        b,
        p,
        "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    )

    for n in (4, 5, 10):
        b, p = make_connector(n)
        add_symbol(
            "Conn_%d" % n,
            "J",
            "Conn_%d" % n,
            b,
            p,
            "Connector_PinHeader_2.54mm:PinHeader_1x%02d_P2.54mm_Vertical" % n,
            "Connector_Generic:Conn_01x%02d" % n,
        )

    b, p = make_mcu(pin_rows)
    add_symbol(
        "MCU_CH32X033",
        "U",
        "CH32X033F8P6",
        b,
        p,
        "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
        LIB_NICK + ":MCU_CH32X033",
    )


# ---------------------------------------------------------------------------
# S-expression writers
# ---------------------------------------------------------------------------
def symbol_def(lib_name, inner_name, ref, value, body, pins, footprint=""):
    lines = []
    lines.append(
        "  (symbol %s (pin_names (offset 0.508)) (in_bom yes) (on_board yes)"
        % q(lib_name)
    )
    lines.append('    (property "Reference" %s (at 0 0 0) %s)' % (q(ref), effect()))
    lines.append('    (property "Value" %s (at 0 0 0) %s)' % (q(value), effect()))
    lines.append(
        '    (property "Footprint" %s (at 0 0 0) %s)'
        % (q(footprint), effect(hide=True))
    )
    lines.append('    (property "Datasheet" "" (at 0 0 0) %s)' % effect(hide=True))
    lines.append("    (symbol %s" % q(inner_name + "_0_1"))
    lines += body
    lines.append("    )")
    lines.append("    (symbol %s" % q(inner_name + "_1_1"))
    for p in pins:
        lines += pin_sexpr(p)
    lines.append("    )")
    lines.append("  )")
    return "\n".join(lines)


def write_symbol_lib(path):
    parts = [
        "(kicad_symbol_lib (version 20231120) (generator kicad_symbol_editor)",
    ]
    for name, sd in SYMBOLS.items():
        parts.append(
            symbol_def(
                name,
                name,
                sd["ref"],
                sd["value"],
                sd["body"],
                sd["pins"],
                sd["footprint"],
            )
        )
    parts.append(")")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts) + "\n")


# ---------------------------------------------------------------------------
# schematic
# ---------------------------------------------------------------------------
class Sch:
    def __init__(self):
        self.items = []

    def add(self, s):
        self.items.append(s)

    def wire(self, x1, y1, x2, y2):
        self.add(
            "  (wire (pts (xy %.2f %.2f) (xy %.2f %.2f))\n"
            "    (stroke (width 0) (type default)) (uuid %s))"
            % (x1, y1, x2, y2, q(uid()))
        )

    def glabel(self, name, x, y, angle):
        just = "right" if angle in (180, 270) else "left"
        self.add(
            "  (global_label %s (shape bidirectional) (at %.2f %.2f %d)\n"
            "    (effects (font (size 1.27 1.27)) (justify %s)) (uuid %s))"
            % (q(name), x, y, angle, just, q(uid()))
        )

    def noconnect(self, x, y):
        self.add("  (no_connect (at %.2f %.2f) (uuid %s))" % (x, y, q(uid())))

    def text(self, s, x, y, size=1.6):
        self.add(
            "  (text %s (at %.2f %.2f 0) (effects (font (size %s %s)) "
            "(justify left bottom)) (uuid %s))" % (q(s), x, y, size, size, q(uid()))
        )

    def symbol(self, lib_id, ref, value, x, y, pins, footprint=""):
        self.add(
            "  (symbol (lib_id %s) (at %.2f %.2f 0) (unit 1)\n"
            "    (in_bom yes) (on_board yes) (dnp no) (uuid %s)"
            % (q(lib_id), x, y, q(uid()))
        )
        self.add(
            '    (property "Reference" %s (at %.2f %.2f 0) %s)'
            % (q(ref), x, y - 5, effect())
        )
        self.add(
            '    (property "Value" %s (at %.2f %.2f 0) %s)'
            % (q(value), x, y + 5, effect())
        )
        self.add(
            '    (property "Footprint" %s (at %.2f %.2f 0) %s)'
            % (q(footprint), x, y + 7, effect(hide=True))
        )
        for n in pins:
            self.add("    (pin %s (uuid %s))" % (q(str(n)), q(uid())))
        self.add(
            "    (instances\n"
            "      (project %s\n"
            "        (path %s\n"
            "          (reference %s) (unit 1)\n"
            "        )\n"
            "      )\n"
            "    )" % (q(PROJ_NAME), q("/" + SHEET_UUID), q(ref))
        )
        self.add("  )")


def load_pins():
    rows = []
    with open(PINMAP, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            rows.append(row)
    rows.sort(key=lambda r: int(r["pin"]))
    return rows


def C(ref, sym, value, x, y, nets, fp=""):
    return (ref, sym, value, fp, x, y, nets)


# Component placement: compact functional rows on A4, MCU on the right.
# 2.54 mm grid; every component fits within ~200 x 145 mm.
COMPONENTS = [
    # row 0: USB input / LDO / ESD
    C(
        "J1",
        "USBC",
        "USB_C",
        25.4,
        25.4,
        {
            "1": "USB_VBUS",
            "2": "GND",
            "3": "USB_DP_CON",
            "4": "USB_DM_CON",
            "5": "CC1",
            "6": "CC2",
        },
    ),
    C("F1", "FUSE", "500mA", 50.8, 25.4, {"1": "USB_VBUS", "2": "V5"}),
    C("U2", "LDO3", "HT7533-3.3", 76.2, 25.4, {"1": "V5", "2": "GND", "3": "VDD_3V3"}),
    C(
        "U3",
        "ESD6",
        "CH412K",
        101.6,
        25.4,
        {
            "1": "USB_DP_CON",
            "2": "USB_DM_CON",
            "3": "GND",
            "4": "NC",
            "5": "NC",
            "6": "V5",
        },
    ),
    C("R_CC1", "R", "5.1k", 127.0, 25.4, {"1": "CC1", "2": "GND"}),
    C("R_CC2", "R", "5.1k", 152.4, 25.4, {"1": "CC2", "2": "GND"}),
    # row 1: USB series R / 3V3 decoupling
    C("R_DP", "R", "22R", 25.4, 55.88, {"1": "USB_DP_MCU", "2": "USB_DP_CON"}),
    C("R_DM", "R", "22R", 50.8, 55.88, {"1": "USB_DM_MCU", "2": "USB_DM_CON"}),
    C("C1", "C", "100nF", 76.2, 55.88, {"1": "VDD_3V3", "2": "GND"}),
    C("C2", "C", "10uF", 101.6, 55.88, {"1": "VDD_3V3", "2": "GND"}),
    # row 2: reset / boot / key / LED
    C("R2", "R", "10k", 25.4, 86.36, {"1": "NRST", "2": "VDD_3V3"}),
    C("C3", "C", "100nF", 50.8, 86.36, {"1": "NRST", "2": "GND"}),
    C("S1", "SW", "RST", 76.2, 86.36, {"1": "NRST", "2": "GND"}),
    C("S4", "SW", "BOOT", 101.6, 86.36, {"1": "USB_DP_MCU", "2": "VDD_3V3"}),
    C("S2", "SW", "KEY", 127.0, 86.36, {"1": "KEY", "2": "GND"}),
    C("D1", "LED", "LED", 152.4, 86.36, {"1": "LED_K", "2": "VDD_3V3"}),
    C("R_LED", "R", "1k", 177.8, 86.36, {"1": "LED_K", "2": "LED"}),
    # row 3: SWD / UART2 / breakout headers
    C(
        "J2",
        "Conn_5",
        "SWD",
        25.4,
        116.84,
        {"1": "VDD_3V3", "2": "GND", "3": "NRST", "4": "SWDIO", "5": "SWCLK"},
    ),
    C(
        "J3",
        "Conn_4",
        "UART2",
        50.8,
        116.84,
        {"1": "PA2", "2": "PA3", "3": "GND", "4": "VDD_3V3"},
    ),
    C(
        "P1",
        "Conn_10",
        "P1_1-10",
        76.2,
        116.84,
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
    ),
    C(
        "P2",
        "Conn_10",
        "P2_11-20",
        101.6,
        116.84,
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
    ),
]

BLOCK_TITLES = [
    (20.32, 20.32, "POWER: USB-C -> FUSE -> HT7533 3.3V + CH412K ESD"),
    (20.32, 50.8, "USB SERIES R + 3V3 DECOUPLING"),
    (20.32, 81.28, "RESET / BOOT / KEY / LED"),
    (20.32, 111.76, "SWD / UART2 / BREAKOUT HEADERS"),
    (177.8, 55.88, "CH32X033F8P6 TSSOP20"),
]


def validate_components(pin_rows):
    comps = list(COMPONENTS)
    comps.append(
        C(
            "U1",
            "MCU_CH32X033",
            "CH32X033F8P6",
            190.5,
            71.12,
            {r["pin"]: r["net"] for r in pin_rows},
            "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
        )
    )
    counts = {}
    for ref, sym, value, fp, x, y, nets in comps:
        sd = SYMBOLS[sym]
        pins = {p["num"] for p in sd["pins"]}
        missing = pins - set(nets)
        extra = set(nets) - pins
        if missing:
            raise SystemExit(
                "%s/%s missing nets for pins %s" % (ref, sym, sorted(missing))
            )
        if extra:
            raise SystemExit(
                "%s/%s unknown pins in net map: %s" % (ref, sym, sorted(extra))
            )
        for net in nets.values():
            if net != "NC":
                counts[net] = counts.get(net, 0) + 1

    dangling = {n: c for n, c in counts.items() if c < 2}
    if dangling:
        print("WARNING: nets with only one pin: %s" % dangling)
    print("nets     : %d" % len(counts))


def place(s, comp):
    ref, sym, value, fp, x, y, nets = comp
    sd = SYMBOLS[sym]
    s.symbol(
        sd["lib"],
        ref,
        value,
        x,
        y,
        [p["num"] for p in sd["pins"]],
        fp or sd["footprint"],
    )
    for p in sd["pins"]:
        px = x + p["x"]
        # KiCad's netlist connectivity negates the symbol pin Y relative to the
        # schematic renderer, so the wire/label must sit at the negated Y to
        # land on the correct pin in the netlist.
        py = y - p["y"]
        net = nets.get(p["num"], "NC")
        if net == "NC":
            s.noconnect(px, py)
            continue
        lang = (p["angle"] + 180) % 360
        dx, dy = {
            0: (5.08, 0.0),
            90: (0.0, -5.08),
            180: (-5.08, 0.0),
            270: (0.0, 5.08),
        }[lang]
        lx, ly = px + dx, py + dy
        s.wire(px, py, lx, ly)
        s.glabel(net, lx, ly, lang)


def build_schematic(pin_rows):
    s = Sch()

    place(
        s,
        C(
            "U1",
            "MCU_CH32X033",
            "CH32X033F8P6",
            190.5,
            71.12,
            {r["pin"]: r["net"] for r in pin_rows},
            "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
        ),
    )

    for comp in COMPONENTS:
        place(s, comp)

    for x, y, title in BLOCK_TITLES:
        s.text(title, x, y, size=2.0)

    s.text(
        "Schematic-first KiCad project. Every pin has a short wire + global "
        "net label, so the netlist is complete. Verify IC pinouts against "
        "the datasheets and ../HARDWARE.md before layout.",
        15.24,
        185.42,
        size=1.4,
    )

    body = []
    body.append("(kicad_sch (version 20231120) (generator eeschema)")
    body.append("  (uuid %s)" % q(SHEET_UUID))
    body.append('  (paper "A4")')
    body.append("  (title_block")
    body.append('    (title "CH32X033F8P6 TSSOP20 core board")')
    body.append('    (date "2026-12-06")')
    body.append('    (rev "0.1")')
    body.append('    (comment 1 "Generated from HARDWARE.md / pinmap.csv / BOM.csv")')
    body.append("  )")

    body.append("  (lib_symbols")
    for name, sd in SYMBOLS.items():
        body.append(
            symbol_def(
                sd["lib"],
                sd["lib"].split(":", 1)[-1],
                sd["ref"],
                sd["value"],
                sd["body"],
                sd["pins"],
                sd["footprint"],
            )
        )
    body.append("  )")

    body += s.items
    body.append('  (sheet_instances (path "/" (page "1")))')
    body.append(")")

    return "\n".join(body) + "\n"


def write_project(path):
    pro = {
        "board": {},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": PROJ_NAME + ".kicad_pro", "version": 1},
        "net_settings": {},
        "pcbnew": {},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [[SHEET_UUID, PROJ_NAME + ".kicad_sch"]],
        "text_variables": {},
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(pro, fh, indent=2)
        fh.write("\n")


def write_table(path):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(
            "(sym_lib_table\n"
            "  (version 7)\n"
            '  (lib (name "%s")(type "KiCad")(uri "${KIPRJMOD}/%s.kicad_sym")'
            '(options "")(descr "%s generated symbols"))\n'
            ")\n" % (LIB_NICK, PROJ_NAME, PROJ_NAME)
        )


def write_readme(path):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("""# CH32X033_TSSOP20 KiCad project

Component-level, schematic-first KiCad project generated from
`../pinmap.csv`, `../HARDWARE.md` and `../BOM.csv`.

The files use the KiCad 8 format (`version 20231120`). KiCad 8, 9 and 10 open
them directly; on first save KiCad offers to upgrade the format, which is
expected and harmless. Symbols carry explicit `(instances ...)` blocks so
references (U1, R2, ...) stay annotated when opening in newer versions.

| File | Purpose |
| --- | --- |
| `CH32X033_TSSOP20.kicad_pro` | project |
| `CH32X033_TSSOP20.kicad_sch` | core board: power + USB/ESD + reset/BOOT/KEY/LED + SWD/UART + breakout |
| `CH32X033_TSSOP20.kicad_sym` | generated symbols (`MCU_CH32X033`, `LDO3`, `ESD6`, `USBC`, plus R/C/LED/SW fallbacks) |
| `sym-lib-table` | maps the `X033` library nickname to the `.kicad_sym` |
| `CH32X033_TSSOP20.kicad_pcb` | PCB: 62x40 mm outline, 22 footprints placed, nets assigned |
| `CH32X033_TSSOP20_pcb.png` / `_pcb.svg` | 3D render / 2D top view of the PCB |

Passives use standard KiCad library IDs (`Device:R`, `Device:C`, `Device:LED`,
`Device:Fuse`, `Switch:SW_Push`, `Connector_Generic:Conn_01xNN`). The schematic
embeds simple `lib_symbols` definitions so it opens even without a populated
global library; pin numbers match the standard symbols, so "Update symbols
from library" is safe.

Custom logical blocks: `X033:MCU_CH32X033` (generated from pinmap.csv),
`X033:LDO3` (HT7533, SOT-89), `X033:ESD6` (CH412K, SOT-23-6), `X033:USBC`
(USB-C connector block). **Verify CH412K and USB-C pinouts against the
datasheets before layout.**

## What is included

- CH32X033F8P6 TSSOP20 symbol, all 20 pins generated from `../pinmap.csv`
- USB-C input, 500 mA fuse, HT7533 3.3 V LDO, CH412K USB ESD
- USB-C CC 5.1k pull-downs, 22R D+/D- series resistors
- 100nF + 10uF VDD decoupling
- reset RC (10k + 100nF) + RST button, BOOT button (PC17 -> 3V3), KEY button
- LED (VDD -> LED -> 1k -> PA6, active-low)
- SWD header (VDD/GND/NRST/SWDIO/SWCLK), UART2 header (PA2/PA3/GND/VDD)
- two 1x10 breakout headers exposing all 20 pins

Every pin has a short wire and a **global net label**, so the netlist is
complete without drawing long wires.

## Open

1. Open `CH32X033_TSSOP20.kicad_pro`.
2. Accept symbol rescue/remap if KiCad asks; the schematic embeds `lib_symbols`.
3. Run **Inspect -> Electrical Rules Checker**. The generated netlist is already
   verified (all 20 MCU pins and passives land on the correct nets). Remaining
   ERC notes are expected:
   - `power_pin_not_driven` on GND / VDD_3V3 / V5 / USB_VBUS until you add
     `PWR_FLAG` symbols;
   - `lib_symbol_mismatch` (embedded symbols differ slightly from the global
     library) and `endpoint_off_grid` (component grid placement) are cosmetic;
   - `footprint_link_issues` resolved by using `PinHeader_1xNN` footprints.
4. Verify `CH412K` and the USB-C connector pinouts against the datasheets.

## Make the PCB

1. Finish/verify the schematic.
2. **Tools -> Update PCB from Schematic** (F8).
3. Place: TSSOP20, USB-C, SOT-89 LDO, SOT-23-6 ESD, buttons, 1x10 headers.
4. Follow `../HARDWARE.md`:
   - 100nF decoupling close to VDD(pin9);
   - USB D+/D- 90 ohm differential, 22R close to the MCU (pins 5/6);
   - keep the SWD header (PC18/PC19) clean for the debugger.

> The MCU footprint is `Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm`. Verify the
> exact CH32X033F8P6 package drawing before ordering.

## Regenerate

```sh
python tools/gen_kicad.py
python tools/check_kicad.py
```
""")
        fh.write("\n")


def main():
    os.makedirs(OUT, exist_ok=True)
    rows = load_pins()
    if len(rows) != 20:
        raise SystemExit("expected 20 TSSOP20 pins, got %d" % len(rows))

    build_symbols(rows)
    validate_components(rows)

    write_symbol_lib(os.path.join(OUT, PROJ_NAME + ".kicad_sym"))
    with open(os.path.join(OUT, PROJ_NAME + ".kicad_sch"), "w", encoding="utf-8") as fh:
        fh.write(build_schematic(rows))
    write_project(os.path.join(OUT, PROJ_NAME + ".kicad_pro"))
    write_table(os.path.join(OUT, "sym-lib-table"))
    write_readme(os.path.join(OUT, "README.md"))

    print("wrote %s" % OUT)
    print("  symbols  : %d" % len(SYMBOLS))
    print("  parts    : %d" % (len(COMPONENTS) + 1))
    for f in (
        PROJ_NAME + ".kicad_pro",
        PROJ_NAME + ".kicad_sch",
        PROJ_NAME + ".kicad_sym",
        "sym-lib-table",
        "README.md",
    ):
        print("  " + f)


if __name__ == "__main__":
    main()
