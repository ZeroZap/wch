# CH32X033_TSSOP20 KiCad project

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

