import importlib
import sys
import types
import unittest
from collections import deque


class FakeSerial:
    def __init__(self, *args, **kwargs):
        self.responses = deque()
        self.writes = []
        self.closed = False

    def reset_input_buffer(self):
        pass

    def write(self, data):
        self.writes.append(data)
        if data == b"HELP\r\n":
            self.responses.extend([b"OK COMMANDS\r\n", b"OK END\r\n"])
        else:
            self.responses.append(b"OK TEST\r\n")

    def flush(self):
        pass

    def read_until(self, terminator):
        return self.responses.popleft() if self.responses else b""

    def close(self):
        self.closed = True


def load_module():
    fake_serial = types.SimpleNamespace(
        Serial=FakeSerial,
        tools=types.SimpleNamespace(
            list_ports=types.SimpleNamespace(comports=lambda: [])
        ),
    )
    sys.modules["serial"] = fake_serial
    sys.modules["serial.tools"] = fake_serial.tools
    sys.modules["serial.tools.list_ports"] = fake_serial.tools.list_ports
    if "host.usb2p" in sys.modules:
        del sys.modules["host.usb2p"]
    sys.path.insert(0, "host")
    return importlib.import_module("usb2p")


class USB2PTests(unittest.TestCase):
    def test_profile_emits_adc_configuration_without_measurement(self):
        usb2p = load_module()
        self.assertEqual(
            usb2p.profile_commands({"adc": {"average": 8}}),
            ["ADC CFG 11 8 3300"],
        )

    def test_profile_accepts_adc_channels_1_to_4(self):
        usb2p = load_module()
        self.assertEqual(
            usb2p.profile_commands({"adc": {"channels": [1, 2, 3, 4]}}),
            ["ADC READ 1", "ADC READ 2", "ADC READ 3", "ADC READ 4"],
        )

    def test_profile_rejects_adc_channel_above_4(self):
        usb2p = load_module()
        with self.assertRaisesRegex(ValueError, "range"):
            usb2p.profile_commands({"adc": {"channels": [5]}})

    def test_profile_restricts_gpio_to_io0_through_io7(self):
        usb2p = load_module()
        self.assertEqual(
            usb2p.profile_commands({"gpio": [{"port": "A", "pin": 16, "mode": "OUT"}]}),
            ["GPIO CFG A 16 OUT NONE"],
        )
        with self.assertRaisesRegex(ValueError, "PA16..PA23"):
            usb2p.profile_commands({"gpio": [{"port": "B", "pin": 0, "mode": "OUT"}]})

    def test_profile_rejects_uart_iso_conflict(self):
        usb2p = load_module()
        profile = {"uart": {"baudrate": 115200}, "iso7816": {"baudrate": 9600}}
        with self.assertRaisesRegex(ValueError, "mutually exclusive"):
            usb2p.profile_commands(profile)

    def test_help_reads_until_end(self):
        usb2p = load_module()
        device = usb2p.USB2P("TEST")
        self.assertEqual(device.command("HELP"), "OK COMMANDS\nOK END")
        device.close()

    def test_adc_configuration_command(self):
        usb2p = load_module()
        args = usb2p.build_parser().parse_args(
            ["--port", "TEST", "adc-config", "11", "8", "3300"]
        )
        usb2p.validate_args(args)
        self.assertEqual(usb2p.command_for(args), "ADC CFG 11 8 3300")

    def test_adc_configuration_rejects_invalid_average(self):
        usb2p = load_module()
        args = usb2p.build_parser().parse_args(
            ["--port", "TEST", "adc-config", "11", "3", "3300"]
        )
        with self.assertRaisesRegex(ValueError, "average"):
            usb2p.validate_args(args)

    def test_spi_command(self):
        usb2p = load_module()
        args = usb2p.build_parser().parse_args(["--port", "TEST", "spi-xfer", "9F00"])
        usb2p.validate_args(args)
        self.assertEqual(usb2p.command_for(args), "SPI XFER 9F00")

    def test_spi_and_eeprom_configuration_commands(self):
        usb2p = load_module()
        args = usb2p.build_parser().parse_args(
            ["--port", "TEST", "spi-config", "3", "1000000", "LSB"]
        )
        usb2p.validate_args(args)
        self.assertEqual(usb2p.command_for(args), "SPI CFG 3 1000000 LSB")
        args = usb2p.build_parser().parse_args(
            ["--port", "TEST", "eeprom-config", "16", "20"]
        )
        usb2p.validate_args(args)
        self.assertEqual(usb2p.command_for(args), "EEPROM CFG 16 20")


if __name__ == "__main__":
    unittest.main()
