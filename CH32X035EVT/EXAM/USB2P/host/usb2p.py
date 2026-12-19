#!/usr/bin/env python3
"""USB2P command-line host tool for the CH32X035 CDC bridge."""

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Iterable, Optional

try:
    import serial
    from serial.tools import list_ports
except ImportError as exc:  # pragma: no cover - user-facing dependency error
    raise SystemExit(
        "Missing dependency: install with `python -m pip install -r requirements.txt`"
    ) from exc


class USB2P:
    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 2.0):
        self.port = port
        self.serial = serial.Serial(port, baudrate=baudrate, timeout=timeout)
        self.timeout = timeout
        time.sleep(0.1)
        self.serial.reset_input_buffer()

    def close(self) -> None:
        self.serial.close()

    def command(self, text: str) -> str:
        """Send one CR-terminated command and read its complete response."""
        self.serial.reset_input_buffer()
        self.serial.write((text.strip() + "\r\n").encode("ascii"))
        self.serial.flush()
        lines: list[str] = []
        while True:
            response = self.serial.read_until(b"\r\n")
            if not response:
                raise TimeoutError(f"Incomplete response from {self.port}: {text}")
            line = response.decode("ascii", errors="replace").rstrip("\r\n")
            lines.append(line)
            if text.strip().upper() != "HELP" or line == "OK END":
                return "\n".join(lines)

    def require_ok(self, text: str) -> str:
        response = self.command(text)
        first_line = response.splitlines()[0] if response else ""
        if first_line.startswith("ERR"):
            raise RuntimeError(response)
        if not first_line.startswith("OK"):
            raise RuntimeError(f"Invalid device response: {response!r}")
        return response

    def apply(self, commands: Iterable[str], dry_run: bool = False) -> list[str]:
        results = []
        for command in commands:
            if dry_run:
                results.append(f"DRY-RUN {command}")
            else:
                results.append(self.require_ok(command))
        return results


def check_range(name: str, value: int, minimum: int, maximum: int) -> int:
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be in range {minimum}..{maximum}")
    return value


def profile_commands(profile: dict) -> list[str]:
    """Convert a JSON profile to supported firmware commands."""
    if "uart" in profile and "iso7816" in profile:
        raise ValueError("uart and iso7816 profiles are mutually exclusive")
    commands: list[str] = []
    for item in profile.get("gpio", []):
        port = str(item["port"]).upper()
        pin = check_range("GPIO pin", int(item["pin"]), 0, 23)
        mode = str(item.get("mode", "IN")).upper()
        pull = str(item.get("pull", "NONE")).upper()
        if port != "A" or not 16 <= pin <= 23 or mode not in ("IN", "OUT"):
            raise ValueError("profile GPIO must be one of PA16..PA23")
        if pull not in ("NONE", "UP", "DOWN"):
            raise ValueError("invalid GPIO pull in profile")
        commands.append(f"GPIO CFG {port} {pin} {mode} {pull}")
        if "value" in item:
            commands.append(
                f"GPIO WRITE {port} {pin} {check_range('GPIO value', int(item['value']), 0, 1)}"
            )

    for item in profile.get("pwm", []):
        channel = check_range("PWM channel", int(item["channel"]), 1, 1)
        frequency = check_range(
            "PWM frequency", int(item["frequency_hz"]), 1, 1_000_000
        )
        duty = check_range("PWM duty_permille", int(item["duty_permille"]), 0, 1000)
        commands.append(f"PWM CFG {channel} {frequency} {duty}")

    if "adc" in profile:
        adc = profile["adc"]
        if "sample_cycles" in adc or "average" in adc or "vref_mv" in adc:
            sample_cycles = int(adc.get("sample_cycles", 11))
            average = int(adc.get("average", 1))
            vref_mv = int(adc.get("vref_mv", 3300))
            check_range("ADC sample cycles", sample_cycles, 4, 11)
            if average not in (1, 2, 4, 8, 16):
                raise ValueError("ADC average must be 1, 2, 4, 8, or 16")
            check_range("ADC VREF mV", vref_mv, 1000, 5000)
            commands.append(f"ADC CFG {sample_cycles} {average} {vref_mv}")
        if "channels" in adc:
            channels = [int(channel) for channel in adc["channels"]]
            if not channels:
                raise ValueError("ADC channels cannot be empty")
            for channel in channels:
                check_range("ADC channel", channel, 1, 4)
                commands.append(f"ADC READ {channel}")
        elif "scan" in adc:
            start, count = adc["scan"]
            check_range("ADC scan start", int(start), 1, 4)
            check_range("ADC scan count", int(count), 1, 4 - int(start) + 1)
            commands.append(f"ADC SCAN {int(start)} {int(count)}")

    if "i2c" in profile:
        clock_hz = check_range(
            "I2C clock_hz", int(profile["i2c"]["clock_hz"]), 10_000, 400_000
        )
        commands.append(f"I2C CFG {clock_hz}")

    if "iso7816" in profile:
        iso = profile["iso7816"]
        baudrate = check_range(
            "ISO-7816 baudrate", int(iso["baudrate"]), 1200, 5_000_000
        )
        convention = str(iso.get("convention", "DIRECT")).upper()
        if convention != "DIRECT":
            raise ValueError(
                "current firmware supports ISO-7816 DIRECT convention only"
            )
        commands.append(f"ISO CFG {baudrate} {convention}")

    if "uart" in profile:
        uart = profile["uart"]
        baudrate = check_range("UART baudrate", int(uart["baudrate"]), 1200, 3_000_000)
        data_bits = int(uart.get("data_bits", 8))
        parity = str(uart.get("parity", "N")).upper()
        stop_bits = int(uart.get("stop_bits", 1))
        if data_bits != 8 or parity not in ("N", "E", "O") or stop_bits not in (1, 2):
            raise ValueError("UART data_bits must be 8, parity N/E/O, stop_bits 1/2")
        mode = str(uart.get("mode", "NORMAL")).upper()
        flow = str(uart.get("flow", "NONE")).upper()
        if mode not in ("NORMAL", "RS485"):
            raise ValueError(
                "UART mode must be NORMAL or RS485; use iso7816 separately"
            )
        if flow not in ("NONE", "RTS", "CTS", "RTSCTS"):
            raise ValueError("UART flow must be NONE/RTS/CTS/RTSCTS")
        if mode != "NORMAL" and flow != "NONE":
            raise ValueError("UART flow control is available only in NORMAL mode")
        commands.append(f"UART CFG {baudrate} {data_bits} {parity} {stop_bits}")
        commands.append(f"UART MODE {mode}")
        if mode == "NORMAL":
            commands.append(f"UART FLOW {flow}")
        else:
            direction = str(uart.get("rs485_direction", "AUTO")).upper()
            if direction not in ("AUTO", "MANUAL"):
                raise ValueError("RS-485 direction must be AUTO or MANUAL")
            commands.append(f"UART RS485 {direction}")
            if direction == "MANUAL" and "de" in uart:
                commands.append(
                    f"UART DE {check_range('RS-485 DE', int(uart['de']), 0, 1)}"
                )

    for command in profile.get("commands", []):
        if not isinstance(command, str) or not command.strip():
            raise ValueError("profile commands must be non-empty strings")
        commands.append(command.strip())
    return commands


def ports() -> Iterable[Any]:
    return list_ports.comports()


def parse_hex(value: str) -> str:
    value = value.replace(":", "").replace("-", "").replace(",", "")
    if (
        not value
        or len(value) % 2
        or any(c not in "0123456789abcdefABCDEF" for c in value)
    ):
        raise argparse.ArgumentTypeError(
            "HEX must contain an even number of hexadecimal digits"
        )
    if len(value) > 128:
        raise argparse.ArgumentTypeError("HEX payload cannot exceed 64 bytes")
    return value.upper()


def parse_i2c_tx(value: str) -> str:
    if value == "-":
        return value
    return parse_hex(value)


def integer(value: str) -> int:
    try:
        return int(value, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="USB2P CH32X035 CDC host tool")
    parser.add_argument("--port", help="CDC serial port, for example COM5")
    parser.add_argument("--timeout", type=float, default=2.0)
    sub = parser.add_subparsers(dest="action", required=False)

    sub.add_parser("list", help="list serial ports")
    sub.add_parser("info")
    sub.add_parser("help")
    raw = sub.add_parser("raw", help="send a raw USB2P command")
    raw.add_argument("command")

    gpio = sub.add_parser("gpio-read")
    gpio.add_argument("gpio_port")
    gpio.add_argument("pin", type=integer)
    gpio = sub.add_parser("gpio-write")
    gpio.add_argument("gpio_port")
    gpio.add_argument("pin", type=integer)
    gpio.add_argument("value", type=integer, choices=(0, 1))
    gpio = sub.add_parser("gpio-cfg")
    gpio.add_argument("gpio_port")
    gpio.add_argument("pin", type=integer)
    gpio.add_argument("mode", choices=("IN", "OUT"))
    gpio.add_argument("pull", nargs="?", default="NONE", choices=("NONE", "UP", "DOWN"))
    sub.add_parser("gpio-caps")

    adc = sub.add_parser("adc-config")
    adc.add_argument("sample_cycles", type=integer)
    adc.add_argument("average", type=integer)
    adc.add_argument("vref_mv", type=integer)
    adc = sub.add_parser("adc-read")
    adc.add_argument("channel", type=integer)
    adc = sub.add_parser("adc-scan")
    adc.add_argument("start", type=integer)
    adc.add_argument("count", type=integer)
    sub.add_parser("adc-caps")

    pwm = sub.add_parser("pwm-config")
    pwm.add_argument("channel", type=integer)
    pwm.add_argument("frequency", type=integer)
    pwm.add_argument("duty_permille", type=integer)
    pwm = sub.add_parser("pwm-duty")
    pwm.add_argument("channel", type=integer)
    pwm.add_argument("duty_permille", type=integer)
    pwm = sub.add_parser("pwm-stop")
    pwm.add_argument("channel", type=integer)

    uart = sub.add_parser("uart-mode")
    uart.add_argument("mode", choices=("NORMAL", "RS485"))
    uart = sub.add_parser("uart-flow")
    uart.add_argument("flow", choices=("NONE", "RTS", "CTS", "RTSCTS"))
    uart = sub.add_parser("uart-rs485")
    uart.add_argument("direction", choices=("AUTO", "MANUAL"))
    uart = sub.add_parser("uart-de")
    uart.add_argument("enabled", type=integer, choices=(0, 1))
    sub.add_parser("uart-status")
    uart = sub.add_parser("uart-errors")
    uart.add_argument("clear", nargs="?", choices=("CLEAR",))
    uart = sub.add_parser("uart-config")
    uart.add_argument("baudrate", type=integer)
    uart.add_argument("data_bits", type=integer, choices=(8,), nargs="?", default=8)
    uart.add_argument("parity", choices=("N", "E", "O"), nargs="?", default="N")
    uart.add_argument("stop_bits", type=integer, choices=(1, 2), nargs="?", default=1)
    iso = sub.add_parser(
        "iso-config", help="configure ISO-7816 direct T=0 byte transport"
    )
    iso.add_argument("baudrate", type=integer)
    iso.add_argument(
        "convention", choices=("DIRECT", "INVERSE"), nargs="?", default="DIRECT"
    )
    iso = sub.add_parser("iso-apdu")
    iso.add_argument("data", type=parse_hex)
    uart = sub.add_parser("uart-write")
    uart.add_argument("data", type=parse_hex)
    uart = sub.add_parser("uart-read")
    uart.add_argument("length", type=integer)

    spi = sub.add_parser("spi-xfer", help="transfer on the fixed mode-0 SPI flash CS")
    spi.add_argument("data", type=parse_hex)

    ee = sub.add_parser("eeprom-config")
    ee.add_argument("page_size", type=integer)
    ee.add_argument("timeout_ms", type=integer)
    spi = sub.add_parser("spi-config")
    spi.add_argument("mode", type=integer)
    spi.add_argument("clock_hz", type=integer)
    spi.add_argument("bit_order", choices=("MSB", "LSB"))

    sub.add_parser("i2c-recover")
    i2c = sub.add_parser("i2c-config")
    i2c.add_argument("clock_hz", type=integer)
    i2c = sub.add_parser("i2c-xfer")
    i2c.add_argument("address", type=integer)
    i2c.add_argument("tx", type=parse_i2c_tx)
    i2c.add_argument("rx_length", type=integer)

    ee = sub.add_parser("eeprom-read")
    ee.add_argument("address", type=integer)
    ee.add_argument("memory", type=integer)
    ee.add_argument("address_width", type=integer, choices=(1, 2))
    ee.add_argument("length", type=integer)
    ee = sub.add_parser("eeprom-write")
    ee.add_argument("address", type=integer)
    ee.add_argument("memory", type=integer)
    ee.add_argument("address_width", type=integer, choices=(1, 2))
    ee.add_argument("data", type=parse_hex)

    flash = sub.add_parser("flash-id")
    flash = sub.add_parser("flash-read")
    flash.add_argument("address", type=integer)
    flash.add_argument("length", type=integer)
    flash = sub.add_parser("flash-write")
    flash.add_argument("address", type=integer)
    flash.add_argument("data", type=parse_hex)
    flash = sub.add_parser("flash-erase4k")
    flash.add_argument("address", type=integer)
    sub.add_parser("pd-status")
    sub.add_parser("pd-pdo")
    profile = sub.add_parser(
        "apply-profile", help="apply a JSON peripheral configuration"
    )
    profile.add_argument("file", type=Path)
    profile.add_argument("--dry-run", action="store_true")
    return parser


def command_for(args: argparse.Namespace) -> str:
    a = args
    if a.action in (
        "info",
        "help",
        "gpio-caps",
        "adc-caps",
        "pd-status",
        "pd-pdo",
        "flash-id",
    ):
        return {
            "info": "INFO",
            "help": "HELP",
            "gpio-caps": "GPIO CAPS",
            "adc-caps": "ADC CAPS",
            "pd-status": "PD STATUS",
            "pd-pdo": "PD PDO",
            "flash-id": "FLASH ID",
        }[a.action]
    if a.action == "raw":
        return a.command
    if a.action == "apply-profile":
        raise ValueError("apply-profile is a batch operation")
    if a.action == "gpio-read":
        return f"GPIO READ {a.gpio_port.upper()} {a.pin}"
    if a.action == "gpio-write":
        return f"GPIO WRITE {a.gpio_port.upper()} {a.pin} {a.value}"
    if a.action == "gpio-cfg":
        return f"GPIO CFG {a.gpio_port.upper()} {a.pin} {a.mode} {a.pull}"
    if a.action == "adc-config":
        return f"ADC CFG {a.sample_cycles} {a.average} {a.vref_mv}"
    if a.action == "adc-read":
        return f"ADC READ {a.channel}"
    if a.action == "adc-scan":
        return f"ADC SCAN {a.start} {a.count}"
    if a.action == "pwm-config":
        return f"PWM CFG {a.channel} {a.frequency} {a.duty_permille}"
    if a.action == "pwm-duty":
        return f"PWM DUTY {a.channel} {a.duty_permille}"
    if a.action == "pwm-stop":
        return f"PWM STOP {a.channel}"
    if a.action == "uart-mode":
        return f"UART MODE {a.mode}"
    if a.action == "uart-flow":
        return f"UART FLOW {a.flow}"
    if a.action == "uart-rs485":
        return f"UART RS485 {a.direction}"
    if a.action == "uart-de":
        return f"UART DE {a.enabled}"
    if a.action == "uart-status":
        return "UART STATUS"
    if a.action == "uart-errors":
        return "UART ERRORS" + (f" {a.clear}" if a.clear else "")
    if a.action == "uart-config":
        return f"UART CFG {a.baudrate} {a.data_bits} {a.parity} {a.stop_bits}"
    if a.action == "iso-config":
        return f"ISO CFG {a.baudrate} {a.convention}"
    if a.action == "iso-apdu":
        return f"ISO APDU {a.data}"
    if a.action == "uart-write":
        return f"UART WRITE {a.data}"
    if a.action == "uart-read":
        return f"UART READ {a.length}"
    if a.action == "spi-xfer":
        return f"SPI XFER {a.data}"
    if a.action == "eeprom-config":
        return f"EEPROM CFG {a.page_size} {a.timeout_ms}"
    if a.action == "spi-config":
        return f"SPI CFG {a.mode} {a.clock_hz} {a.bit_order}"
    if a.action == "i2c-recover":
        return "I2C RECOVER"
    if a.action == "i2c-config":
        return f"I2C CFG {a.clock_hz}"
    if a.action == "i2c-xfer":
        return f"I2C XFER {a.address} {a.tx} {a.rx_length}"
    if a.action == "eeprom-read":
        return f"EEPROM READ {a.address} {a.memory} {a.address_width} {a.length}"
    if a.action == "eeprom-write":
        return f"EEPROM WRITE {a.address} {a.memory} {a.address_width} {a.data}"
    if a.action == "flash-read":
        return f"FLASH READ {a.address} {a.length}"
    if a.action == "flash-write":
        return f"FLASH WRITE {a.address} {a.data}"
    if a.action == "flash-erase4k":
        return f"FLASH ERASE4K {a.address} CONFIRM"
    raise ValueError(f"unsupported action: {a.action}")


def validate_args(args: argparse.Namespace) -> None:
    if args.timeout <= 0:
        raise ValueError("timeout must be greater than zero")
    action = args.action or ""
    if action.startswith("gpio-") and action != "gpio-caps":
        if args.gpio_port.upper() != "A" or not 16 <= args.pin <= 23:
            raise ValueError("GPIO must be one of PA16..PA23")
    if action == "adc-config":
        check_range("ADC sample cycles", args.sample_cycles, 4, 11)
        if args.average not in (1, 2, 4, 8, 16):
            raise ValueError("ADC average must be 1, 2, 4, 8, or 16")
        check_range("ADC VREF mV", args.vref_mv, 1000, 5000)
    if action == "adc-read":
        check_range("ADC channel", args.channel, 1, 4)
    if action == "adc-scan":
        check_range("ADC scan start", args.start, 1, 4)
        check_range("ADC scan count", args.count, 1, 4 - args.start + 1)
    if action == "pwm-config":
        check_range("PWM channel", args.channel, 1, 1)
        check_range("PWM frequency", args.frequency, 1, 1_000_000)
        check_range("PWM duty", args.duty_permille, 0, 1000)
    if action == "pwm-duty":
        check_range("PWM channel", args.channel, 1, 1)
        check_range("PWM duty", args.duty_permille, 0, 1000)
    if action == "pwm-stop":
        check_range("PWM channel", args.channel, 1, 1)
    if action == "uart-config":
        check_range("UART baudrate", args.baudrate, 1200, 3_000_000)
    if action == "uart-read":
        check_range("UART read length", args.length, 1, 64)
    if action == "iso-config":
        check_range("ISO-7816 baudrate", args.baudrate, 1200, 3_000_000)
    if action == "i2c-config":
        check_range("I2C clock", args.clock_hz, 10_000, 400_000)
    if action == "eeprom-config":
        check_range("EEPROM page size", args.page_size, 1, 64)
        check_range("EEPROM timeout", args.timeout_ms, 1, 1000)
    if action == "spi-config":
        check_range("SPI mode", args.mode, 0, 3)
        check_range("SPI clock", args.clock_hz, 187_500, 24_000_000)
    if action == "i2c-xfer":
        check_range("I2C address", args.address, 0, 0x7F)
        check_range("I2C receive length", args.rx_length, 0, 64)
        if args.tx == "-" and args.rx_length == 0:
            raise ValueError("I2C transfer must transmit or receive data")
    if action in ("eeprom-read", "eeprom-write"):
        check_range("EEPROM address", args.address, 0, 0x7F)
        maximum = 0xFF if args.address_width == 1 else 0xFFFF
        check_range("EEPROM memory", args.memory, 0, maximum)
        if action == "eeprom-read":
            check_range("EEPROM read length", args.length, 1, 64)
    if action.startswith("flash-") and action != "flash-id":
        check_range("Flash address", args.address, 0, 0xFFFFFF)
        if action == "flash-read":
            check_range("Flash read length", args.length, 1, 64)
        elif (
            action == "flash-write"
            and (args.address & 0xFF) + len(args.data) // 2 > 256
        ):
            raise ValueError("Flash write crosses a 256-byte page boundary")


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.action == "list" or not args.action:
        found = list(ports())
        if not found:
            print("No serial ports found.")
        for port in found:
            print(f"{port.device}\t{port.description}")
        return 0
    if args.action == "apply-profile" and args.dry_run:
        try:
            profile = json.loads(args.file.read_text(encoding="utf-8"))
            if not isinstance(profile, dict):
                raise ValueError("profile root must be a JSON object")
            for command in profile_commands(profile):
                print(f"DRY-RUN {command}")
            return 0
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    if not args.port:
        print("error: --port is required for this command", file=sys.stderr)
        return 2
    device: Optional[USB2P] = None
    try:
        validate_args(args)
        device = USB2P(args.port, timeout=args.timeout)
        if args.action == "apply-profile":
            profile = json.loads(args.file.read_text(encoding="utf-8"))
            if not isinstance(profile, dict):
                raise ValueError("profile root must be a JSON object")
            for response in device.apply(profile_commands(profile)):
                print(response)
        else:
            print(device.require_ok(command_for(args)))
    except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        if device is not None:
            device.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
