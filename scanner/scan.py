"""ot-device-scanner: find industrial devices on a network and build an inventory.

For every host it checks the Modbus TCP and OPC UA ports. If a port is open,
it asks the device who it is (vendor, product / order number, firmware) and
writes one inventory row per device to the console and to a CSV file.

The scan is deliberately gentle: one TCP connect per port, one identification
request per protocol, short timeouts and no writes to the device.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import ipaddress
import logging
import sys
from dataclasses import asdict, dataclass, fields

logging.getLogger("asyncua").setLevel(logging.ERROR)
logging.getLogger("pymodbus").setLevel(logging.CRITICAL)

TIMEOUT_S = 2.0


@dataclass
class DeviceRow:
    ip: str
    port: int
    protocol: str
    vendor: str = ""
    product: str = ""
    order_number: str = ""
    firmware: str = ""
    status: str = "ok"


# ---------------------------------------------------------------- discovery
async def port_open(host: str, port: int, timeout: float = TIMEOUT_S) -> bool:
    """True if a TCP connection to host:port succeeds."""
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return True


# ---------------------------------------------------------------- Modbus TCP
async def identify_modbus(host: str, port: int) -> DeviceRow:
    """Read Device Identification (function code 43 / MEI type 14), basic objects."""
    from pymodbus.client import AsyncModbusTcpClient

    row = DeviceRow(host, port, "Modbus TCP")
    client = AsyncModbusTcpClient(host, port=port, timeout=TIMEOUT_S, retries=0)
    try:
        if not await client.connect():
            row.status = "no connection"
            return row
        # read code 0x02 = "regular" objects: basic (vendor, product code, revision) + product/model name
        resp = await client.read_device_information(read_code=0x02, object_id=0)
        if resp.isError():  # some devices only support the basic set
            resp = await client.read_device_information(read_code=0x01, object_id=0)
        if resp.isError():
            row.status = "device does not support identification"
            return row
        info = {k: (v.decode(errors="replace") if isinstance(v, bytes) else str(v))
                for k, v in resp.information.items()}
        row.vendor = info.get(0x00, "")        # VendorName
        row.order_number = info.get(0x01, "")  # ProductCode
        row.firmware = info.get(0x02, "")      # MajorMinorRevision
        row.product = info.get(0x04, "") or info.get(0x05, "")  # ProductName / ModelName (regular objects)
    except Exception as exc:  # report, never crash the whole scan
        row.status = f"error: {type(exc).__name__}"
    finally:
        client.close()
    return row


# ---------------------------------------------------------------- OPC UA
async def identify_opcua(host: str, port: int) -> DeviceRow:
    """Read Server/ServerStatus/BuildInfo (standard nodes, i=2262..2264)."""
    from asyncua import Client, ua

    row = DeviceRow(host, port, "OPC UA")
    client = Client(f"opc.tcp://{host}:{port}", timeout=TIMEOUT_S)
    try:
        await client.connect()
        node = lambda i: client.get_node(ua.NodeId(i, 0))  # noqa: E731
        row.product = str(await node(ua.ObjectIds.Server_ServerStatus_BuildInfo_ProductName).read_value())
        row.vendor = str(await node(ua.ObjectIds.Server_ServerStatus_BuildInfo_ManufacturerName).read_value())
        row.firmware = str(await node(ua.ObjectIds.Server_ServerStatus_BuildInfo_SoftwareVersion).read_value())
        # Standard BuildInfo has no order number. Real devices often expose it via the
        # OPC UA "Device Information" model (ProductCode) - a possible next step.
    except Exception as exc:
        row.status = f"error: {type(exc).__name__}"
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass
    return row


PROTOCOLS = {"modbus": identify_modbus, "opcua": identify_opcua}


# ---------------------------------------------------------------- scan
def expand_targets(targets: list[str]) -> list[str]:
    hosts: list[str] = []
    for t in targets:
        if "/" in t:
            net = ipaddress.ip_network(t, strict=False)
            hosts += [str(h) for h in (net.hosts() if net.num_addresses > 1 else [net.network_address])]
        else:
            hosts.append(t)
    return hosts


async def scan(hosts: list[str], ports: dict[str, list[int]]) -> list[DeviceRow]:
    rows: list[DeviceRow] = []
    sem = asyncio.Semaphore(32)  # limit parallel connections, keep the network calm

    async def check(host: str, proto: str, port: int) -> None:
        async with sem:
            if await port_open(host, port):
                rows.append(await PROTOCOLS[proto](host, port))

    await asyncio.gather(*(check(h, proto, p) for h in hosts for proto, plist in ports.items() for p in plist))
    return sorted(rows, key=lambda r: (ipaddress.ip_address(r.ip), r.port))


def write_csv(rows: list[DeviceRow], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=[fl.name for fl in fields(DeviceRow)])
        w.writeheader()
        w.writerows(asdict(r) for r in rows)


def print_table(rows: list[DeviceRow]) -> None:
    cols = [fl.name for fl in fields(DeviceRow)]
    data = [[str(getattr(r, c)) for c in cols] for r in rows]
    widths = [max(len(c), *(len(d[i]) for d in data)) if data else len(c) for i, c in enumerate(cols)]
    line = "  ".join(c.ljust(w) for c, w in zip(cols, widths))
    print(line)
    print("-" * len(line))
    for d in data:
        print("  ".join(v.ljust(w) for v, w in zip(d, widths)))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gentle inventory scan for Modbus TCP and OPC UA devices.")
    p.add_argument("targets", nargs="+", help="IP addresses or CIDR ranges, e.g. 127.0.0.1 or 192.168.0.0/24")
    p.add_argument("--modbus-ports", default="502,5020", help="comma-separated (default: 502,5020)")
    p.add_argument("--opcua-ports", default="4840", help="comma-separated (default: 4840)")
    p.add_argument("-o", "--output", default="inventory.csv")
    a = p.parse_args(argv)

    ports = {"modbus": [int(x) for x in a.modbus_ports.split(",") if x],
             "opcua": [int(x) for x in a.opcua_ports.split(",") if x]}
    hosts = expand_targets(a.targets)
    print(f"Scanning {len(hosts)} host(s): Modbus {ports['modbus']}, OPC UA {ports['opcua']} ...\n")
    rows = asyncio.run(scan(hosts, ports))
    if rows:
        print_table(rows)
    else:
        print("No devices found.")
    write_csv(rows, a.output)
    print(f"\n{len(rows)} device(s) found, inventory written to {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
