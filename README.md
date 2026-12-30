# ETC #lighthack USB-to-UDP Bridge

A lightweight Windows desktop utility that bridges an Arduino-based **ETC #lighthack** (OSC over SLIP USB Serial) to an **ETC Eos / Element console** over Ethernet **OSC UDP**.

Built specifically to let `#lighthack` encoder boxes work with **original ETC Element consoles running Windows XPe** (where native OSC-over-USB is unsupported) using any Windows laptop as an interim Ethernet bridge.

---

## Why This Exists

- **Native USB limitation on XPe:** Original Windows XPe Element desks (capped at Eos v2.9.x) do not support OSC over USB, but they *do* support OSC over Ethernet UDP.
- **Protocol translation:** The `#lighthack` Arduino firmware speaks **OSC 1.1 over SLIP Serial (`115200` baud)** and expects an `ETCOSC?` USB handshake plus periodic console packets to stay awake past its 5-second idle timeout.
- **Automatic handshake & keep-alive:** This bridge handles SLIP framing/de-framing in both directions, emulates the `ETCOSC?` handshake on connect, and sends `/eos/ping` keep-alives every 2 seconds so your encoders stay responsive throughout a show.

---

## Features

- **Simple Tkinter GUI** with auto-detected Arduino COM ports (`Refresh` button included)
- **Bidirectional SLIP Serial ↔ UDP OSC bridging** with live packet counters and optional packet logging
- **Automatic USB Handshake & Keep-Alive** (`Re-send Handshake` button available if the console restarts)
- **Persistent Settings:** Remembers your COM port, Element IP, and UDP ports between sessions (`%APPDATA%\LighthackBridge\config.json`)
- **Built-in Help Guide (PDF):** Accessible directly inside the app via **Help Guide (PDF)** or `F1`
- **Windows Installer (`Setup.exe`):** Includes optional automatic Windows Defender Firewall rule setup for inbound UDP port `8001`

---

## Quick Start (Windows Installer)

1. Download the latest release from the [Releases](https://github.com) page.
2. Run the installer.
   > **Note on Windows SmartScreen:** Because this open-source build is not signed with a commercial certificate, Windows may display *"Windows protected your PC"*. Click **More info → Run anyway** (or run directly from the Python source below).
3. Keep **"Allow incoming OSC feedback on UDP port 8001 in Windows Firewall"** checked during installation so Eos replies reach the bridge.

---

## Console & Network Setup

### 1. Ethernet IP Addressing
Connect your Windows laptop to the Element's Ethernet port (directly or via an unmanaged switch) on the same subnet:

| Device | Example IP Address | Subnet Mask |
| :--- | :--- | :--- |
| **ETC Element Console** | `10.101.90.101` | `255.255.0.0` |
| **Windows Laptop (Bridge)** | `10.101.90.102` | `255.255.0.0` |

### 2. Eos Configuration Utility (Shell)
1. Exit Eos to the Shell and open **Settings > Network**.
2. Scroll to **Interface Protocols** and enable **UDP Strings & OSC**.
3. Click **Accept** and launch Eos.

### 3. Eos Show Control Settings
Inside Eos, open **Setup > System Settings > Show Control > OSC** and set:

| Setting | Value |
| :--- | :--- |
| **OSC RX** | `Enabled` |
| **OSC TX** | `Enabled` |
| **OSC UDP RX Port** | `8000` |
| **OSC UDP TX Port** | `8001` |
| **OSC UDP TX IP Address** | *(your laptop's IP)* |

### 4. Connect the Lighthack
1. Plug your `#lighthack` box into the laptop via USB.
2. Launch **ETC Lighthack Bridge**, select your Arduino's COM port, verify the Element IP/ports, and click **Start Bridge**.
3. After a 2-second Arduino bootloader pause, the `#lighthack` LCD will switch from `Waiting...` to active parameters as soon as a channel is selected on the desk.


## Tested Hardware & Firmware

- **Console:** Original ETC Element (Windows XPe / Eos v2.9.x)
- **Lighthack Firmware:** Standard 2-encoder (`box_1`) Arduino sketch from [ETCLabs/lighthack](https://github.com/ETCLabs/lighthack)

---

## License

Released under the [MIT License](LICENSE).
