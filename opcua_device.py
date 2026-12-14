"""Simulated OPC UA server (e.g. an HMI or edge gateway) with manufacturer and firmware in BuildInfo.

Default endpoint: opc.tcp://127.0.0.1:4840
"""
import argparse
import asyncio
from datetime import datetime, timezone

import logging

from asyncua import Server

logging.getLogger("asyncua").setLevel(logging.ERROR)


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=4840)
    p.add_argument("--manufacturer", default="Demo Drives AG")
    p.add_argument("--product", default="Demo Edge Gateway EG-20")
    p.add_argument("--version", default="2.7.0")
    a = p.parse_args()

    server = Server()
    await server.init()
    server.set_endpoint(f"opc.tcp://{a.host}:{a.port}")
    server.set_server_name(a.product)
    await server.set_build_info(
        product_uri="urn:demo:edge-gateway",
        manufacturer_name=a.manufacturer,
        product_name=a.product,
        software_version=a.version,
        build_number="1",
        build_date=datetime.now(timezone.utc),
    )
    print(f"OPC UA device '{a.product}' listening on opc.tcp://{a.host}:{a.port}")
    async with server:
        while True:
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(main())
