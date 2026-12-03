"""Generate the editable KiCad schematics and matching symbol library."""
from collections import defaultdict
from dataclasses import dataclass, field
import argparse
import json
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[1]
HARDWARE = ROOT / "hardware"
GRID = 1.27


def uid(*args):
    return str(uuid5(NAMESPACE_URL, "CH32V407-Multi_SIM/" + "/".join(map(str, args))))


def q(value):
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def xy(x, y):
    return f"{x * GRID:.3f} {y * GRID:.3f}"


def property_text(name, value, x, y, hide=False):
    return (f'(property {q(name)} {q(value)} (at {xy(x,y)} 0)'
            f' (effects (font (size 1.016 1.016)){" (hide yes)" if hide else ""}))')


# Pin tuples encode physical number, datasheet name and KiCad electrical type.
def pins(spec):
    kinds = {"i": "input", "o": "output", "t": "tri_state", "p": "passive",
             "b": "bidirectional", "v": "power_in", "s": "power_out", "n": "no_connect"}
    return [(number, name, kinds[kind]) for token in spec.split()
            for number, name, kind in [token.split(":")]]


LIB = {}


def part(key, ref, left, right, footprint="", datasheet="", value=None):
    LIB[key] = (ref, pins(left), pins(right), footprint, datasheet, value or key)


SO16 = "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm"
SO24 = "Package_SO:SOIC-24W_7.5x15.4mm_P1.27mm"
SOT23_5 = "Package_TO_SOT_SMD:SOT-23-5"
SOT23_6 = "Package_TO_SOT_SMD:SOT-23-6"

part("SN74HC595D", "U", "14:SER:i 11:SRCLK:i 12:RCLK:i 13:OE_N:i 10:SRCLR_N:i 16:VCC:v 8:GND:v",
     "15:QA:t 1:QB:t 2:QC:t 3:QD:t 4:QE:t 5:QF:t 6:QG:t 7:QH:t 9:QH_SER:o",
     SO16, "https://www.ti.com/lit/ds/symlink/sn74hc595.pdf")
part("CD74HC4067M", "U", "1:COM:b 10:A0:i 11:A1:i 14:A2:i 13:A3:i 15:E_N:i 24:VCC:v 12:GND:v",
     " ".join(f"{n}:X{i}:p" for i, n in enumerate([9, 8, 7, 6, 5, 4, 3, 2,
                                                  23, 22, 21, 20, 19, 18, 17, 16])),
     SO24, "https://www.ti.com/lit/ds/symlink/cd74hc4067.pdf")
ref, left, right, footprint, datasheet, value = LIB["CD74HC4067M"]
LIB["CD74HC4067M_PassiveCOM"] = (ref, [("1", "COM", "passive"), *left[1:]], right, footprint, datasheet, value)
part("CD74HC4514M", "U", "2:A0:i 3:A1:i 21:A2:i 22:A3:i 23:E_N:i 1:LE:i 24:VCC:v 12:GND:v",
     " ".join(f"{n}:Y{i}:o" for i, n in enumerate([11, 9, 10, 8, 7, 6, 5, 4,
                                                  18, 17, 20, 19, 14, 13, 16, 15])),
     SO24, "https://www.ti.com/lit/ds/symlink/cd74hc4514.pdf")
# SCL pins are strapped to ground as prescribed for the unused channel.
part("TCA9517ADGK", "U", "1:VCCA:v 2:SCLA:p 3:SDAA:b 4:GND:v",
     "8:VCCB:v 7:SCLB:p 6:SDAB:b 5:EN:i", "Package_SO:VSSOP-8_3x3mm_P0.65mm",
     "https://www.ti.com/lit/ds/symlink/tca9517a.pdf")
part("TPS2116DRL", "U", "3:VIN1:v 6:VIN2:v 4:PR1:i 5:MODE:i 1:GND:v",
     "2:VOUT:s 7:VOUT:p 8:ST:o", "Package_TO_SOT_SMD:SOT-583-8",
     "https://www.ti.com/lit/ds/symlink/tps2116.pdf")
part("TPS22919DCK", "U", "1:VIN:v 3:ON:i 2:GND:v", "6:OUT:s 5:QOD:p 4:NC:n",
     "Package_TO_SOT_SMD:SOT-363_SC-70-6", "https://www.ti.com/lit/ds/symlink/tps22919.pdf")
for voltage in ("18", "30"):
    part(f"TLV755{voltage}PDBV", "U", "1:VIN:v 3:EN:i 2:GND:v", "5:OUT:s 4:NC:n", SOT23_5,
         "https://www.ti.com/lit/ds/symlink/tlv755p.pdf")
part("SN74LVC1G04DBV", "U", "2:A:i 5:VCC:v 3:GND:v", "4:Y:o 1:NC:n", SOT23_5)
part("SN74LVC1G17DBV", "U", "2:A:i 5:VCC:v 3:GND:v", "4:Y:o 1:NC:n", SOT23_5)
part("SN74LVC1G08DBV", "U", "1:A:i 2:B:i 5:VCC:v 3:GND:v", "4:Y:o", SOT23_5)
part("SN74LVC1G74DCT", "U", "1:CLK:i 2:D:i 6:CLR_N:i 7:PRE_N:i 8:VCC:v 4:GND:v",
     "5:Q:o 3:Q_N:o", "Package_SO:SSOP-8_2.95x2.8mm_P0.65mm",
     "https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf")
part("SN74LVC2G125DCT", "U", "1:OE1_N:i 2:IN1:i 7:OE2_N:i 6:IN2:i 8:VCC:v 4:GND:v",
     "3:OUT1:t 5:OUT2:t", "Package_SO:SSOP-8_2.95x2.8mm_P0.65mm",
     "https://www.ti.com/lit/ds/symlink/sn74lvc2g125.pdf")
part("2N7002", "Q", "1:G:i", "3:D:p 2:S:p", "Package_TO_SOT_SMD:SOT-23")
part("R", "R", "1:1:p", "2:2:p", "Resistor_SMD:R_0603_1608Metric")
part("C", "C", "1:1:p", "2:2:p", "Capacitor_SMD:C_0603_1608Metric")
part("TVS", "D", "1:IO:p", "2:GND:p", value="TPD1E05U06DPY")
part("TestPoint", "TP", "1:TP:p", "", "TestPoint:TestPoint_Pad_D1.5mm")
part("NanoSIM", "J", "1:C1_VCC:p 2:C2_RST:p 3:C3_CLK:p 5:C5_GND:p", "7:C7_IO:p 6:C6_VPP:p SH:SH:p",
     value="Nano-SIM 6-contact")
part("MFF2", "U", "8:C1_VCC:p 7:C2_RST:p 6:C3_CLK:p 1:C5_GND:p",
     "3:C7_IO:p 5:C4_NC:p 2:C6_NC:p 4:C8_NC:p 9:EP:p",
     "MultiSIM:MFF2_6x5mm_Reference", value="MFF2 UICC (reference package)")
part("DIP_SPST", "SW", "1:1:p", "2:2:p",
     "Button_Switch_THT:SW_DIP_SPSTx01_Slide_6.7x4.1mm_W7.62mm_P2.54mm_LowProfile",
     value="DIP OFF 1.8 V / ON 3.0 V")

CABLE = "1:GND 2:VLOGIC 3:SER 4:SHCP 5:RCLK 6:OE_N 7:EVT5V 8:CLK_IN 9:KEY 10:UART_IO 11:GND"
STRIP_CABLE = CABLE.replace("EVT5V", "V_SIM").replace("CLK_IN", "CLK_IN_1V8").replace("UART_IO", "MODULE_IO")


def connector(key, spec, source=(), footprint="", value=None):
    items = (f"{number}:{name}:{'s' if number in source else 'p'}"
             for token in spec.split() for number, name in [token.split(":")])
    part(key, "J", " ".join(items), "", footprint, value=value)


header11 = "Connector_PinHeader_2.54mm:PinHeader_1x11_P2.54mm_Vertical"
connector("SIM_OUT", CABLE, footprint=header11)
connector("SIM_IN", CABLE, ("1", "2", "7"), footprint=header11)
connector("STRIP_OUT", STRIP_CABLE, footprint=header11)
connector("STRIP_IN", STRIP_CABLE, ("1", "2", "7"), footprint=header11)

EVT = {
    "P7": {1: "EVT5V", 2: "EVT5V", 14: "PC0", 16: "PC2", 21: "PA2", 27: "PC4"},
    "P8": {9: "PC6", 10: "PC7", 11: "PC8", 12: "PC9", 14: "PA9", 21: "PC10",
           23: "PC12", 24: "PD0", 27: "PD3", 28: "PD4", 29: "PD5", 30: "PD6"},
    "P9": {8: "PB10", 12: "PB13", 14: "PB15", 22: "VLOGIC", 27: "GND"},
    "P12": {1: "PD7"},
}
for name, pin_map in EVT.items():
    connector(name, " ".join(f"{number}:{net}" for number, net in pin_map.items()),
              value=f"EVT {name} breakout")


def pin_positions(key):
    _, left, right, *_ = LIB[key]
    for side, listed in ((-1, left), (1, right)):
        for index, item in enumerate(listed):
            yield side, 2 * index - len(listed) + 1, item


def symbol_library(key, embedded):
    ref, left, right, footprint, data, val = LIB[key]
    height = max(len(left), len(right)) + 1
    name = f"MultiSIM:{key}" if embedded else key
    width = 6 if (len(left) + len(right)) <= 2 else 9
    body = (f'(rectangle (start {xy(-width,height)}) (end {xy(width,-height)}) '
            '(stroke (width 0.254) (type default)) (fill (type background)))')
    if key in ("R", "C", "TVS"):
        def line(*points):
            return ('(polyline (pts ' + ' '.join(f'(xy {xy(*point)})' for point in points)
                    + ') (stroke (width 0.254) (type default)) (fill (type none)))')

        if key == "R":
            body = line((-6, 0), (-3, 0)) + line((3, 0), (6, 0))
            body += line((-3, 1), (3, 1), (3, -1), (-3, -1), (-3, 1))
        elif key == "C":
            body = line((-6, 0), (-1, 0)) + line((1, 0), (6, 0))
            body += line((-1, -2), (-1, 2)) + line((1, -2), (1, 2))
        else:
            body = line((-6, 0), (-2, 0)) + line((2, 0), (6, 0))
            body += line((2, -2), (2, 2), (-2, 0), (2, -2))
            body += line((-1, 2), (-2, 1), (-2, -1), (-3, -2))
    units = []
    for side, delta, (number, label, kind) in pin_positions(key):
        units.append(
            f'(pin {kind} line (at {xy(side*(width+3),-delta)} {0 if side < 0 else 180})'
            f' (length {3*GRID:.2f})'
            f' (name {q("" if key in ("R","C","TVS") else label)} (effects (font (size 1.016 1.016))))'
            f' (number {q(number)} (effects (font (size 0.762 0.762)))))'
        )
    return (f'(symbol {q(name)} (pin_names (offset 0.635)) (exclude_from_sim no)'
            f' (in_bom yes) (on_board yes) {property_text("Reference", ref, 0, height+1)}'
            f' {property_text("Value", val, 0, -height-1)}'
            f' {property_text("Footprint", footprint, 0, 0, True)}'
            f' {property_text("Datasheet", data, 0, 0, True)}'
            f' (symbol {q(key+"_0_1")} {body}) (symbol {q(key+"_1_1")} {" ".join(units)}))')


@dataclass
class Sheet:
    name: str
    title: str
    parts: list = field(default_factory=list)
    children: list = field(default_factory=list)
    labels: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    paths: list = field(default_factory=list)
    paper: str = "A3"

    def add(self, key, x, y, nets, value=None, *, dnp=False):
        known = {pin[1] for side, delta, pin in pin_positions(key)}
        if known != nets.keys():
            raise ValueError(f"{key} pin mismatch, unused={known - nets.keys()}, unknown={nets.keys() - known}")
        self.parts.append((key, x, y, nets, value, dnp))

    def rc(self, key, x, y, a, b, value):
        self.add(key, x, y, {"1": a, "2": b}, value)

    def cap(self, x, y, a, value="100nF"):
        self.rc("C", x, y, a, "GND", value)

    def res(self, x, y, a, b, value="10k"):
        self.rc("R", x, y, a, b, value)

    def test(self, x, y, net):
        self.add("TestPoint", x, y, {"TP": net})

    def child(self, name, target, x, y, nets, width=46):
        if set(nets) != {signal for signal, _ in target.labels}:
            raise ValueError(f"{name} has an incomplete hierarchical interface")
        self.children.append((name, target, x, y, nets, width))


def sr(sheet, x, y, serial, qout):
    common = {"SER": serial, "SRCLK": "SHCP", "RCLK": "RCLK", "OE_N": "OE_N",
              "SRCLR_N": "VLOGIC", "VCC": "VLOGIC", "GND": "GND"}
    sheet.add("SN74HC595D", x, y, common | dict(zip(
        ("QA", "QB", "QC", "QD", "QE", "QF", "QG", "QH", "QH_SER"), qout, strict=True)))


def cable(sheet, key, x, y, value, **changes):
    spec = STRIP_CABLE if key in ("STRIP_IN", "STRIP_OUT") else CABLE
    nets = {token.split(":")[1]: token.split(":")[1] for token in spec.split()}
    nets.update(KEY=None, **changes)
    sheet.add(key, x, y, nets, value)


def use(signal, kind="input"):
    return signal, kind


def make_design(mff2=False):
    slot = Sheet("sim_card" if mff2 else "slot", "MFF2 UICC | Class C, 1.8 V" if mff2 else "Nano-SIM slot | Class B/C")
    slot.labels = [use(n) for n in (("V_SIM", "CLK", "RST", "GND") if mff2 else
                                  ("V_SIM", "SLOT_EN", "CLK_BUF", "RST_BUF", "GND"))] + [
        use("IO", "bidirectional")]
    if not mff2:
        populate_switched_slot(slot)
        slot.add("NanoSIM", 240, 55, {
            "C1_VCC": "CARD_VCC", "C2_RST": "CARD_RST", "C3_CLK": "CARD_CLK",
            "C5_GND": "GND", "C7_IO": "IO", "C6_VPP": None, "SH": "GND"})
    common = {"C1_VCC": "V_SIM" if mff2 else "CARD_VCC",
              "C2_RST": "RST" if mff2 else "CARD_RST",
              "C3_CLK": "CLK" if mff2 else "CARD_CLK", "C5_GND": "GND", "C7_IO": "IO"}
    if mff2:
        slot.add("MFF2", 240, 55, common | {"C4_NC": None, "C6_NC": None, "C8_NC": None, "EP": None})
        slot.cap(136, 45, "V_SIM")
        slot.res(136, 62, "RST", "GND", "10k")
        slot.add("TVS", 243, 76, {"IO": "IO", "GND": "GND"})
        slot.notes = [(35, 130, "V_SIM and CLK are shared. The pull-down holds this SIM in reset when deselected."),
                      (35, 136, "MFF2 package pin 1 is C5 (GND). Verify land pattern and EP using the ordered part.")]
    return make_strip(mff2, slot)


def populate_switched_slot(slot):
    slot.add("TPS22919DCK", 72, 40, {
        "VIN": "V_SIM", "ON": "SLOT_EN", "GND": "GND", "OUT": "CARD_VCC", "QOD": "CARD_VCC", "NC": None})
    slot.add("SN74LVC2G125DCT", 72, 77, {
        "OE1_N": "GND", "IN1": "CLK_BUF", "OE2_N": "GND", "IN2": "RST_BUF", "VCC": "CARD_VCC",
        "GND": "GND", "OUT1": "CLK_OUT", "OUT2": "RST_OUT"})
    slot.cap(136, 33, "V_SIM")
    slot.cap(136, 45, "CARD_VCC", "100nF")
    slot.cap(136, 57, "CARD_VCC", "1uF")
    slot.res(136, 76, "CLK_OUT", "CARD_CLK", "33R")
    slot.res(136, 88, "RST_OUT", "CARD_RST", "33R")
    slot.res(136, 100, "CARD_CLK", "GND", "47k")
    slot.res(136, 112, "CARD_RST", "GND", "47k")
    for n, net in enumerate(("CARD_VCC", "CARD_RST", "CARD_CLK", "IO")):
        slot.add("TVS", 243, 76 + n * 10, {"IO": net, "GND": "GND"})
    slot.notes = [(35, 130, "The slot buffer uses the switched card voltage. Inputs must tolerate 3.3 V with VCC off."),
                  (35, 136, "Use contact numbering C1/C2/C3/C5/C7. Assign the exact socket footprint before PCB layout.")]


def make_strip(mff2, slot):
    bank = Sheet("bank", "16-way SIM bank")
    bank.labels = [use(n) for n in ("VLOGIC", "GND", "V_SIM", "A0", "A1", "A2", "A3", "E_N", "CLK")]
    if not mff2:
        bank.labels.append(use("RST"))
    bank.labels.append(use("COM", "bidirectional"))
    addresses = {f"A{i}": f"A{i}" for i in range(4)}
    mux_controls = addresses | {"E_N": "E_N", "VCC": "VLOGIC", "GND": "GND"}
    mux_key = "CD74HC4067M_PassiveCOM" if mff2 else "CD74HC4067M"
    bank.add(mux_key, 74, 51, mux_controls | {"COM": "COM"} | {f"X{i}": f"IO_{i:02}" for i in range(16)})
    if mff2:
        bank.add(mux_key, 74, 112, mux_controls | {"COM": "V_SIM"} |
                 {f"X{i}": f"RST_{i:02}" for i in range(16)})
        bank.notes = [(30, 174, "Both muxes use the same address and enable. One slot receives DIO and RST."),
                      (30, 181, "When a slot is deselected, its RST pull-down keeps the SIM in reset.")]
    else:
        bank.add("CD74HC4514M", 74, 103, addresses | {"E_N": "E_N", "LE": "VLOGIC", "VCC": "VLOGIC",
                 "GND": "GND"} | {f"Y{i}": f"ON_{i:02}" for i in range(16)})
        for y, src in ((147, "CLK"), (167, "RST")):
            bank.add("SN74LVC1G17DBV", 52, y, {
                "A": src, "VCC": "VLOGIC", "GND": "GND", "Y": f"{src}_RAW", "NC": None})
            bank.res(88, y + 10, f"{src}_RAW", f"{src}_BUF", "33R")
    for i in range(2 if mff2 else 4):
        bank.cap(50 + (i % 2) * 42, 190 + (i // 2) * 14, "VLOGIC")
    for i in range(16):
        nets = {n: n for n, _ in slot.labels} | {"IO": f"IO_{i:02}"}
        if mff2:
            nets["RST"] = f"RST_{i:02}"
        else:
            nets["SLOT_EN"] = f"ON_{i:02}"
        bank.child(f"Slot {i:02}", slot, 115 + (i % 4) * 52, 22 + (i // 4) * 40, nets, 37)

    module = Sheet("sim_module_mff2" if mff2 else "sim_module",
                   "64-position MFF2 SIM strip | 1.8 V from controller" if mff2 else "64-slot SIM strip | Rev B")
    clk_input = "CLK_IN_1V8" if mff2 else "CLK_IN"
    input_label = "J IN from controller or upstream strip" if mff2 else "J IN from EVT or upstream strip"
    cable(module, "STRIP_IN" if mff2 else "SIM_IN", 68, 30, input_label, SER="DS_IN")
    cable(module, "STRIP_OUT" if mff2 else "SIM_OUT", 145, 30, "J OUT to second strip", SER="DS_OUT")
    sr(module, 74, 66, "LOCAL_SER", ["E0_N", "E1_N", "E2_N", "E3_N",
                                 "A0", "A1", "A2", "A3", "DS_OUT"])
    for i, net in enumerate(("E0_N", "E1_N", "E2_N", "E3_N", "A0", "A1", "A2", "A3",
                             "DS_IN", "SHCP", "RCLK", clk_input)):
        module.res(65 + (i % 4) * 64, 102 + (i // 4) * 12, net,
                   "VLOGIC" if i < 4 else "GND", "47k")
    module.res(262, 29, "OE_N", "VLOGIC", "47k")
    module.cap(262, 40, "VLOGIC", "10uF")
    for i in range(3):
        module.cap(260, 141 + i * 10, "VLOGIC")
    for i, net in enumerate(("MODULE_IO" if mff2 else "UART_IO", "MODULE_IO", "V_SIM", "RCLK", "DS_OUT")):
        module.test(39 + i * 43, 178, net)
    for i in range(4):
        module.child(f"Bank {i} | slots {16 * i:02}-{16 * i + 15:02}", bank,
                     25 + i * 54, 142, {n: n for n, _ in bank.labels} |
                     {"E_N": f"E{i}_N", "COM": "MODULE_IO"}, 39)
    module.notes = [(30, 194, "Bring-up: fit one bank for 16 slots. Fit four banks for 64 slots."),
                    (30, 201, "For 128 slots, cable J OUT to J IN on the second identical module."),
                    (30, 208, "EVT rails are passed through. V_SIM and card-side I/O stay local to each strip.")]
    if mff2:
        module.notes[2:] = [(30, 208, "Pin 7: regulated 1.8 V SIM supply. Pin 2: 3.3 V logic supply."),
                            (30, 215, "Pin 8: 1.8 V CLK. Pin 10: 1.8 V bidirectional open-drain DIO.")]
        add_mff2_interface(module)
        interface = make_evt()
        return (interface, module), [interface, module, slot]

    lane = Sheet("lane", "SIM strip | power, CLK and I/O")
    lane.labels = [use(n) for n in ("EVT5V", "VLOGIC", "GND", "DS", "SHCP", "RCLK", "OE_N", clk_input)] + [
        use("UART_IO", "bidirectional"), use("COM", "bidirectional"),
        *(use(n, "output") for n in ("V_SIM", "CLK", "RST", "DS_OUT"))]
    reset, power_en, clock_en = "RST", "POWER_EN", "CLOCK_EN"
    sr(lane, 72, 47, "DS", [None, power_en, clock_en, reset, "IO_EN", "CLAMP", None, None, "DS_OUT"])
    module.child("Local interface", lane, 150, 52,
                 {n: n for n, _ in lane.labels}
                 | {"DS": "DS_IN", "COM": "MODULE_IO", "DS_OUT": "LOCAL_SER"}, 54)
    populate_voltage_selector(lane)
    lane.add("SN74LVC1G04DBV", 69, 162,
             {"A": clk_input, "VCC": "VLOGIC", "GND": "GND", "Y": "CLK_FALL", "NC": None})
    lane.add("SN74LVC1G74DCT", 132, 162, {"CLK": "CLK_FALL", "D": clock_en,
             "CLR_N": power_en, "PRE_N": "VLOGIC", "VCC": "VLOGIC", "GND": "GND",
             "Q": "CLK_GATE", "Q_N": None})
    lane.add("SN74LVC1G08DBV", 193, 162, {
        "A": clk_input, "B": "CLK_GATE", "VCC": "VLOGIC", "GND": "GND", "Y": "CLK_DRV"})
    lane.res(260, 162, "CLK_DRV", "CLK", "33R")
    lane.add("TCA9517ADGK", 170, 48, {
             "VCCA": "V_SIM", "SCLA": "GND", "SDAA": "COM",
             "GND": "GND", "VCCB": "VLOGIC", "SCLB": "GND", "SDAB": "UART_IO", "EN": "IO_EN"})
    lane.res(170, 25, "COM", "V_SIM", "4.7k")
    lane.res(170, 70, "UART_IO", "VLOGIC", "4.7k")
    lane.add("2N7002", 171, 84, {"G": "CLAMP", "D": "COM", "S": "GND"})
    lane.cap(260, 137, "V_SIM")
    for i, net in enumerate((power_en, clock_en, reset, "IO_EN", "CLAMP")):
        lane.res(42 + i * 46, 194, net, "GND", "47k")
    for i in range(5):
        lane.cap(42 + i * 43, 205, "VLOGIC")
    for i, net in enumerate(("V_SIM", "COM", "UART_IO", "CLK", "RST")):
        lane.test(42 + i * 43, 216, net)
    lane.notes = [(29, 179, "CLK gate enable is captured on the falling edge. PRE_N high, CLR_N tracks power."),
                  (29, 184, "Set DIP with EVT power disconnected. A strip uses one voltage for every slot.")]

    interface = make_evt()
    return (interface, module), [interface, lane, module, bank, slot]


def add_mff2_interface(module):
    lane = Sheet("lane", "SIM strip interface")
    lane.labels = [use(n) for n in ("DS_IN", "SHCP", "RCLK", "OE_N", "VLOGIC", "GND", "CLK_IN_1V8", "V_SIM")]
    lane.labels += [use("MODULE_IO", "bidirectional"), use("LOCAL_SER", "output"), use("CLK", "output")]
    sr(lane, 72, 47, "DS_IN", [None] * 8 + ["LOCAL_SER"])
    lane.cap(72, 67, "VLOGIC")
    lane.cap(72, 86, "V_SIM", "10uF")
    lane.add("SN74LVC1G17DBV", 166, 108, {
        "A": "CLK_IN_1V8", "VCC": "V_SIM", "GND": "GND", "Y": "CLK_SELECTED", "NC": None}, dnp=True)
    lane.add("C", 166, 125, {"1": "V_SIM", "2": "GND"}, "100nF", dnp=True)
    lane.res(166, 142, "CLK_IN_1V8", "CLK_SELECTED", "0R")
    lane.res(236, 142, "CLK_SELECTED", "CLK", "33R")
    lane.test(72, 113, "CLK")
    lane.notes = [(24, 167, "Each SIM has its own DIO pull-up on the slot side of the mux."),
                  (24, 176, "CLK: fit either the 0R link or the Schmitt buffer with its capacitor."),
                  (24, 185, "Both muxes select the same slot. The RST mux common pins are wired to V_SIM."),
                  (24, 194, "Enable the UART receiver before selecting a slot. RST is released on selection.")]
    module.child("Local interface", lane, 150, 52, {n: n for n, _ in lane.labels}, 54)


def flatten_mff2(module):
    """Put the interface and four switch banks on the main sheet, keeping PCB references."""
    walk(module.name, module, f"/{uid(module.name)}", defaultdict(int), [])
    main = Sheet("sim_strip", module.title, paper="A1")
    main.parts.extend(module.parts)
    main.notes.extend(module.notes)
    main.notes += [(30, 14, "2.54 mm connectors and cascade"),
                   (330, 14, "Local supply, clock and SIM interface")]
    numbered = module.paths[0][3].copy()
    root_path = f"/{uid(main.name)}"
    main.paths.append((main.name, root_path, "1", numbered))

    def copy_parts(sheet, refs, net_map, x_offset, y_offset):
        for key, x, y, nets, value, dnp in sheet.parts:
            main.add(key, x + x_offset, y + y_offset,
                     {pin: net_map.get(net, net) for pin, net in nets.items()}, value, dnp=dnp)
        numbered.extend(refs)

    _, lane, _, _, lane_nets, _ = module.children[4]
    # Keep R79 and R80 on the clock circuit as R78 moves to SIM 00.
    lane_refs = [f"R{int(ref[1:]) + 1}" if ref.startswith("R") else ref for ref in lane.paths[0][3]]
    copy_parts(lane, lane_refs, lane_nets, 307, 0)
    main.notes.extend((x + 307, y, note) for x, y, note in lane.notes)

    bank = module.children[0][1]
    slot = bank.children[0][1]
    slot_instances = slot.paths.copy()
    slot.paths.clear()
    slot.res(290, 51, "IO", "V_SIM", "20k")
    slot.notes.append((35, 143, "C7 DIO is pulled up to 1.8 V by 20k. C2 RST is pulled down to GND by 10k."))
    dio_pullups = ["R78", *(f"R{number}" for number in range(81, 144))]
    for row, (name, _, _, _, nets, _) in enumerate(module.children[:4]):
        x_base = 20 + (row % 2) * 315
        y_base = 225 + (row // 2) * 98
        # Flatten the two mux symbols and their decouplers into one panel per bank.
        parts = [(54, 25), (54, 65), (36, 89), (77, 89)]
        panel = Sheet(bank.name, bank.title, parts=[
            (key, x, y, pins, value, dnp)
            for (key, _, _, pins, value, dnp), (x, y) in zip(bank.parts, parts, strict=True)])
        channel_nets = {f"{signal}_{index:02}": f"{signal}_{row * 16 + index:02}"
                        for index in range(16) for signal in ("IO", "RST")}
        net_map = nets | channel_nets
        copy_parts(panel, bank.paths[row][3], net_map, x_base, y_base)
        main.notes.append((x_base + 17, y_base, name))
        for index, (_, _, _, _, slot_nets, _) in enumerate(bank.children):
            number = row * 16 + index
            slot_name = f"SIM {number:02}"
            main.child(slot_name, slot, x_base + 103 + (index % 4) * 53,
                       y_base + 8 + (index // 4) * 21,
                       {pin: net_map.get(net, net) for pin, net in slot_nets.items()}, 34)
            path = f"{root_path}/{uid(main.name, 'child', slot_name)}"
            slot.paths.append((main.name, path, str(number + 2), slot_instances[number][3] + [dio_pullups[number]]))
    return main, slot


def populate_voltage_selector(lane):
    lane.rc("DIP_SPST", 265, 48, "VLOGIC", "VSEL", "OFF 1.8 V / ON 3.0 V")
    lane.res(265, 65, "VSEL", "GND", "47k")
    for index, voltage in enumerate(("18", "30")):
        lane.add(f"TLV755{voltage}PDBV", 67 + index * 58, 109, {
            "VIN": "EVT5V", "EN": "VLOGIC", "GND": "GND", "OUT": f"RAIL{voltage}", "NC": None})
        lane.cap(67 + index * 58, 124, "EVT5V", "1uF")
        lane.cap(67 + index * 58, 134, f"RAIL{voltage}", "4.7uF")
    lane.add("TPS2116DRL", 181, 109, {"VIN1": "RAIL30", "VIN2": "RAIL18", "PR1": "VSEL",
             "MODE": "VLOGIC", "GND": "GND", "VOUT": "SEL_RAIL", "ST": None})
    lane.cap(181, 124, "SEL_RAIL", "10uF")
    lane.add("TPS22919DCK", 260, 109, {
        "VIN": "SEL_RAIL", "ON": "POWER_EN", "GND": "GND", "OUT": "V_SIM", "NC": None, "QOD": "V_SIM"})
    lane.cap(260, 124, "V_SIM", "1uF")


def make_evt():
    interface = Sheet("evt_carrier", "CH32V407VET-R0 SIM wiring")
    for index, (name, nets) in enumerate(EVT.items()):
        interface.add(name, 73 + index * 62, 54, {net: net for net in nets.values()})
    uart_def = (ROOT / "firmware" / "pins.def").read_text()
    for i, data_p, data_b, latch_p, latch_b in re.findall(
            r"SIM_PIN\((\d), USART\d, ([A-E]), (\d+), ([A-E]), (\d+)\)", uart_def):
        index = int(i)
        cable(interface, "SIM_OUT", 65 + (index % 4) * 66, 104 + (index // 4) * 46,
              f"USART{index + 1} to strip IN", SER="PB13", SHCP="PB15", RCLK=f"P{latch_p}{latch_b}",
              OE_N="PD0", CLK_IN="PC6", UART_IO=f"P{data_p}{data_b}")
    interface.notes = [(35, 201, "Use EVT revision CH32V407VET-R0, schematic page 3. RJ45 and SWD remain on EVT."),
                       (35, 208, "EVT P7 supplies 5 V. Verify the source and header current budget on the bench."),
                       (35, 215, "Passive harness only. Pin 9 is reserved. Pin 10 is the 3.3 V SIM data bus.")]
    return interface


def walk(project, sheet, path, refs, pages):
    page = str(len(pages) + 1)
    pages.append(page)
    numbered = []
    for key, *_ in sheet.parts:
        prefix = LIB[key][0]
        refs[prefix] += 1
        numbered.append(prefix + str(refs[prefix]))
    sheet.paths.append((project, path, page, numbered))
    for name, sub, *_ in sheet.children:
        walk(project, sub, f"{path}/{uid(sheet.name,'child',name)}", refs, pages)


def connection(sheet, token, net, x, y, side):
    if net is None:
        return f'(no_connect (at {xy(x,y)}) (uuid "{uid(sheet.name,token,"nc")}"))'
    end = x + 5 * side
    return (f'(wire (pts (xy {xy(x,y)}) (xy {xy(end,y)})) (stroke (width 0) (type default))'
            f' (uuid "{uid(sheet.name,token,"wire")}"))\n'
            f'(label {q(net)} (at {xy(end,y)} 0) (effects (font (size 1.016 1.016))'
            f' (justify {"right" if side < 0 else "left"} bottom)) (uuid "{uid(sheet.name,token,"label")}"))')


def render(sheet, target):
    entries = sorted({key for key, *_ in sheet.parts})
    data = [f'(kicad_sch (version 20250114) (generator "eeschema") (generator_version "9.0")'
            f' (uuid "{uid(sheet.name)}") (paper {q(sheet.paper)})'
            f' (title_block (title {q(sheet.title)}) (rev "B"))',
            '(lib_symbols ' + "\n".join(symbol_library(key, True) for key in entries) + ')']
    for idx, (key, x, y, nets, val, dnp) in enumerate(sheet.parts):
        ref, left, right, footprint, datasheet, value = LIB[key]
        ref = sheet.paths[0][3][idx]
        center = max(len(left), len(right)) + 1
        pin_width = 9 if len(left) + len(right) > 2 else 6
        instance_id = uid(sheet.name, "part", idx)
        instances = f'(project {q(sheet.paths[0][0])} ' + " ".join(
            f'(path {q(path)} (reference {q(refs[idx])}) (unit 1))'
            for _, path, _, refs in sheet.paths) + ")"
        data.append(f'(symbol (lib_id {q("MultiSIM:"+key)}) (at {xy(x,y)} 0) (unit 1)'
                    f' (in_bom yes) (on_board yes) (dnp {"yes" if dnp else "no"}) (uuid "{instance_id}")'
                    f' {property_text("Reference", ref, x, y-center-2)}'
                    f' {property_text("Value", val or value, x, y+center+2)}'
                    f' {property_text("Footprint", footprint, x, y, True)}'
                    f' {property_text("Datasheet", datasheet, x, y, True)}'
                    + " ".join(f'(pin {q(pin[0])} (uuid "{uid(instance_id,pin[0])}"))'
                               for _, _, pin in pin_positions(key))
                    + f' (instances {instances}))')
        for side, delta, (number, name, _) in pin_positions(key):
            data.append(connection(sheet, f"P{idx}:{number}", nets[name],
                                   x + side * (pin_width + 3), y + delta, side))
    for i, (net, kind) in enumerate(sheet.labels):
        x, y = 19, 18 + 4 * i
        data.append(f'(hierarchical_label {q(net)} (shape {kind}) (at {xy(x,y)} 180)'
                    f' (effects (font (size 1.016 1.016)) (justify right))'
                    f' (uuid "{uid(sheet.name,"hier",net)}"))')
        data.append(connection(sheet, f"H:{net}", net, x, y, 1))
    for name, sub, x, y, pins_map, width in sheet.children:
        sheet_id = uid(sheet.name, "child", name)
        count = len(sub.labels)
        height = (count + 1) * 2
        fields = (property_text("Sheetname", name, x + width / 2, y - 1)
                  + property_text("Sheetfile", sub.name + ".kicad_sch", x + width / 2, y + height + 1))
        items = []
        for index, (label, kind) in enumerate(sub.labels, 1):
            px, py = x, y + index * 2
            items.append(f'(pin {q(label)} {kind} (at {xy(px,py)} 180)'
                         f' (effects (font (size 1.016 1.016)) (justify left))'
                         f' (uuid "{uid(sheet_id,label)}"))')
            data.append(connection(sheet, f"S:{name}:{label}", pins_map[label], px, py, -1))
        instances = f'(project {q(sheet.paths[0][0])} ' + " ".join(
            f'(path {q(path)} (page {q(next(pg for _, sp, pg, _ in sub.paths if sp == path+"/"+sheet_id))}))'
            for _, path, _, _ in sheet.paths) + ")"
        data.append(f'(sheet (at {xy(x,y)}) (size {xy(width,height)})'
                    f' (fields_autoplaced) (stroke (width 0) (type default)) (fill (color 0 0 0 0.0000))'
                    f' (uuid "{sheet_id}") {fields} {" ".join(items)} (instances {instances}))')
    for x, y, note in sheet.notes:
        data.append(f'(text {q(note)} (at {xy(x,y)} 0) (effects (font (size 1.27 1.27))'
                    f' (justify left)) (uuid "{uid(sheet.name,"note",x,y)}"))')
    (target / f"{sheet.name}.kicad_sch").write_text("\n".join(data) + "\n)\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mff2", action="store_true", help="write the separate soldered MFF2 variant")
    args = parser.parse_args()
    target = HARDWARE / "mff2" if args.mff2 else HARDWARE
    target.mkdir(exist_ok=True)
    if args.mff2:
        ref, left, right, _, data, val = LIB["TVS"]
        LIB["TVS"] = (ref, left, right, "MultiSIM:Texas_DPY0002A", data, val)
    roots, sheets = make_design(args.mff2)
    if args.mff2:
        strip, card = flatten_mff2(roots[1])
        roots = (strip,)
        sheets = (strip, card)
    for root in roots:
        if not root.paths:
            walk(root.name, root, f"/{uid(root.name)}", defaultdict(int), [])
        project = root.name + ".kicad_pro"
        project_file = target / project
        if not args.mff2 or not project_file.exists():
            project_file.write_text(
                json.dumps({"meta": {"filename": project, "version": 1}}, indent=2) + "\n",
                encoding="utf-8")
    for sheet in sheets:
        render(sheet, target)
    lib = "(kicad_symbol_lib (version 20241209) (generator kicad_symbol_editor)\n"
    library_parts = sorted({key for sheet in sheets for key, *_ in sheet.parts}) if args.mff2 else (
        key for key in LIB if key not in ("STRIP_IN", "STRIP_OUT", "CD74HC4067M_PassiveCOM"))
    (target / "MultiSIM.kicad_sym").write_text(
        lib + "\n".join(symbol_library(key, False) for key in library_parts) + "\n)\n", encoding="utf-8")
    (target / "sym-lib-table").write_text(
        '(sym_lib_table (version 7) (lib (name "MultiSIM")(type "KiCad")'
        '(uri "$' '{KIPRJMOD}/MultiSIM.kicad_sym")(options "")(descr "SIM daughtercard symbols")))\n',
        encoding="utf-8")


if __name__ == "__main__":
    main()
