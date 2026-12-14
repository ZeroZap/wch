"""Run KiCad ERC and verify the actual hierarchical connectivity."""
import argparse
from pathlib import Path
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


def module(data):
    connector_in = data.one("/", "STRIP_IN")
    connector_out = data.one("/", "STRIP_OUT")
    registers = data.refs("/", "SN74HC595D")
    control, = [ref for ref in registers if data.net(ref, 14) == data.net(connector_in, 3)]
    sr, = [ref for ref in registers if ref != control]
    data.eq(sr, 14, data.net(control, 9))
    data.eq(sr, 9, data.net(connector_out, 3))
    rail = "/V_SIM"
    dio = "/MODULE_IO"
    clk_input = "/CLK_IN_1V8"
    data.eq(connector_in, 7, rail)
    data.eq(connector_in, 8, clk_input)
    data.eq(connector_in, 10, dio)
    mff2_frontend(data, rail, data.net(connector_in, 1), dio, clk_input)
    for reg in (control, sr):
        for pin, connector_pin in ((11, 4), (12, 5), (13, 6)):
            data.eq(reg, pin, data.net(connector_in, connector_pin))
    for pin in (1, 2, 4, 5, 6, 7, 8, 10, 11):
        data.eq(connector_out, pin, data.net(connector_in, pin))
    addresses = [data.net(sr, pin) for pin in (4, 5, 6, 7)]
    io_pins = [9, 8, 7, 6, 5, 4, 3, 2, 23, 22, 21, 20, 19, 18, 17, 16]
    slot_nets = set()
    ground = data.net(connector_in, 1)
    for bank in range(4):
        path = f"/Bank {bank} | slots {bank * 16:02}-{bank * 16 + 15:02}/"
        enable = data.net(sr, (15, 1, 2, 3)[bank])
        switches = [ref for ref in data.refs("/", "CD74HC4067M_PassiveCOM") if data.net(ref, 15) == enable]
        by_common = {data.net(ref, 1): ref for ref in switches}
        if len(switches) != 2 or by_common.keys() != {dio, rail}:
            raise ValueError(f"{path}: expected one DIO and one RST switch")
        mux = by_common[dio]
        reset_mux = by_common[rail]
        for switch in switches:
            data.eq(switch, 15, enable)
            data.eq(switch, 24, data.net(connector_in, 2))
            data.eq(switch, 12, ground)
            for pin, net in zip((10, 11, 14, 13), addresses, strict=True):
                data.eq(switch, pin, net)
        for slot in range(16):
            slot_path = f"/SIM {bank * 16 + slot:02}/"
            card = data.one(slot_path, "MFF2")
            vcc, rst, clk, gnd, io = (8, 7, 6, 1, 3)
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
            data.eq(card, gnd, ground)
            data.eq(card, io, data.net(mux, io_pins[slot]))
    if len(slot_nets) != 64 * 2:
        raise ValueError("Unexpected cross-slot nets")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--mff2", action="store_true", help="check the soldered MFF2 variant")
    options = parser.parse_args()
    output = ROOT / "build"
    output.mkdir(exist_ok=True)
    designs = [("mff2/sim_strip", module)]
    if not options.mff2:
        designs.extend((("ret_controller/ret_evt_adapter", None), ("ret_controller/ret_controller", None)))
    for path, check in designs:
        sheet = Path(path).name
        schematic = ROOT / "hardware" / (path + ".kicad_sch")
        output_netlist = output / (sheet + ".xml")
        subprocess.run([options.kicad_cli, "sch", "erc", "--severity-all", "--exit-code-violations",
                        "--format", "json", "-o", str(output / (sheet + "-erc.json")),
                        str(schematic)], check=True)
        if check is not None:
            subprocess.run([options.kicad_cli, "sch", "export", "netlist", "--format", "kicadxml",
                            "-o", str(output_netlist), str(schematic)], check=True)
            check(Netlist(output_netlist))
        print(f"{sheet}: ERC{' and net checks' if check is not None else ''} passed")


if __name__ == "__main__":
    main()
