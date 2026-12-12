#!/bin/sh
# Build CH32X033_TSSOP20 — minimal dev board example for CH32X033F8P6 (TSSOP20).
#
#   sh tools/build.sh
#
# Outputs (build/):
#   ch32x033_tssop20.elf/.hex/.bin/.map    application linked at 0x0
#
# Toolchain lookup, first hit wins:
#   1. $RISCV_GCC_BIN      e.g. /d/MounRiver/.../RISC-V Embedded GCC/bin
#   2. riscv-none-embed-gcc on $PATH
#   3. the MounRiver Studio 3 / 2 install locations below
set -e

PROJ=$(cd "$(dirname "$0")/.." && pwd)
SRC="$PROJ/../../SRC"
OUT="$PROJ/build"

find_toolchain() {
    if [ -n "$RISCV_GCC_BIN" ] && \
       { [ -x "$RISCV_GCC_BIN/riscv-none-embed-gcc.exe" ] || \
         [ -x "$RISCV_GCC_BIN/riscv-none-embed-gcc" ]; }; then
        printf '%s\n' "$RISCV_GCC_BIN"
        return 0
    fi
    if command -v riscv-none-embed-gcc >/dev/null 2>&1; then
        dirname "$(command -v riscv-none-embed-gcc)"
        return 0
    fi
    for d in \
        /d/MounRiver/MounRiver_Studio3/resources/app/resources/win32/components/WCH/Toolchain/RISC-V\ Embedded\ GCC/bin \
        /c/MounRiver/MounRiver_Studio3/resources/app/resources/win32/components/WCH/Toolchain/RISC-V\ Embedded\ GCC/bin \
        /d/MounRiver/MounRiver_Studio2/resources/app/resources/win32/components/WCH/Toolchain/RISC-V\ Embedded\ GCC/bin
    do
        if [ -x "$d/riscv-none-embed-gcc.exe" ]; then
            printf '%s\n' "$d"
            return 0
        fi
    done
    return 1
}

TC=$(find_toolchain) || {
    echo "riscv-none-embed-gcc not found." >&2
    echo "Set RISCV_GCC_BIN to the 'RISC-V Embedded GCC/bin' directory." >&2
    exit 1
}

PATH="$TC:$PATH"
export PATH
echo "toolchain : $TC"

ARCH="-march=rv32imacxw -mabi=ilp32"
CFLAGS="$ARCH -msmall-data-limit=8 -msave-restore -Os -fmessage-length=0 \
-fsigned-char -ffunction-sections -fdata-sections -fno-common \
-Wunused -Wuninitialized -g -std=gnu99"
INCS="-I$PROJ/User -I$SRC/Core -I$SRC/Debug -I$SRC/Peripheral/inc"

rm -rf "$OUT/obj"
mkdir -p "$OUT/obj"

for f in "$PROJ"/User/*.c "$SRC"/Debug/*.c "$SRC"/Core/*.c "$SRC"/Peripheral/src/*.c; do
    riscv-none-embed-gcc $CFLAGS $INCS -c "$f" -o "$OUT/obj/$(basename "$f" .c).o"
done
riscv-none-embed-gcc $CFLAGS $INCS -c "$SRC/Startup/startup_ch32x035.S" \
    -o "$OUT/obj/startup_ch32x035.o"

riscv-none-embed-gcc $ARCH -msmall-data-limit=8 -msave-restore -Os \
    -T "$PROJ/Ld/Link.ld" -nostartfiles -Xlinker --gc-sections \
    -Wl,-Map,"$OUT/ch32x033_tssop20.map" --specs=nano.specs --specs=nosys.specs \
    "$OUT/obj"/*.o -o "$OUT/ch32x033_tssop20.elf"
riscv-none-embed-objcopy -O ihex   "$OUT/ch32x033_tssop20.elf" "$OUT/ch32x033_tssop20.hex"
riscv-none-embed-objcopy -O binary "$OUT/ch32x033_tssop20.elf" "$OUT/ch32x033_tssop20.bin"
riscv-none-embed-size "$OUT/ch32x033_tssop20.elf"

echo
echo "flash with WCH-LinkE : open build/ch32x033_tssop20.hex"
echo "USB ISP             : hold BOOT (PC17) high at power-on, then use WCHISPTool"
