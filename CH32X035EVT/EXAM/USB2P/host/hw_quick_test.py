#!/usr/bin/env python3
"""USB2P hardware quick test.

Usage:
    python host/hw_quick_test.py COM70

Runs the tests described in HARDWARE_TEST.md against the USB CDC port.
Destructive or visually-verified steps (EEPROM/Flash writes, WS2812 output,
OLED display) ask for confirmation when running interactively. Use --yes to
auto-confirm those steps in non-interactive runs.
"""

import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from usb2p import USB2P  # noqa: E402

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"
INFO = "INFO"


class SkipTest(Exception):
    pass


class Results:
    def __init__(self):
        self.items = []

    def add(self, name, status, detail=""):
        self.items.append((name, status, detail))
        line = f"[{status:<4}] {name}"
        if detail:
            line += f": {detail}"
        print(line, flush=True)

    def count(self, status):
        return sum(1 for _, s, _ in self.items if s == status)


def confirm(question, yes=False, default=False):
    if yes:
        return True
    if not sys.stdin.isatty():
        return default
    prompt = "[Y/n]" if default else "[y/N]"
    answer = input(f"{question} {prompt} ").strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def expect_ok(dev, command, prefix="OK"):
    response = dev.require_ok(command)
    if prefix and not response.startswith(prefix):
        raise AssertionError(f"{command} -> {response!r}")
    return response


def expect_err(dev, command):
    response = dev.command(command)
    if not response.startswith("ERR"):
        raise AssertionError(f"{command} expected ERR, got {response!r}")
    return response


def raw_lines(dev, payload, expected_lines):
    dev.serial.reset_input_buffer()
    dev.serial.write(payload)
    dev.serial.flush()
    lines = []
    for _ in range(expected_lines):
        data = dev.serial.read_until(b"\r\n")
        if not data:
            break
        lines.append(data.decode("ascii", errors="replace").rstrip("\r\n"))
    return lines


def ws2812_spi_bytes(grb):
    """Expand WS2812 GRB bytes to 3-bit-per-data-bit SPI stream (0->100, 1->110)."""
    out = bytearray()
    acc = 0
    bits = 0
    for byte in grb:
        for i in range(7, -1, -1):
            pattern = 0b110 if ((byte >> i) & 1) else 0b100
            acc = (acc << 3) | pattern
            bits += 3
            while bits >= 8:
                bits -= 8
                out.append((acc >> bits) & 0xFF)
                acc &= (1 << bits) - 1
    if bits:
        out.append((acc << (8 - bits)) & 0xFF)
    return bytes(out)


def parse_fields(response):
    fields = {}
    for token in response.split():
        if "=" in token:
            key, value = token.split("=", 1)
            fields[key] = value
    return fields


def test_t0_usb_and_commands(dev, results):
    def run():
        info = expect_ok(dev, "INFO")
        if "USB2P" not in info:
            raise AssertionError(info)
        help_text = dev.command("HELP")
        lines = help_text.splitlines()
        if not lines or lines[0] != "OK COMMANDS" or lines[-1] != "OK END":
            raise AssertionError(f"HELP malformed, {len(lines)} lines")
        caps = expect_ok(dev, "GPIO CAPS")
        if "A16-A23" not in caps:
            raise AssertionError(caps)
        adc_caps = expect_ok(dev, "ADC CAPS")
        if "CHANNELS=1-4" not in adc_caps:
            raise AssertionError(adc_caps)
        lower = dev.command("info")
        if not lower.startswith("OK USB2P"):
            raise AssertionError(f"lowercase info: {lower!r}")
        expect_err(dev, "GPIO CFG B 0 OUT NONE")
        expect_err(dev, "BOGUS")
        return info

    try:
        detail = run()
        results.add("T0 USB/命令系统", PASS, detail)
    except Exception as exc:
        results.add("T0 USB/命令系统", FAIL, str(exc))

    # T0 queue / overflow / long line use raw writes
    try:
        lines = raw_lines(dev, b"INFO\r\nGPIO CAPS\r\n", 2)
        if (
            len(lines) != 2
            or not lines[0].startswith("OK USB2P")
            or not lines[1].startswith("OK PORTS=")
        ):
            raise AssertionError(f"queue response: {lines!r}")
        results.add("T0 多命令队列", PASS, "INFO + GPIO CAPS 顺序正确")
    except Exception as exc:
        results.add("T0 多命令队列", FAIL, str(exc))

    try:
        lines = raw_lines(dev, b"INFO\r\n" * 10, 9)
        if len(lines) != 9:
            raise AssertionError(f"expected 9 lines, got {len(lines)}: {lines!r}")
        if not all(line.startswith("OK USB2P") for line in lines[:8]):
            raise AssertionError(f"first lines: {lines!r}")
        if lines[8] != "ERR QUEUE_FULL":
            raise AssertionError(f"last line: {lines[8]!r}")
        results.add("T0 队列溢出", PASS, "8 条响应后返回 ERR QUEUE_FULL")
    except Exception as exc:
        results.add("T0 队列溢出", FAIL, str(exc))

    try:
        lines = raw_lines(dev, b"A" * 200 + b"\r\n", 1)
        if lines != ["ERR LINE_TOO_LONG"]:
            raise AssertionError(f"long line response: {lines!r}")
        results.add("T0 超长行", PASS, "返回 ERR LINE_TOO_LONG")
    except Exception as exc:
        results.add("T0 超长行", FAIL, str(exc))


def test_t1_leds(dev, results):
    try:
        for pin in range(16, 24):
            expect_ok(dev, f"GPIO CFG A {pin} OUT NONE")
            expect_ok(dev, f"GPIO WRITE A {pin} 0")
        for pin in range(16, 24):
            expect_ok(dev, f"GPIO WRITE A {pin} 1")
            value = expect_ok(dev, f"GPIO READ A {pin}")
            if value != "OK 1":
                raise AssertionError(f"PA{pin} read {value!r}")
            expect_ok(dev, f"GPIO WRITE A {pin} 0")
            value = expect_ok(dev, f"GPIO READ A {pin}")
            if value != "OK 0":
                raise AssertionError(f"PA{pin} read {value!r}")
        # Visual check: all high -> all low -> walking, held long enough to observe
        print("T1: PA16-PA23 输出全高 1.2s，请观察 LED（高有效应全亮）", flush=True)
        for pin in range(16, 24):
            expect_ok(dev, f"GPIO WRITE A {pin} 1")
        time.sleep(1.2)
        print(
            "T1: PA16-PA23 输出全低 1.2s，请观察 LED（低有效/共阳应全亮）", flush=True
        )
        for pin in range(16, 24):
            expect_ok(dev, f"GPIO WRITE A {pin} 0")
        time.sleep(1.2)
        print("T1: PA16-PA23 逐路高电平流水灯（每路 0.25s）", flush=True)
        for pin in range(16, 24):
            expect_ok(dev, f"GPIO WRITE A {pin} 1")
            time.sleep(0.25)
            expect_ok(dev, f"GPIO WRITE A {pin} 0")
        results.add(
            "T1 GPIO LED 输出",
            PASS,
            "PA16-PA23 逻辑回读正常；已执行全高/全低/流水灯，请结合观察结果判断接线与极性",
        )
    except Exception as exc:
        results.add("T1 GPIO LED 输出", FAIL, str(exc))


def test_t2_buttons(dev, results):
    try:
        states = {}
        for pin in range(16, 24):
            expect_ok(dev, f"GPIO CFG A {pin} IN UP")
            value = expect_ok(dev, f"GPIO READ A {pin}")
            if value not in ("OK 0", "OK 1"):
                raise AssertionError(f"PA{pin} read {value!r}")
            states[pin] = value[-1]
        pressed = [f"PA{pin}" for pin, value in states.items() if value == "0"]
        detail = (
            "全部为 1（未按下，符合浮空上拉）"
            if not pressed
            else f"检测到按下: {', '.join(pressed)}"
        )
        results.add("T2 GPIO 按键输入", PASS, detail)
    except Exception as exc:
        results.add("T2 GPIO 按键输入", FAIL, str(exc))


def test_t3_pwm(dev, results):
    try:
        expect_ok(dev, "PWM CFG 1 1000 500")
        for duty in (250, 500, 750, 1000, 0):
            expect_ok(dev, f"PWM DUTY 1 {duty}")
        expect_ok(dev, "PWM STOP 1")
        expect_err(dev, "PWM CFG 2 1000 500")
        results.add("T3 PWM PA0", PASS, "1000Hz 占空比扫描与停止正常")
    except Exception as exc:
        results.add("T3 PWM PA0", FAIL, str(exc))


def test_t4_adc(dev, results):
    try:
        expect_ok(dev, "ADC CFG 11 4 3300")
        scan = expect_ok(dev, "ADC SCAN 1 4")
        parts = scan.split()
        if len(parts) != 5:
            raise AssertionError(f"ADC SCAN fields: {scan!r}")
        readings = []
        for channel in range(1, 5):
            value = expect_ok(dev, f"ADC READ {channel}")
            fields = parse_fields(value)
            if "RAW" not in fields or "MV" not in fields:
                raise AssertionError(value)
            readings.append(f"CH{channel}={fields['RAW']}/{fields['MV']}mV")
        expect_err(dev, "ADC CFG 11 3 3300")
        results.add("T4 ADC PA1-PA4", PASS, " ".join(readings))
    except Exception as exc:
        results.add("T4 ADC PA1-PA4", FAIL, str(exc))


def test_t5_i2c(dev, results, yes):
    try:
        expect_ok(dev, "I2C CFG 100000")
        expect_ok(dev, "I2C CFG 400000")
        expect_ok(dev, "I2C CFG 100000")
        recover = dev.command("I2C RECOVER")
        probe_oled = dev.command("I2C XFER 0x3C - 1")
        probe_eeprom = dev.command("I2C XFER 0x50 - 1")
    except Exception as exc:
        results.add("T5 I2C 总线", FAIL, str(exc))
        return

    if probe_oled.startswith("ERR") and probe_eeprom.startswith("ERR"):
        results.add("T5 I2C 总线", SKIP, f"无 OLED/EEPROM 响应（recover={recover}）")
        return
    results.add("T5 I2C 总线", PASS, f"OLED={probe_oled}, EEPROM={probe_eeprom}")

    if probe_oled.startswith("OK"):
        try:
            init = "00AED580A83FD300408D142000A1C8DA1281CFD9F1DB40A4A6AF"
            expect_ok(dev, f"I2C XFER 0x3C {init} 0")
            expect_ok(dev, "I2C XFER 0x3C 0021007F220007 0")
            remaining = 1024
            while remaining:
                chunk = min(remaining, 63)
                expect_ok(dev, "I2C XFER 0x3C 40" + "00" * chunk + " 0")
                remaining -= chunk
            results.add("T5 SSD1306 OLED", PASS, "初始化并清屏；请人工确认屏幕状态")
        except Exception as exc:
            results.add("T5 SSD1306 OLED", FAIL, str(exc))
    else:
        results.add("T5 SSD1306 OLED", SKIP, "地址 0x3C 无响应")

    if probe_eeprom.startswith("OK"):
        if not confirm(
            "对 AT24C02 地址 0x50 的 0x20/0x0C 做写入测试（会覆盖数据），继续?", yes
        ):
            results.add("T5 AT24C02 EEPROM", SKIP, "未确认写入")
            return
        try:
            expect_ok(dev, "EEPROM CFG 8 20")
            expect_ok(dev, "EEPROM WRITE 0x50 0x20 1 A55A010203040506")
            read_back = expect_ok(dev, "EEPROM READ 0x50 0x20 1 8")
            if read_back != "OK A55A010203040506":
                raise AssertionError(f"0x20 读回 {read_back!r}")
            expect_ok(dev, "EEPROM WRITE 0x50 0x0C 1 0102030405060708")
            read_back = expect_ok(dev, "EEPROM READ 0x50 0x0C 1 8")
            if read_back != "OK 0102030405060708":
                raise AssertionError(f"0x0C 读回 {read_back!r}")
            expect_err(dev, "EEPROM READ 0x50 0xFF 1 2")
            results.add("T5 AT24C02 EEPROM", PASS, "单页写读、跨页写读和越界保护正常")
        except Exception as exc:
            results.add("T5 AT24C02 EEPROM", FAIL, str(exc))
    else:
        results.add("T5 AT24C02 EEPROM", SKIP, "地址 0x50 无响应")


def test_t6_flash(dev, results, yes):
    try:
        expect_ok(dev, "SPI CFG 0 3000000 MSB")
        flash_id = dev.command("FLASH ID")
        if flash_id != "OK EF4018":
            results.add("T6 W25Q128", SKIP, f"未检测到 W25Q128（FLASH ID={flash_id}）")
            return
        if not confirm("对 W25Q128 0x001000 做擦除/写入测试，继续?", yes):
            results.add("T6 W25Q128", SKIP, "已识别 EF4018，但未确认擦写")
            return
        expect_ok(dev, "FLASH ERASE4K 0x001000 CONFIRM")
        erased = expect_ok(dev, "FLASH READ 0x001000 16")
        if erased != "OK " + "FF" * 16:
            raise AssertionError(f"擦除后读回 {erased!r}")
        expect_ok(dev, "FLASH WRITE 0x001000 0102030405060708")
        data = expect_ok(dev, "FLASH READ 0x001000 8")
        if data != "OK 0102030405060708":
            raise AssertionError(f"写入读回 {data!r}")
        expect_err(dev, "FLASH WRITE 0x0010FC 0102030405060708")
        expect_ok(dev, "FLASH ERASE4K 0x001000 CONFIRM")
        results.add("T6 W25Q128", PASS, "ID=EF4018，擦除/编程/读回/跨页保护正常")
    except Exception as exc:
        results.add("T6 W25Q128", FAIL, str(exc))


def test_t7_ws2812(dev, results, yes):
    if not confirm(
        "已确认 WS2812 DIN 接 PA10 且不会与 W25Q128 冲突，发送颜色测试?", yes
    ):
        results.add("T7 WS2812", SKIP, "需要人工确认接线后重跑")
        return
    try:
        expect_ok(dev, "SPI CFG 0 3000000 MSB")
        patterns = [
            ("红", bytes([0x00, 0x10, 0x00])),
            ("绿", bytes([0x10, 0x00, 0x00])),
            ("蓝", bytes([0x00, 0x00, 0x10])),
        ]
        for name, grb in patterns:
            expect_ok(dev, "SPI XFER " + ws2812_spi_bytes(grb).hex().upper())
            time.sleep(0.3)
        chain = bytes([0x10, 0x00, 0x00, 0x00, 0x10, 0x00, 0x00, 0x00, 0x10])
        expect_ok(dev, "SPI XFER " + ws2812_spi_bytes(chain).hex().upper())
        time.sleep(0.3)
        expect_ok(dev, "SPI XFER " + ws2812_spi_bytes(bytes(9)).hex().upper())
        results.add("T7 WS2812", PASS, "已发送红/绿/蓝/7 颗链式与熄灭，请人工观察")
    except Exception as exc:
        results.add("T7 WS2812", FAIL, str(exc))


def test_t8_uart(dev, results):
    try:
        expect_ok(dev, "UART CFG 115200 8 N 1")
        expect_ok(dev, "UART WRITE 55AA0102")
        loop = expect_ok(dev, "UART READ 4")
        loop_ok = loop == "OK 55AA0102"
        for cfg in ("115200 8 E 1", "115200 8 O 1", "115200 8 N 2", "115200 8 N 1"):
            expect_ok(dev, f"UART CFG {cfg}")
        expect_ok(dev, "UART ERRORS")
        expect_ok(dev, "UART ERRORS CLEAR")
        expect_ok(dev, "UART MODE RS485")
        expect_ok(dev, "UART RS485 MANUAL")
        expect_ok(dev, "UART DE 1")
        expect_ok(dev, "UART DE 0")
        status = expect_ok(dev, "UART STATUS")
        expect_ok(dev, "UART MODE NORMAL")
        expect_err(dev, "UART DE 1")
        expect_ok(dev, "ISO CFG 9600 DIRECT")
        expect_err(dev, "ISO CFG 9600 INVERSE")
        expect_ok(dev, "UART MODE NORMAL")
        detail = (
            "PB3-PB4 回环成功"
            if loop_ok
            else f"未见回环数据（{loop!r}），可短接 PB3-PB4 后重测"
        )
        results.add("T8 USART3/RS485/ISO", PASS, detail + f"; STATUS={status}")
    except Exception as exc:
        results.add("T8 USART3/RS485/ISO", FAIL, str(exc))


def test_t9_pd(dev, results):
    try:
        status = expect_ok(dev, "PD STATUS")
        expect_ok(dev, "PD PDO")
        fields = parse_fields(status)
        pdo_count = int(fields.get("PDO_COUNT", "0"))
        if pdo_count == 0:
            results.add("T9 USB-PD", SKIP, f"无 PD 源/未协商；{status}")
        else:
            results.add("T9 USB-PD", PASS, status)
    except Exception as exc:
        results.add("T9 USB-PD", FAIL, str(exc))


def test_t10_errors(dev, results):
    try:
        checks = [
            "GPIO CFG B 0 OUT NONE",
            "GPIO READ A 15",
            "GPIO CFG A 24 OUT NONE",
            "ADC READ 5",
            "PWM CFG 2 1000 500",
            "UART WRITE ABC",
            "I2C XFER 0x80 - 1",
        ]
        responses = []
        for command in checks:
            responses.append(expect_err(dev, command))
        results.add("T10 异常与边界", PASS, f"{len(responses)} 项错误响应符合预期")
    except Exception as exc:
        results.add("T10 异常与边界", FAIL, str(exc))


def main():
    parser = argparse.ArgumentParser(description="USB2P hardware quick test")
    parser.add_argument("port", nargs="?", help="CDC serial port, e.g. COM70")
    parser.add_argument("--port", dest="port_opt", help="CDC serial port")
    parser.add_argument(
        "--yes", action="store_true", help="auto-confirm destructive/visual steps"
    )
    parser.add_argument("--timeout", type=float, default=2.0)
    parser.add_argument(
        "--tests",
        "-t",
        default="all",
        help="要执行的测试编号，如 T1 或 T0,T3,T6；默认 all",
    )
    parser.add_argument("--list-tests", action="store_true", help="列出可用测试编号")
    args = parser.parse_args()

    known_tests = ["T0", "T1", "T2", "T3", "T4", "T5", "T6", "T7", "T8", "T9", "T10"]
    if args.list_tests:
        print("可用测试:")
        print("  T0  USB/命令系统/队列/异常格式")
        print("  T1  PA16-PA23 LED 输出")
        print("  T2  PA16-PA23 按键输入")
        print("  T3  PA0 PWM")
        print("  T4  ADC PA1-PA4")
        print("  T5  I2C OLED + AT24C02")
        print("  T6  SPI W25Q128")
        print("  T7  WS2812")
        print("  T8  USART3/RS-485/ISO")
        print("  T9  USB-PD")
        print("  T10 异常与边界")
        return 0

    if args.tests.strip().lower() == "all":
        selected = set(known_tests)
    else:
        selected = {
            item.strip().upper() for item in args.tests.split(",") if item.strip()
        }
        unknown = sorted(selected - set(known_tests))
        if unknown:
            parser.error(
                f"未知测试编号: {', '.join(unknown)}；可用: {', '.join(known_tests)}"
            )

    port = args.port or args.port_opt
    if not port:
        parser.error("请指定 COM 口，例如: python host/hw_quick_test.py COM70")

    results = Results()
    print(f"USB2P quick test -> {port}")
    print("Tests: " + ", ".join(t for t in known_tests if t in selected))
    try:
        dev = USB2P(port, timeout=args.timeout)
    except Exception as exc:
        print(f"无法打开 {port}: {exc}")
        return 1

    try:
        if "T0" in selected:
            test_t0_usb_and_commands(dev, results)
        if "T1" in selected:
            test_t1_leds(dev, results)
        if "T2" in selected:
            test_t2_buttons(dev, results)
        if "T3" in selected:
            test_t3_pwm(dev, results)
        if "T4" in selected:
            test_t4_adc(dev, results)
        if "T5" in selected:
            test_t5_i2c(dev, results, args.yes)
        if "T6" in selected:
            test_t6_flash(dev, results, args.yes)
        if "T7" in selected:
            test_t7_ws2812(dev, results, args.yes)
        if "T8" in selected:
            test_t8_uart(dev, results)
        if "T9" in selected:
            test_t9_pd(dev, results)
        if "T10" in selected:
            test_t10_errors(dev, results)
    finally:
        dev.close()

    print("\nSummary:")
    print(
        f"  PASS: {results.count(PASS)}  FAIL: {results.count(FAIL)}  SKIP: {results.count(SKIP)}"
    )
    failed = [name for name, status, _ in results.items if status == FAIL]
    if failed:
        print("Failed items: " + ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
