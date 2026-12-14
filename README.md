# ot-device-scanner

A small Python scanner that finds industrial devices on a network and builds an **inventory with vendor, product, order number and firmware version** – the data you need before you can match security advisories (CSAF/CVE) to the devices in a plant.

I built it to learn how OT protocols identify devices, after working with my CAN test bench ([ecu-can-test-bench](https://github.com/Rayssene/ecu-can-test-bench)). No real PLC was available, so the repo includes two **simulated devices** that answer like real ones.

## What it does

![Scan on Windows: two simulated devices found](docs/scan_windows.png)

```
Scanning 1 host(s): Modbus [502, 5020], OPC UA [4840] ...

ip         port  protocol    vendor                product                  order_number      firmware  status
--------------------------------------------------------------------------------------------------------------
127.0.0.1  4840  OPC UA      Demo Drives AG        Demo Edge Gateway EG-20                    2.7.0     ok
127.0.0.1  5020  Modbus TCP  Demo Automation GmbH  Demo PLC 1200            DA-PLC-1200-0AB0  V4.2.1    ok

2 device(s) found, inventory written to docs/example_inventory.csv
```

1. **Discovery:** one TCP connect per host and port (Modbus 502/5020, OPC UA 4840).
2. **Identification** – only standard read requests, no writes:
   - **Modbus TCP:** function code 43 / MEI 14 *Read Device Identification* → VendorName, ProductCode (order number), MajorMinorRevision (firmware), ProductName.
   - **OPC UA:** reads `Server/ServerStatus/BuildInfo` → ManufacturerName, ProductName, SoftwareVersion.
3. **Inventory:** printed as a table and written to CSV.

The scan is kept gentle on purpose (short timeouts, max. 32 parallel connections, read-only), because in OT a scan must never disturb a running plant.

## Project structure

```
sim/modbus_device.py   simulated PLC (Modbus TCP server with device identification)
sim/opcua_device.py    simulated edge gateway (OPC UA server with BuildInfo)
scanner/scan.py        the scanner
tests/test_scan.py     end-to-end test: starts both devices, scans, checks the inventory
docs/                  example output and inventory
```

## Run it (Windows, PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# terminal 1 and 2: start the simulated devices
python sim\modbus_device.py
python sim\opcua_device.py

# terminal 3: scan
python -m scanner.scan 127.0.0.1
```

Run the tests: `python -m pytest -q` (3 tests).

## Limits and next steps

- Tested only against **simulated devices**, not a real PLC.
- OPC UA `BuildInfo` has no order number; real devices often expose it via the OPC UA *Device Information* model (ProductCode) – next step.
- Not covered yet: **PROFINET DCP / I&M**, **SNMP**, **EtherNet/IP**, EtherCAT (layer 2, needs raw sockets).
- Next idea: compare the inventory against a CSAF advisory (order number + firmware range) and flag affected devices.

## What I learned

- Each protocol answers "who are you?" differently, and not every device supports it – the scanner has to report that instead of crashing.
- Ports and timeouts matter: a scan in a plant network must be slow and polite.
- Writing the end-to-end test first made it easy to change the scanner without breaking it.
