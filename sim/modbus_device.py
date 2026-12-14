"""Simulated Modbus TCP device that answers "Read Device Identification" (FC 43 / MEI 14).

Stands in for a real PLC or drive so the scanner can be tested without hardware.
Default port 5020, because ports below 1024 need admin rights on Linux.
"""
import argparse
import asyncio

from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.pdu.device import ModbusDeviceIdentification
from pymodbus.server import StartAsyncTcpServer


def build_identity(vendor: str, product_code: str, revision: str, product_name: str) -> ModbusDeviceIdentification:
    identity = ModbusDeviceIdentification(
        info_name={
            "VendorName": vendor,
            "ProductCode": product_code,       # order number on real devices
            "MajorMinorRevision": revision,    # firmware version
            "ProductName": product_name,
            "ModelName": product_name,
        }
    )
    return identity


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5020)
    p.add_argument("--vendor", default="Demo Automation GmbH")
    p.add_argument("--product-code", default="DA-PLC-1200-0AB0")
    p.add_argument("--revision", default="V4.2.1")
    p.add_argument("--product-name", default="Demo PLC 1200")
    a = p.parse_args()

    device = ModbusDeviceContext(hr=ModbusSequentialDataBlock(1, [0] * 100))
    context = ModbusServerContext(devices=device, single=True)
    identity = build_identity(a.vendor, a.product_code, a.revision, a.product_name)
    print(f"Modbus device '{a.product_name}' listening on {a.host}:{a.port}")
    await StartAsyncTcpServer(context=context, identity=identity, address=(a.host, a.port))


if __name__ == "__main__":
    asyncio.run(main())
