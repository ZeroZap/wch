"""Run KiCad ERC and verify the actual hierarchical connectivity."""
import argparse
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class Netlist:
    def __init__(self, filename):
        tree = ET.parse(filename)
        self.components = {}
        self.nets = {}
        self.values = {}
        self.dnp = set()
        for component in tree.findall("./components/comp"):
            path = component.find("sheetpath").get("names")
            part = component.find("libsource").get("part")
            ref = component.get("ref")
            self.components.setdefault((path, part), []).append(ref)
            self.values[ref] = component.findtext("value")
            if component.find("property[@name='dnp']") is not None:
                self.dnp.add(ref)
        for net in tree.findall("./nets/net"):
            for pin in net.findall("node"):
                self.nets[pin.get("ref"), pin.get("pin")] = net.get("name")

    def one(self, path, part):
        refs = self.components.get((path, part), [])
        if len(refs) != 1:
            raise ValueError(f"Expected one {part} on {path}, found {refs}")
        return refs[0]

    def net(self, ref, pin):
        return self.nets[ref, str(pin)]

    def eq(self, ref, pin, value):
        found = self.net(ref, pin)
        if found != value:
            raise ValueError(f"{ref}.{pin}: expected {value}, found {found}")

    def refs(self, path, part):
        return self.components.get((path, part), [])


def carrier(data):
    firmware = (ROOT / "firmware" / "pins.def").read_text(encoding="utf-8")
    lanes = re.findall(r"SIM_PIN\((\d), USART\d, ([A-E]), (\d+), ([A-E]), (\d+)\)", firmware)
    if len(lanes) != 8:
        raise ValueError("Wrong number of lane pin definitions")
    line_nets = set()
    ports = data.refs("/", "SIM_OUT")
    if len(ports) != 8:
        raise ValueError("Wrong number of strip connectors")
    for _, io_port, io_pin, latch_port, latch_pin in lanes:
        latch = f"/P{latch_port}{latch_pin}"
        out, = [port for port in ports if data.net(port, 5) == latch]
        data.eq(out, 3, "/PB13")
        data.eq(out, 4, "/PB15")
        data.eq(out, 6, "/PD0")
        data.eq(out, 7, "/EVT5V")
        data.eq(out, 8, "/PC6")
        data.eq(out, 10, f"/P{io_port}{io_pin}")
        line_nets.update(data.net(out, i) for i in (5, 10))
    if len(line_nets) != 2 * 8:
        raise ValueError("Cross-lane nets on a lane-specific interface pin")


def mff2_frontend(data, rail, ground, dio, clk_input):
    clk_selected = "/CLK_SELECTED"
    resistors = data.refs("/", "R")
    for start, end, value in ((clk_input, clk_selected, "0R"), (clk_selected, "/CLK", "33R")):
        matches = [ref for ref in resistors if ref not in data.dnp and data.values[ref] == value
                   and {data.net(ref, 1), data.net(ref, 2)} == {start, end}]
        if len(matches) != 1:
            raise ValueError(f"Expected one fitted {value} resistor between {start} and {end}")
    if any(dio in (data.net(ref, 1), data.net(ref, 2)) for ref in resistors):
        raise ValueError("DIO bias resistors belong on the individual SIM channels")

    schmitt = data.one("/", "SN74LVC1G17DBV")
    if schmitt not in data.dnp:
        raise ValueError("The clock buffer must be DNP when the bypass is fitted")
    for pin, net in ((2, clk_input), (4, clk_selected), (5, rail), (3, ground)):
        data.eq(schmitt, pin, net)


def module(data, mff2=False):
    connector_in = data.one("/", "STRIP_IN" if mff2 else "SIM_IN")
    connector_out = data.one("/", "STRIP_OUT" if mff2 else "SIM_OUT")
    path_interface = "/" if mff2 else "/Local interface/"
    if mff2:
        registers = data.refs("/", "SN74HC595D")
        control, = [ref for ref in registers if data.net(ref, 14) == data.net(connector_in, 3)]
        sr, = [ref for ref in registers if ref != control]
    else:
        sr = data.one("/", "SN74HC595D")
        control = data.one(path_interface, "SN74HC595D")
    data.eq(control, 14, data.net(connector_in, 3))
    data.eq(sr, 14, data.net(control, 9))
    data.eq(sr, 9, data.net(connector_out, 3))
    if mff2:
        removed = {"TPS22919DCK", "TPS2116DRL", "CD74HC4514M", "DIP_SPST",
                   "SN74LVC1G04DBV", "SN74LVC1G74DCT", "SN74LVC1G08DBV", "TLV75518PDBV",
                   "SN74LVC2G125DCT", "TCA9517ADGK", "2N7002"}
        if any(part in removed for _, part in data.components):
            raise ValueError("Unexpected active interface device on the MFF2 strip")
        rail = "/V_SIM"
        dio = "/MODULE_IO"
        clk_input = "/CLK_IN_1V8"
        data.eq(connector_in, 7, rail)
        data.eq(connector_in, 8, clk_input)
        data.eq(connector_in, 10, dio)
        mff2_frontend(data, rail, data.net(connector_in, 1), dio, clk_input)
    else:
        frontend = data.one(path_interface, "TCA9517ADGK")
        data.eq(frontend, 6, data.net(connector_in, 10))
        data.eq(frontend, 5, data.net(control, 4))
        regulator = data.one(path_interface, "TLV75518PDBV")
        data.eq(regulator, 1, data.net(connector_in, 7))
        data.eq(data.one(path_interface, "SN74LVC1G74DCT"), 2, data.net(control, 2))
        dio = data.net(frontend, 3)
        dip = data.one(path_interface, "DIP_SPST")
        selector = data.one(path_interface, "TPS2116DRL")
        power_interface = data.one(path_interface, "TPS22919DCK")
        rail = data.net(power_interface, 6)
        data.eq(power_interface, 3, data.net(control, 1))
        data.eq(dip, 1, data.net(connector_in, 2))
        data.eq(dip, 2, data.net(selector, 4))
        data.eq(data.one(path_interface, "TLV75530PDBV"), 1, data.net(connector_in, 7))
        data.eq(frontend, 1, rail)
        cable_nets = {data.net(connector_in, i) for i in (1, 2, 3, 4, 5, 6, 7, 8, 10, 11)}
        if rail in cable_nets or dio in cable_nets:
            raise ValueError("Card-voltage rail or card-side I/O is exported on the cascade connector")
    for reg in (control, sr):
        for pin, connector_pin in ((11, 4), (12, 5), (13, 6)):
            data.eq(reg, pin, data.net(connector_in, connector_pin))
    for pin in (1, 2, 4, 5, 6, 7, 8, 10, 11):
        data.eq(connector_out, pin, data.net(connector_in, pin))
    addresses = [data.net(sr, pin) for pin in (4, 5, 6, 7)]
    io_pins = [9, 8, 7, 6, 5, 4, 3, 2, 23, 22, 21, 20, 19, 18, 17, 16]
    enable_pins = [11, 9, 10, 8, 7, 6, 5, 4, 18, 17, 20, 19, 14, 13, 16, 15]
    slot_nets = set()
    ground = data.net(connector_in, 1)
    for bank in range(4):
        path = f"/Bank {bank} | slots {bank * 16:02}-{bank * 16 + 15:02}/"
        enable = data.net(sr, (15, 1, 2, 3)[bank])
        if mff2:
            switches = [ref for ref in data.refs("/", "CD74HC4067M_PassiveCOM") if data.net(ref, 15) == enable]
            by_common = {data.net(ref, 1): ref for ref in switches}
            if len(switches) != 2 or by_common.keys() != {dio, rail}:
                raise ValueError(f"{path}: expected one DIO and one RST switch")
            mux = by_common[dio]
            reset_mux = by_common[rail]
        else:
            mux = data.one(path, "CD74HC4067M")
            data.eq(mux, 1, dio)
            switches = [mux]
            decoder = data.one(path, "CD74HC4514M")
        for switch in switches:
            data.eq(switch, 15, enable)
            data.eq(switch, 24, data.net(connector_in, 2))
            data.eq(switch, 12, ground)
            for pin, net in zip((10, 11, 14, 13), addresses, strict=True):
                data.eq(switch, pin, net)
        if not mff2:
            data.eq(decoder, 23, enable)
            for i, net in enumerate(addresses):
                data.eq(decoder, (2, 3, 21, 22)[i], net)
        for slot in range(16):
            slot_path = f"/SIM {bank * 16 + slot:02}/" if mff2 else path + f"Slot {slot:02}/"
            card = data.one(slot_path, "MFF2" if mff2 else "NanoSIM")
            vcc, rst, clk, gnd, io = (8, 7, 6, 1, 3) if mff2 else (1, 2, 3, 5, 7)
            if mff2:
                data.eq(card, vcc, rail)
                data.eq(card, clk, "/CLK")
                data.eq(card, rst, data.net(reset_mux, io_pins[slot]))
                bias = data.refs(slot_path, "R")
                if len(bias) != 2 or {data.values[ref] for ref in bias} != {"10k", "20k"} or data.dnp.intersection(bias):
                    raise ValueError(f"{slot_path}: expected a fitted 10k pull-down and 20k pull-up")
                pull_down, pull_up = sorted(bias, key=data.values.get)
                data.eq(pull_down, 1, data.net(card, rst))
                data.eq(pull_down, 2, ground)
                data.eq(pull_up, 1, data.net(card, io))
                data.eq(pull_up, 2, rail)
                slot_nets.update(data.net(card, pin) for pin in (io, rst))
            else:
                power = data.one(slot_path, "TPS22919DCK")
                buffer = data.one(slot_path, "SN74LVC2G125DCT")
                data.eq(power, 3, data.net(decoder, enable_pins[slot]))
                data.eq(power, 1, rail)
                data.eq(power, 5, data.net(power, 6))
                data.eq(card, vcc, data.net(power, 6))
                data.eq(buffer, 8, data.net(power, 6))
                slot_nets.update(data.net(card, i) for i in (vcc, rst, clk, io))
            data.eq(card, gnd, ground)
            data.eq(card, io, data.net(mux, io_pins[slot]))
    if len(slot_nets) != (64 * 2 if mff2 else 64 * 4):
        raise ValueError("Unexpected cross-slot nets")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--mff2", action="store_true", help="check the soldered MFF2 variant")
    options = parser.parse_args()
    output = ROOT / "build"
    output.mkdir(exist_ok=True)
    designs = [("evt_carrier", carrier), ("sim_module", module)]
    if options.mff2:
        designs[1] = ("mff2/sim_strip", lambda data: module(data, mff2=True))
    for path, check in designs:
        sheet = Path(path).name
        schematic = ROOT / "hardware" / (path + ".kicad_sch")
        output_netlist = output / (sheet + ".xml")
        subprocess.run([options.kicad_cli, "sch", "erc", "--severity-all", "--exit-code-violations",
                        "--format", "json", "-o", str(output / (sheet + "-erc.json")),
                        str(schematic)], check=True)
        subprocess.run([options.kicad_cli, "sch", "export", "netlist", "--format", "kicadxml",
                        "-o", str(output_netlist), str(schematic)], check=True)
        check(Netlist(output_netlist))
        print(f"{sheet}: ERC and net checks passed")


if __name__ == "__main__":
    main()
