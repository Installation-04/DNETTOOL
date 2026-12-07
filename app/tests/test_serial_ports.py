import sys
import types

import pytest

from dnet_diag import serial_ports
from dnet_diag.serial_ports import PortInfo, device_from_text


def test_label_variants():
    assert PortInfo("COM3", "USB Serial Port (COM3)").label == "COM3 — USB Serial Port"
    assert PortInfo("COM4", "Prolific USB-to-Serial Comm Port").label == "COM4 — Prolific USB-to-Serial Comm Port"
    assert PortInfo("COM1", "n/a").label == "COM1"
    assert PortInfo("COM1", "").label == "COM1"
    assert PortInfo("/dev/ttyUSB0", "FT232R USB UART").label == "/dev/ttyUSB0 — FT232R USB UART"


@pytest.mark.parametrize("text,expected", [("COM3 — USB Serial Port", "COM3"), ("  COM12  ", "COM12"), ("COM3", "COM3"),
                                           ("/dev/ttyUSB0 — FT232R", "/dev/ttyUSB0"), ("", ""), (None, "")])
def test_device_from_text(text, expected):
    assert device_from_text(text) == expected


def _fake_serial(monkeypatch, ports):
    mod = types.ModuleType("serial.tools.list_ports")
    mod.comports = lambda: [types.SimpleNamespace(device=d, description=desc) for d, desc in ports]
    tools = types.ModuleType("serial.tools")
    tools.list_ports = mod
    monkeypatch.setitem(sys.modules, "serial.tools", tools)
    monkeypatch.setitem(sys.modules, "serial.tools.list_ports", mod)


def test_list_ports_sorted_naturally(monkeypatch):
    _fake_serial(monkeypatch, [("COM10", "b"), ("COM2", "a"), ("COM1", "c"), ("", "vide")])
    assert [p.device for p in serial_ports.list_ports()] == ["COM1", "COM2", "COM10"]
    assert serial_ports.labels()[0] == "COM1 — c"


def test_list_ports_never_raises(monkeypatch):
    mod = types.ModuleType("serial.tools.list_ports")

    def boom():
        raise OSError("énumération impossible")
    mod.comports = boom
    tools = types.ModuleType("serial.tools")
    tools.list_ports = mod
    monkeypatch.setitem(sys.modules, "serial.tools", tools)
    monkeypatch.setitem(sys.modules, "serial.tools.list_ports", mod)
    assert serial_ports.list_ports() == []
