#!/usr/bin/env python3
"""MounRiver Studio post-build for Strip_Games.

MRS links the application at 0x2800 and only emits an ELF/HEX.  A debugger
cannot flash that on its own: the IAP bootloader, the 0xF000 image header and
the 0xF100 flag page are required.  This script produces the same flashable
image as tools/build.sh:

    obj/Strip_Games.bin   raw application
    obj/strip_games.img   signed image for USB upgrade
    obj/factory.bin       boot + app + header/flag, debugger image

Invoked automatically by the .cproject post-build step, with the MRS build
directory (obj/) as the working directory.  It can also be run by hand:

    cd obj && python ../tools/mrs_postbuild.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parent.parent
OBJ = PROJ / "obj"
IAP = PROJ.parent / "IAP_USB_SIGNED"
ARTIFACT = "Strip_Games"

# Used when the toolchain is not on PATH (MRS normally puts it there).
TOOLCHAIN_FALLBACKS = (
    Path(
        "D:/MounRiver/MounRiver_Studio3/resources/app/resources/win32/"
        "components/WCH/Toolchain/RISC-V Embedded GCC/bin"
    ),
    Path(
        "C:/MounRiver/MounRiver_Studio3/resources/app/resources/win32/"
        "components/WCH/Toolchain/RISC-V Embedded GCC/bin"
    ),
    Path(
        "D:/MounRiver/MounRiver_Studio2/resources/app/resources/win32/"
        "components/WCH/Toolchain/RISC-V Embedded GCC/bin"
    ),
)


def find_tool(name: str) -> str:
    """Return a toolchain executable from PATH or the MounRiver install."""

    for candidate in (name, f"{name}.exe"):
        found = shutil.which(candidate)
        if found:
            return found
    for directory in TOOLCHAIN_FALLBACKS:
        for candidate in (name, f"{name}.exe"):
            path = directory / candidate
            if path.is_file():
                return str(path)
    raise SystemExit(
        f"[postbuild] {name} not found; add the RISC-V toolchain bin to PATH"
    )


def run(args: list[object]) -> None:
    printable = " ".join(str(a) for a in args)
    print(f"[postbuild] {printable}")
    result = subprocess.run([str(a) for a in args])
    if result.returncode:
        raise SystemExit(
            f"[postbuild] failed: {Path(str(args[0])).name} (exit {result.returncode})"
        )


def build_tag() -> str:
    """Board / LED count / variant tag, taken from the .cproject defines."""

    cproject = PROJ / ".cproject"
    text = ""
    if cproject.is_file():
        text = cproject.read_text(encoding="utf-8", errors="replace")

    match = re.search(r"GAME_LEDS=(\d+)", text)
    leds = match.group(1) if match else "48"
    board = "tssop20" if "WSP_BOARD_TSSOP20" in text else "lqfp48"
    tag = f"{board}_{leds}led"
    if re.search(r"GAME_SELFTEST=1", text):
        tag += "_selftest"
    if re.search(r"WSP_BUTTON_ACTIVE_HIGH=1", text):
        tag += "_btnhigh"
    if re.search(r"WSP_BUZZER_ACTIVE=1", text):
        tag += "_buzzeractive"
    return tag


def publish(tag: str, src: Path, name: str) -> Path:
    """Copy a build output to dist/ under a name that says what it is."""

    dist = PROJ / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    dst = dist / name.replace("@tag@", tag)
    shutil.copyfile(src, dst)
    print(f"[postbuild] dist: {dst}")
    return dst


def locate_elf() -> Path:
    if len(sys.argv) > 1:
        elf = Path(sys.argv[1]).resolve()
        if not elf.is_file():
            raise SystemExit(f"[postbuild] {elf} not found")
        return elf

    for directory in (OBJ, PROJ):
        elf = directory / f"{ARTIFACT}.elf"
        if elf.is_file():
            return elf
    raise SystemExit(f"[postbuild] {ARTIFACT}.elf not found; build the project first")


def main() -> int:
    elf = locate_elf()
    out = elf.parent
    objcopy = find_tool("riscv-none-embed-objcopy")

    binary = out / f"{ARTIFACT}.bin"
    hexfile = out / f"{ARTIFACT}.hex"
    run([objcopy, "-O", "ihex", elf, hexfile])
    run([objcopy, "-O", "binary", elf, binary])

    packer = IAP / "tools" / "iap_pack.py"
    image = out / "strip_games.img"
    run([sys.executable, packer, binary, "-o", image])

    tag = build_tag()
    publish(tag, binary, "strip_games_@tag@.bin")
    publish(tag, image, "strip_games_@tag@.img")

    boot = IAP / "build" / "boot" / "boot.bin"
    factory = out / "factory.bin"
    if not boot.is_file():
        print(
            f"[postbuild] {boot} not found, skipped factory.bin\n"
            "[postbuild] build the bootloader first:\n"
            "[postbuild]   cd ../IAP_USB_SIGNED && sh tools/build.sh boot"
        )
        return 0

    maker = IAP / "tools" / "mkfactory.py"
    run([sys.executable, maker, "--boot", boot, "--app", image, "-o", factory])
    flashable = publish(tag, factory, "factory_@tag@.bin")
    print(f"[postbuild] ready to flash: {flashable}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
