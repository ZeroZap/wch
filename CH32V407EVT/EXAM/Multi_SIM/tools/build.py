"""Build the EVT firmware with the WCH RISC-V GCC toolchain."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build"
EVT = ROOT.parent
FIRMWARE = ROOT / "firmware"
RAW = EVT / "ETH" / "MAC_RAW"
TAG = "STABLE-2_2_0_RELEASE"
SHA256 = "631bead5344605141ab5367dc7913eb81671469d5467c40cdb29701313855afe"
URL = f"https://codeload.github.com/lwip-tcpip/lwip/tar.gz/refs/tags/{TAG}"


def lwip(archive):
    OUT.mkdir(exist_ok=True)
    cached = OUT / "lwip-2.2.0.tar.gz"
    source = OUT / f"lwip-{TAG}" / "src"
    if archive is None and not cached.is_file():
        download = cached.with_suffix(".download")
        with urllib.request.urlopen(URL, timeout=30) as response, download.open("wb") as data:
            shutil.copyfileobj(response, data)
        if hashlib.sha256(download.read_bytes()).hexdigest() != SHA256:
            raise SystemExit(f"Unexpected lwIP download SHA-256: {download}")
        download.replace(cached)
    archive = archive or cached
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise SystemExit(f"Unexpected lwIP archive SHA-256: {archive}")
    if not source.is_dir():
        with tarfile.open(archive, "r:gz") as package:
            package.extractall(OUT, filter="data")
    return source


def compiler(explicit):
    if explicit:
        return Path(explicit).resolve()
    for name in ("riscv32-wch-elf-gcc", "riscv-none-embed-gcc"):
        found = shutil.which(name)
        if found:
            return Path(found)
    raise SystemExit("Set --gcc to the WCH RISC-V GCC executable.")


def run(command):
    subprocess.run([str(part) for part in command], cwd=ROOT, check=True)


def source_files(lwip_dir):
    sources = sorted(FIRMWARE.glob("*.c"))
    sources += sorted((EVT / "SRC" / "Peripheral" / "src").glob("*.c"))
    sources += [
        EVT / "SRC" / "Core" / "core_riscv.c",
        EVT / "SRC" / "Debug" / "debug.c",
        EVT / "SRC" / "Startup" / "startup_ch32v4x7.S",
        RAW / "User" / "system_ch32v4x7.c",
    ]
    sources += sorted((lwip_dir / "core").glob("*.c"))
    sources += sorted((lwip_dir / "core" / "ipv4").glob("*.c"))
    sources += [
        lwip_dir / "netif" / "ethernet.c",
        lwip_dir / "apps" / "mqtt" / "mqtt.c",
    ]
    return sources


def link_script():
    vendor = (EVT / "SRC" / "Ld" / "Link.ld").read_text(encoding="utf-8")
    original = "__stack_size = 2048;"
    if original not in vendor:
        raise SystemExit("EVT linker script changed. Review the Multi_SIM stack and memory profile.")
    script = OUT / "Link.ld"
    script.write_text(
        vendor.replace(original, "__stack_size = 4096;")
        + '\nASSERT(_ebss + 8192 <= _heap_end, "Multi_SIM requires 8 KiB heap headroom")\n',
        encoding="utf-8",
    )
    return script


def stage_ide_sources(lwip_dir):
    staged = OUT / "ide-sources"
    staged.mkdir(exist_ok=True)
    selected = [source for source in source_files(lwip_dir)
                if source.is_relative_to(lwip_dir) or source.parent == RAW / "User"]
    for source in selected:
        shutil.copyfile(source, staged / source.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gcc", help="path to WCH GCC")
    parser.add_argument("--lwip-archive", type=Path, help="use a verified local lwIP archive")
    parser.add_argument("--prepare", action="store_true", help="only prepare dependencies")
    args = parser.parse_args()
    lwip_dir = lwip(args.lwip_archive)
    script = link_script()
    if args.prepare:
        stage_ide_sources(lwip_dir)
        return
    gcc = compiler(args.gcc)
    tool_prefix = gcc.name.split("gcc", 1)[0]
    suffix = gcc.suffix
    arch = ["-march=rv32imac_zicsr_zifencei", "-mabi=ilp32"]
    includes = [
        FIRMWARE, RAW / "User", RAW / "ETH_Driver", EVT / "SRC" / "Core",
        EVT / "SRC" / "Debug", EVT / "SRC" / "Peripheral" / "inc",
        lwip_dir / "include",
    ]
    objects = []
    for index, source in enumerate(source_files(lwip_dir)):
        obj = OUT / f"{index:03d}_{source.stem}.o"
        flags = ["-Wall", "-Wextra", "-Werror"] if source.parent == FIRMWARE else []
        run([gcc, *arch, "-g", "-Os", "-ffunction-sections", "-fdata-sections", "-fno-common",
             *flags, *(f"-I{folder}" for folder in includes), "-c", source, "-o", obj])
        objects.append(obj)
    elf = OUT / "Multi_SIM.elf"
    link_args = [*arch, "-nostartfiles", "--specs=nano.specs", "--specs=nosys.specs",
                 f"-Wl,--gc-sections,-Map,{OUT / 'Multi_SIM.map'}", "-T", script,
                 *objects, "-o", elf]
    # A response file keeps the linker command below Windows' command-line limit.
    response = OUT / "link.rsp"
    response.write_text("\n".join(f'"{str(item).replace(chr(92), "/")}"' for item in link_args),
                        encoding="utf-8")
    run([gcc, f"@{response}"])
    objcopy = gcc.with_name(f"{tool_prefix}objcopy{suffix}")
    run([objcopy, "-O", "ihex", elf, OUT / "Multi_SIM.hex"])
    run([objcopy, "-O", "binary", elf, OUT / "Multi_SIM.bin"])
    run([gcc.with_name(f"{tool_prefix}size{suffix}"), elf])


if __name__ == "__main__":
    main()
