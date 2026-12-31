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
- **Console IP Presets (`Save IP`):** Quickly switch between saved console IPs (`10.101.90.101` Element Primary, `10.101.90.102` Element Backup, `127.0.0.1` ETC Nomad) or save custom venue IPs.
- **Auto-Start & USB Hot-Plug Reconnect:** Optionally auto-starts on launch and automatically reconnects if the USB cable is bumped or unplugged mid-show.
- **Built-In Network & OSC Diagnostics:** Displays your laptop's active IPv4 address(es), includes a one-click **Test Ping** button, and decodes logged OSC traffic into human-readable addresses and parameter values.
- **Flexible Handshake Support:** Includes a **Send `ETCOSC?` handshake** toggle (for `box_1` / `box_2` vs. custom DIY Eos OSC sketches) plus a live **Re-send Handshake** button.
- **System Tray Support & Update Checker:** Minimize to the Windows System Tray (**To Tray**) and check GitHub for newer releases via **Updates**.
- **5 Booth & Console Themes:** Switch between **`dark`**, **`light`**, **`eos_blue`**, **`element_live`** (classic Element Live charcoal & yellow), and **`night_red`** (zero-white-light booth mode).
- **Embedded Help Guide (PDF):** Open anytime inside the app via **Help (PDF)** or `F1`.
- **Windows Installer (`Setup.exe`):** Installs the standalone `.exe`, Start Menu/Desktop shortcuts, and optionally configures the Windows Defender Firewall rule for inbound UDP port `8001`.

---

## Quick Start (Windows Installer)

1. Download **`LighthackBridge_Setup_v1.2.0.exe`** from the [Releases](https://github.com/BradleyO2010/LighthackToUDP/releases/latest) page.
2. Run the installer.
   > **Note on Windows SmartScreen:** Because this release is not signed with a commercial EV certificate, Windows may display *"Windows protected your PC"*. Click **More info → Run anyway** (or run directly from the Python source below).
3. Keep **"Allow incoming OSC feedback on UDP port 8001 in Windows Firewall"** checked during setup so Eos replies reach the bridge.
4. On first launch, enter your **12-Month Commercial Gumroad License Key**, Or if you are using the license for non commercial settings (See license.md), use the key 'NonCommercial' (once verified online, your license is cached locally for offline show use).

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

## Troubleshooting & FAQ

### The `#lighthack` screen stays stuck on `"Waiting..."`
- **Check Eos's OSC TX IP:** On the Element, confirm **OSC UDP TX IP Address** matches your laptop's Ethernet IPv4 address (shown as `Laptop IP:` inside the bridge) and that **OSC TX** is `Enabled`.
- **Check Windows Firewall:** Direct Ethernet links to a console have no internet access, so Windows often classifies them as **Public / Unidentified networks**. Ensure Windows Defender Firewall allows inbound **UDP port `8001`** on **both Private and Public** profiles.
- **Verify Handshake & Baud Rate:** Make sure **Send `ETCOSC?` handshake** is checked and the baud rate is set to **`115200`** (standard for official `#lighthack` firmware).

### `Test Ping` times out
- Confirm both the laptop and Element are on the same subnet (e.g. `10.101.90.101` and `10.101.90.102` with mask `255.255.0.0`) and that your Ethernet link light is active.
- Check that **UDP Strings & OSC** is enabled in the Element's **ECU (Shell) > Settings > Network > Interface Protocols** (changing this setting requires launching Eos afterwards).
- On the Element, open **Tab 99 (Diagnostics)** and enable **OSC Incoming** and **OSC Outgoing** to see whether `/eos/ping` is arriving at the desk.

### Turning the encoders doesn't move parameters on the Element
- Select a channel with pan/tilt or non-intensity parameters first (e.g., `Chan 1 Enter`).
- On some Eos v2.x builds, opening or touching the **ML Controls** tab once initializes parameter feedback over OSC.

### My Arduino COM port doesn't appear in the dropdown
- Click **Refresh** after plugging in the USB cable.
- If using an Arduino clone with a **CH340 / CH341** USB-to-serial chip, ensure the CH340 Windows driver is installed and the board shows up under **Device Manager > Ports (COM & LPT)**.

### Can I use this with Windows 7 Embedded Element consoles or ETC Nomad?
- **Windows 7 Embedded Element (Eos 2.6.1+):** Native OSC-over-USB works directly on the console without needing this bridge—though you can still use this bridge over Ethernet if desired.
- **ETC Nomad (Windows):** Yes—select `127.0.0.1` from the **Element IP Address** presets (if running on the same PC) and configure Nomad's OSC RX/TX ports (`8000` / `8001`) to match.

### Does this work with 4-encoder (`box_2`) or custom DIY Arduino OSC boxes?
- **Yes.** Standard `box_1` and `box_2` sketches use `115200` baud with **Send `ETCOSC?` handshake** enabled. For custom Arduino OSC sketches that don't expect `ETCOSC?`, uncheck **Send `ETCOSC?` handshake** and match your sketch's baud rate.

---


## Tested Hardware & Firmware

- **Console:** Original ETC Element (Windows XPe / Eos v2.9.x)
- **Lighthack Firmware:** Standard 2-encoder (`box_1`) Arduino sketch from [ETCLabs/lighthack](https://github.com/ETCLabs/lighthack)

---

## Licensing

This software is dual-licensed:

- **Free for Schools, Students & Non-Commercial Use:** Accredited schools, colleges, universities, charities, and individuals using the software for personal or non-commercial projects may use, modify, and distribute it free of charge under the [PolyForm Noncommercial License 1.0.0](LICENSE.md).
- **Commercial Venues & Production Companies:** Use by commercial theatres, receiving houses, touring productions, rental/hire companies, or corporate event providers requires a paid **12-Month Commercial License**.

### How to Obtain a Commercial License
- **Instant License (Card / PayPal):** Purchase a 12-month single-venue or organisation license via **[[My online Store](https://lighthacktoudp.gumroad.com/l/LighthackUDP)]** (your  license key is issued immediately upon checkout).
