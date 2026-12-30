# ETC #lighthack USB-to-UDP Bridge

A lightweight Windows desktop utility that bridges an Arduino-based **ETC #lighthack** (or custom Eos OSC USB controller) over **SLIP USB Serial** to an **ETC Eos / Element console** over Ethernet **OSC UDP**.

Built specifically to let `#lighthack` encoder boxes work with **original ETC Element consoles running Windows XPe** (where native OSC-over-USB is unsupported) using any Windows laptop as an interim Ethernet bridge.

---

## Why This Exists

- **Native USB limitation on XPe:** Original Windows XPe Element desks (capped at Eos v2.9.x) do not support OSC over USB, but they *do* support OSC over Ethernet UDP.
- **Protocol translation:** The `#lighthack` Arduino firmware speaks **OSC 1.1 over SLIP Serial (`115200` baud)** and expects an `ETCOSC?` USB handshake plus periodic console packets to stay awake past its 5-second idle timeout.
- **Automatic handshake & keep-alive:** This bridge handles bidirectional SLIP framing, emulates the `ETCOSC?` handshake on connect, and sends `/eos/ping` keep-alives every 2 seconds so your encoders stay responsive throughout a show.

---

## Features

- **Show-Ready Desktop GUI:** Auto-detects Arduino COM ports (`Refresh` included) with selectable baud rates (`115200`, `57600`, `38400`, `9600`).
- **Auto-Start & USB Hot-Plug Reconnect:** Optionally auto-starts on launch and automatically reconnects if the USB cable is bumped or unplugged mid-show.
- **Network Diagnostics Built In:** Displays your laptop's active IPv4 address(es) right in the window and includes a one-click **Test Ping** button to verify Eos reachability and firewall rules.
- **Flexible Handshake Support:** Includes a **Send `ETCOSC?` handshake** toggle (for `box_1` / `box_2` vs. custom DIY Eos OSC sketches) plus a live **Re-send Handshake** button.
- **System Tray Support:** Minimize to the Windows System Tray (**To Tray**) with right-click **Open / Start / Stop / Quit** controls.
- **5 Booth & Console Themes:** Switch between **`dark`**, **`light`**, **`eos_blue`**, **`element_live`** (classic Element Live charcoal & yellow), and **`night_red`** (zero-white-light booth mode).
- **Persistent Settings:** Automatically saves your COM port, baud rate, IP/ports, theme, and auto-start options to `%APPDATA%\LighthackBridge\config.json`.
- **Embedded Help Guide (PDF):** Open anytime inside the app via **Help (PDF)** or `F1`.
- **Windows Installer (`Setup.exe`):** Installs the standalone `.exe`, Start Menu/Desktop shortcuts, and optionally configures the Windows Defender Firewall rule for inbound UDP port `8001`.

---

## Quick Start (Windows Installer)

1. Download **`LighthackBridge_Setup_v1.1.0.exe`** from the [Releases](https://github.com) page.
2. Run the installer.
   > **Note on Windows SmartScreen:** Because this open-source build is not signed with a commercial certificate, Windows may display *"Windows protected your PC"*. Click **More info → Run anyway** (or run directly from the Python source below).
3. Keep **"Allow incoming OSC feedback on UDP port 8001 in Windows Firewall"** checked during setup so Eos replies reach the bridge.

---

## Console & Network Setup

### 1. Ethernet IP Addressing
Connect your Windows laptop to the Element's Ethernet port (directly or via an unmanaged switch) on the same subnet. Your laptop's active IPv4 address is shown directly inside the bridge window (`Laptop IP: ...`).

| Device | Example IP Address | Subnet Mask |
| :--- | :--- | :--- |
| **ETC Element Console** | `10.101.90.101` | `255.255.0.0` |
| **Windows Laptop (Bridge)** | `10.101.90.102` | `255.255.0.0` |

### 2. Eos Configuration Utility (Shell / ECU)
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
| **OSC UDP TX IP Address** | `10.101.90.102` *(your laptop's IPv4 address)* |

### 4. Verify & Connect
1. Click **Test Ping** in the bridge to confirm Eos replies on UDP port `8001`.
2. Plug your `#lighthack` box into the laptop via USB, select its COM port, and click **Start Bridge**.
3. After a 2-second Arduino bootloader pause, the `#lighthack` screen will switch from `Waiting...` to active parameters as soon as a channel is selected on the desk.

---

## Running or Building from Source

### Requirements
- Windows 10 / 11 (x64 or ARM64)
- Python 3.10+

### Run from Python
```bash
pip install pyserial pillow pystray reportlab
python "Lighthack_Bridge_GUI.py"
```

## Tested Hardware & Firmware

- **Console:** Original ETC Element (Windows XPe / Eos v2.9.x)
- **Lighthack Firmware:** Standard 2-encoder (`box_1`) Arduino sketch from [ETCLabs/lighthack](https://github.com)

---

## License

Released under the [MIT License](LICENSE).
This program will change licenses in the next release (1.2.0). [PolyForm Noncommercial License 1.0.0](LICENSE(1.2.0+).md)!
