"""Generate the RET6 controller and EVT adapter KiCad schematics."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from draw import LIB, ROOT, Sheet, cable, connector, part, render, symbol_library, uid, walk


TARGET = ROOT / "hardware" / "ret_controller"
LANES = (
    ("PA9", "PC1"), ("PA2", "PC3"), ("PB10", "PC5"), ("PC10", "PA0"),
    ("PC12", "PA1"), ("PC0", "PA3"), ("PC2", "PA8"), ("PC4", "PC13"),
)
EVT_PINS = {
    "RET_P7": {5: "PC13", 11: "PC0", 12: "PC1", 13: "PC2", 14: "PC3", 16: "PA0",
               17: "PA1", 18: "PA2", 19: "PA3", 20: "PA4", 21: "PA5", 24: "PC4", 25: "PC5", 29: "GND"},
    "RET_P9": {1: "VLOGIC", 5: "PB12", 6: "PB13", 8: "PB15", 9: "PB10", 13: "PA8",
               14: "PA9", 21: "PC10", 23: "PC12", 27: "GND"},
    "RET_P12": {6: "PB6", 8: "PB8", 9: "PB9", 10: "GND"},
}
GPIO = {pin: f"SIM_DIO_{i}" for i, (pin, _) in enumerate(LANES, 1)}
GPIO.update({pin: f"LATCH_{i}" for i, (_, pin) in enumerate(LANES, 1)})
GPIO.update(PB13="SER", PB15="SHCP", PB12="OE_N", PB6="CLK_3V3",
            PA4="LOG_TX", PA5="LOG_RX", PB8="CMD_TX", PB9="CMD_RX",
            PA13="SWDIO", PA14="SWCLK", PD14="ETH_LED0", PD15="ETH_LED1")

# WCH CH32V4x7SCH, page 1. These are the bonded LQFP64 pins.
MCU_PINS = """
1:VBAT:v 2:PC13:b 3:PC14:b 4:PC15:b 5:XI:p 6:XO:p 7:NRST:p 8:PC0:b
9:PC1:b 10:PC2:b 11:PC3:b 12:VSSA:v 13:VDDA:v 14:PA0:b 15:PA1:b 16:PA2:b
17:PA3:b 18:VDD_PIN18:v 19:PA4:b 20:PA5:b 21:PA6:b 22:PA7:b 23:PC4:b 24:PC5:b
25:PB0:b 26:PB1:b 27:VDDK:s 28:MDIRN:p 29:MDIRP:p 30:MDITN:p 31:MDITP:p 32:VDD32:v
33:VSS33:v 34:PD8_VDD18:p 35:PB12:b 36:PB13:b 37:PB14:b 38:PB15:b 39:PB11:b 40:PB10:b
41:PD14:b 42:PD15:b 43:PA8:b 44:PA9:b 45:PA10:b 46:PA11:b 47:PA12:b 48:PA13:b
49:VDD49:v 50:PA14:b 51:PA15:b 52:PC10:b 53:PC11:b 54:PC12:b 55:PD2:b 56:PB3:b
57:PB4:b 58:PB5:b 59:PB6:b 60:PB7:b 61:PB8:b 62:PB9:b 63:VSS63:v 64:VDD64:v
""".split()


def define_symbols():
    part("CH32V407RET6", "U", " ".join(MCU_PINS[:32]), " ".join(MCU_PINS[32:]),
         "Package_QFP:LQFP-64_7x7mm_P0.4mm", value="CH32V407RET6 / CH32V467RET6")
    part("USB_C_31_M_12", "J",
         "A4:VBUS_A4:p A9:VBUS_A9:p B4:VBUS_B4:p B9:VBUS_B9:p A5:CC1:p B5:CC2:p A8:SBU1:p B8:SBU2:p",
         "A6:DP1:p B6:DP2:p A7:DM1:p B7:DM2:p A1:GND_A1:p A12:GND_A12:p B1:GND_B1:p B12:GND_B12:p SH:SHIELD:p",
         "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", value="USB-C device | TYPE-C-31-M-12")
    part("TPD2EUSB30A", "D", "1:DP:p 2:DM:p", "3:GND:p",
         "Package_TO_SOT_SMD:Texas_DRT-3", "https://www.ti.com/lit/ds/symlink/tpd2eusb30a.pdf")
    part("2N7002", "Q", "1:G:i", "3:D:p 2:S:p", "Package_TO_SOT_SMD:SOT-23")
    part("RS0104YQ", "U", "1:VCCA:v 2:A1:b 3:A2:b 4:A3:b 5:A4:b 6:NC6:n 7:GND:v",
         "14:VCCB:v 13:B1:b 12:B2:b 11:B3:b 10:B4:b 9:NC9:n 8:OE:i",
         "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
         "https://www.run-ic.com/upload/goods/20230707/202307071652434147.pdf")
    part("SN74LVC244ADW", "U",
         "1:OE1_N:i 2:A1:i 4:A2:i 6:A3:i 8:A4:i 11:A5:i 13:A6:i 15:A7:i 17:A8:i 10:GND:v",
         "19:OE2_N:i 18:Y1:t 16:Y2:t 14:Y3:t 12:Y4:t 9:Y5:t 7:Y6:t 5:Y7:t 3:Y8:t 20:VCC:v",
         "Package_SO:SOIC-20W_7.5x12.8mm_P1.27mm",
         "https://www.ti.com/lit/ds/symlink/sn74lvc244a.pdf")
    part("HR911105A", "J", "1:TD_P:p 2:TD_N:p 3:RD_P:p 4:TX_CT:p 5:RX_CT:p 6:RD_N:p",
         "7:NC:n 8:GND:p 9:LED1_A:p 10:LED1_K:p 11:LED0_K:p 12:LED0_A:p SH:SHIELD:p",
         "Connector_RJ:RJ45_Hanrun_HR911105A_Horizontal")
    part("HSE_25MHz", "Y", "1:XI:p 2:GND2:p", "3:XO:p 4:GND4:p",
         "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", value="25MHz")
    terminal = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal"
    connector("SIM_RAIL_IN", "1:V_SIM 2:GND", ("1", "2"), footprint=terminal)
    connector("LOGIC_RAIL_IN", "1:VLOGIC 2:GND", ("1",), footprint=terminal)
    header3 = "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical"
    connector("UART_DEBUG", "1:GND 2:TX 3:RX", footprint=header3)
    connector("WCH_LINK", "1:VLOGIC 2:SWDIO 3:SWCLK 4:GND 5:NRST",
              footprint="Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical")
    for key, header in EVT_PINS.items():
        connector(key, " ".join(f"{number}:{pin}" for number, pin in header.items()),
                  tuple(str(number) for number, pin in header.items() if pin == "VLOGIC"),
                  value=key.replace("RET_", "EVT "))


def shared_interface(sheet):
    sheet.add("SIM_RAIL_IN", 61, 160, {"V_SIM": "V_SIM", "GND": "GND"}, "Regulated 1.8 V SIM supply")
    sheet.cap(58, 177, "V_SIM", "22uF")
    sheet.cap(58, 189, "VLOGIC", "10uF")
    sheet.res(58, 205, "OE_N", "VLOGIC", "10k")
    sheet.res(58, 217, "CLK_3V3", "GND", "47k")
    sheet.add("UART_DEBUG", 69, 242, {"GND": "GND", "TX": "LOG_TX", "RX": "LOG_RX"}, "USART9 LOG | 3.3 V TTL")
    sheet.add("UART_DEBUG", 69, 264, {"GND": "GND", "TX": "CMD_TX", "RX": "CMD_RX"}, "USART10 CMD | 3.3 V TTL")
    for group, x in enumerate((180, 263)):
        port = {f"{side}{i}": f"{prefix}_{group * 4 + i}"
                for side, prefix in (("A", "DIO_1V8"), ("B", "SIM_DIO")) for i in range(1, 5)}
        sheet.add("RS0104YQ", x, 54, port | {"VCCA": "V_SIM", "VCCB": "VLOGIC",
                  "GND": "GND", "OE": "V_SIM", "NC6": None, "NC9": None})
        sheet.cap(x, 72, "V_SIM")
        sheet.cap(x, 84, "VLOGIC")
    sheet.add("SN74LVC244ADW", 345, 54,
              {f"A{i}": "CLK_3V3" for i in range(1, 9)}
              | {f"Y{i}": f"CLK_1V8_{i}" for i in range(1, 9)}
              | {"OE1_N": "GND", "OE2_N": "GND", "GND": "GND", "VCC": "V_SIM"})
    sheet.cap(345, 75, "V_SIM")
    for i in range(1, 9):
        x = 167 + ((i - 1) % 4) * 79
        y = 124 + ((i - 1) // 4) * 46
        cable(sheet, "STRIP_OUT", x, y, f"SIM lane {i} | to strip J1", SER="SER",
              RCLK=f"LATCH_{i}", CLK_IN_1V8=f"CLK_1V8_{i}", MODULE_IO=f"DIO_1V8_{i}")
    sheet.notes += [(143, 26, "Eight independent 1.8 V DIO translators and CLK outputs"),
                    (143, 99, "Strip interface | 2.54 mm 1x11 | one or two strips per lane"),
                    (143, 202, "J1/J2 strip pin 7 is 1.8 V. OE_N pull-up keeps all groups disabled at startup."),
                    (143, 211, "Enable UART reception before enabling a slot: DIO and RST switch together."),
                    (143, 220, "Verify near/far ATR, VOL and CLK edges at 64 and 128 positions per lane."),
                    (143, 229, "Keep the A-side DIO and CLK within the 1.8 V domain. UART headers are TTL."),
                    (143, 238, "The incoming regulated SIM rail must meet the full load and inrush budget.")]


def evt_adapter():
    sheet = Sheet("ret_evt_adapter", "CH32V407RET-R0 | eight SIM lanes, LOG and CMD", paper="A2")
    for (key, pins), (x, y) in zip(EVT_PINS.items(), ((70, 47), (70, 88), (70, 122)), strict=True):
        sheet.add(key, x, y, {pin: GPIO.get(pin, pin) for pin in pins.values()})
    shared_interface(sheet)
    sheet.notes += [(24, 23, "Connect to RET-R0 P7/P9/P12 using the listed physical pins."),
                    (24, 138, "EVT supplies 3.3 V logic. Feed the 1.8 V SIM rail at the adapter input."),
                    (24, 146, "ETH and WCH-Link remain on the EVT. Use the RET-R0 board pinout.")]
    return sheet


def usb_device(sheet):
    sheet.add("USB_C_31_M_12", 495, 67, {
        "VBUS_A4": "USB_VBUS", "VBUS_A9": "USB_VBUS", "VBUS_B4": "USB_VBUS", "VBUS_B9": "USB_VBUS",
        "CC1": "USB_CC1", "CC2": "USB_CC2", "SBU1": None, "SBU2": None,
        "DP1": "USB1_DP", "DP2": "USB1_DP", "DM1": "USB1_DM", "DM2": "USB1_DM",
        "GND_A1": "GND", "GND_A12": "GND", "GND_B1": "GND", "GND_B12": "GND", "SHIELD": "GND"})
    sheet.res(557, 87, "USB_CC1", "GND", "5.1k")
    sheet.res(557, 104, "USB_CC2", "GND", "5.1k")
    sheet.add("TPD2EUSB30A", 557, 62, {"DP": "USB1_DP", "DM": "USB1_DM", "GND": "GND"})
    sheet.add("2N7002", 500, 137, {"G": "USB_VBUS", "D": "USB_VBUS_N", "S": "GND"})
    sheet.res(557, 132, "USB_VBUS", "GND", "100k")
    sheet.res(557, 149, "VLOGIC", "USB_VBUS_N", "10k")
    sheet.notes += [(465, 43, "USB1 | self-powered USB 2.0 Type-C device"),
                    (465, 165, "USB_VBUS_N is low when attached. Enable USB PHY only while VBUS is present."),
                    (465, 173, "USB VBUS is used for detection. Board power comes from the external supplies."),
                    (465, 181, "Route USB1 DP/DM as a 90-ohm differential pair. Place ESD protection at J.")]


def production():
    sheet = Sheet("ret_controller", "CH32V407RET6 / CH32V467RET6 | eight SIM lanes, LOG, CMD and USB1", paper="A1")
    core = GPIO | {name: "VLOGIC" for name in ("VBAT", "VDDA", "VDD_PIN18", "VDD32", "VDD49", "VDD64")}
    core.update(VSSA="GND", VSS33="GND", VSS63="GND", VDDK="VDDK", XI="HSE_IN", XO="HSE_OUT", NRST="NRST",
                PA10="USB_VBUS_N", PA11="USB1_DM", PA12="USB1_DP", PD8_VDD18="MCU_PIN34")
    core.update({name: name for name in ("MDIRN", "MDIRP", "MDITN", "MDITP")})
    sheet.add("CH32V407RET6", 74, 65, {p.split(":")[1]: core.get(p.split(":")[1]) for p in MCU_PINS})
    sheet.add("LOGIC_RAIL_IN", 60, 125, {"VLOGIC": "VLOGIC", "GND": "GND"}, "Regulated 3.3 V logic supply")
    sheet.add("HSE_25MHz", 184, 265, {"XI": "HSE_IN", "XO": "HSE_OUT", "GND2": "GND", "GND4": "GND"})
    sheet.cap(154, 283, "HSE_IN", "18pF")
    sheet.cap(209, 283, "HSE_OUT", "18pF")
    sheet.res(154, 296, "NRST", "VLOGIC", "10k")
    sheet.cap(209, 296, "NRST", "22nF")
    sheet.add("WCH_LINK", 69, 288, {n: n for n in ("VLOGIC", "SWDIO", "SWCLK", "GND", "NRST")})
    for i in range(6):
        sheet.cap(154 + 42 * (i % 5), 308 + 10 * (i // 5), "VLOGIC")
    sheet.cap(204, 318, "VDDK", "2.2uF")
    sheet.add("HR911105A", 350, 268, {"TD_P": "MDITP", "TD_N": "MDITN", "RD_P": "MDIRP",
              "RD_N": "MDIRN", "TX_CT": "TX_CT", "RX_CT": "RX_CT", "NC": None, "GND": "GND",
              "LED1_A": "LED1_A", "LED0_A": "LED0_A", "LED1_K": "GND", "LED0_K": "GND", "SHIELD": "GND"})
    sheet.cap(300, 289, "TX_CT")
    sheet.cap(300, 302, "RX_CT")
    sheet.res(421, 275, "ETH_LED1", "LED1_A", "470R")
    sheet.res(421, 287, "ETH_LED0", "LED0_A", "470R")
    shared_interface(sheet)
    usb_device(sheet)
    sheet.cap(254, 335, "VLOGIC", "10uF")
    sheet.cap(296, 335, "VDDK")
    sheet.add("C", 80, 346, {"1": "MCU_PIN34", "2": "GND"}, "100nF", dnp=True)
    sheet.add("C", 129, 346, {"1": "MCU_PIN34", "2": "GND"}, "2.2uF", dnp=True)
    sheet.notes += [(25, 23, "MCU | CH32V407RET6 or CH32V467RET6, LQFP64"),
                    (47, 331, "Pin 34 assembly: fit both capacitors for CH32V467RET6 only."),
                    (47, 359, "Pin 34 is PD8 on CH32V407RET6 and internal VDD18 output on CH32V467RET6."),
                    (230, 349, "Place 10uF and 100nF at pin 32 (main VDD)."),
                    (267, 250, "10/100 Ethernet | embedded PHY, reference RET-R0 magnetics"),
                    (249, 320, "Fit the VDD capacitors close to the MCU.")]
    return sheet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=TARGET)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    define_symbols()
    sheets = (evt_adapter(), production())
    for sheet in sheets:
        walk(sheet.name, sheet, f"/{uid(sheet.name)}", defaultdict(int), [])
        render(sheet, output)
        project = output / f"{sheet.name}.kicad_pro"
        if not project.exists():
            project.write_text(json.dumps({"meta": {"filename": project.name, "version": 1}}, indent=2) + "\n")
    keys = sorted({key for sheet in sheets for key, *_ in sheet.parts})
    library = "(kicad_symbol_lib (version 20241209) (generator kicad_symbol_editor)\n"
    (output / "MultiSIM.kicad_sym").write_text(
        library + "\n".join(symbol_library(key, False) for key in keys) + "\n)\n", encoding="utf-8")
    (output / "sym-lib-table").write_text(
        '(sym_lib_table (version 7) (lib (name "MultiSIM")(type "KiCad")'
        '(uri "${KIPRJMOD}/MultiSIM.kicad_sym")(options "")(descr "RET controller symbols")))\n',
        encoding="utf-8")


if __name__ == "__main__":
    main()
