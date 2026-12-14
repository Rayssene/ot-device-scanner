"""End-to-end test: start both simulated devices, scan localhost, check the inventory."""
import csv
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scanner import scan  # noqa: E402


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_port(port: int, timeout: float = 15.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.2)
    raise RuntimeError(f"port {port} did not open")


@pytest.fixture(scope="module")
def devices():
    mb, ua = free_port(), free_port()
    procs = [
        subprocess.Popen([sys.executable, str(ROOT / "sim/modbus_device.py"), "--port", str(mb)], stdout=subprocess.DEVNULL),
        subprocess.Popen([sys.executable, str(ROOT / "sim/opcua_device.py"), "--port", str(ua)], stdout=subprocess.DEVNULL),
    ]
    try:
        wait_for_port(mb)
        wait_for_port(ua)
        yield mb, ua
    finally:
        for p in procs:
            p.terminate()
            p.wait(5)


def test_finds_and_identifies_both_devices(devices, tmp_path):
    mb, ua = devices
    out = tmp_path / "inv.csv"
    scan.main(["127.0.0.1", "--modbus-ports", str(mb), "--opcua-ports", str(ua), "-o", str(out)])
    rows = {r["protocol"]: r for r in csv.DictReader(out.open(encoding="utf-8"))}

    assert rows["Modbus TCP"]["vendor"] == "Demo Automation GmbH"
    assert rows["Modbus TCP"]["order_number"] == "DA-PLC-1200-0AB0"
    assert rows["Modbus TCP"]["firmware"] == "V4.2.1"
    assert rows["Modbus TCP"]["product"] == "Demo PLC 1200"
    assert rows["OPC UA"]["vendor"] == "Demo Drives AG"
    assert rows["OPC UA"]["product"] == "Demo Edge Gateway EG-20"
    assert rows["OPC UA"]["firmware"] == "2.7.0"
    assert all(r["status"] == "ok" for r in rows.values())


def test_closed_ports_give_empty_inventory(tmp_path):
    out = tmp_path / "inv.csv"
    port = free_port()  # nothing listens here
    scan.main(["127.0.0.1", "--modbus-ports", str(port), "--opcua-ports", str(port + 1), "-o", str(out)])
    assert list(csv.DictReader(out.open(encoding="utf-8"))) == []


def test_expand_targets_cidr():
    assert scan.expand_targets(["192.168.0.0/30"]) == ["192.168.0.1", "192.168.0.2"]
    assert scan.expand_targets(["10.0.0.5"]) == ["10.0.0.5"]
