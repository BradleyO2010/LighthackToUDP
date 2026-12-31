import ctypes
import json
import os
import socket
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
import serial  # type: ignore[import-not-found, reportMissingModuleSource]
import serial.tools.list_ports  # type: ignore[import-not-found, reportMissingModuleSource]
from PIL import Image, ImageTk # type: ignore
from gumroad_license import (
    check_cached_license,
    save_license_state,
    verify_gumroad_key,
)
import struct
import urllib.request
import webbrowser


try:
    import pystray # type: ignore
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False

SLIP_END = 0xC0
SLIP_ESC = 0xDB
SLIP_ESC_END = 0xDC
SLIP_ESC_ESC = 0xDD

APP_NAME = "LighthackBridge"
APP_VERSION = "1.2.0"
PDF_FILENAME = "Lighthack_Bridge_Help.pdf"
ICON_FILENAME = "osc-bridge-256.ico"
GITHUB_REPO = "BradleyO2010/LighthackToUDP"

DEFAULT_IP_PRESETS = [
            "10.101.90.101",  # ETC Element Primary
            "10.101.90.102",  # ETC Element Backup / Secondary
            "127.0.0.1",      # ETC Nomad (Localhost)
        ]

THEMES = {
    "dark": {
        "bg": "#0f172a", "panel": "#1e293b", "fg": "#f1f5f9",
        "muted": "#94a3b8", "input_bg": "#0f172a", "input_fg": "#f8fafc",
        "btn_bg": "#334155", "btn_active": "#475569", "log_bg": "#0b1120",
        "log_fg": "#e2e8f0", "border": "#334155", "ok": "#34d399",
        "warn": "#fbbf24", "err": "#f87171",
    },
    "light": {
        "bg": "#f0f0f0", "panel": "#e2e8f0", "fg": "#111827",
        "muted": "#4b5563", "input_bg": "#ffffff", "input_fg": "#111827",
        "btn_bg": "#e5e7eb", "btn_active": "#d1d5db", "log_bg": "#ffffff",
        "log_fg": "#111827", "border": "#cbd5e1", "ok": "#1b7a2b",
        "warn": "#b45309", "err": "#b00020",
    },
    "eos_blue": {
        "bg": "#151d28", "panel": "#1f2b3b", "fg": "#e6edf3",
        "muted": "#93c5fd", "input_bg": "#0d131b", "input_fg": "#f0f6fc",
        "btn_bg": "#26384f", "btn_active": "#334b6b", "log_bg": "#0d131b",
        "log_fg": "#93c5fd", "border": "#38bdf8", "ok": "#4ade80",
        "warn": "#fbbf24", "err": "#f87171",
    },
    "night_red": {
        "bg": "#120404", "panel": "#220808", "fg": "#fca5a5",
        "muted": "#f87171", "input_bg": "#0a0202", "input_fg": "#fecaca",
        "btn_bg": "#3b0d0d", "btn_active": "#521414", "log_bg": "#0a0202",
        "log_fg": "#f87171", "border": "#7f1d1d", "ok": "#fb7185",
        "warn": "#fca5a5", "err": "#ef4444",
    },
    "element": {
        "bg": "#1a1a1a",        # Classic Eos/Element Live charcoal background
        "panel": "#262626",     # Disabled control & tile fill
        "fg": "#f5f5f4",        # Crisp white/silver channel & label text
        "muted": "#facc15",     # Eos Live yellow/gold accent
        "input_bg": "#111111",  # Deep black-grey input fields
        "input_fg": "#fde047",  # Bright Eos Live yellow text inside fields
        "btn_bg": "#2e2e2e",    # Console softkey grey
        "btn_active": "#3f3f46",
        "log_bg": "#111111",    # Live table terminal background
        "log_fg": "#facc15",    # Classic Eos Live yellow readout
        "border": "#eab308",    # Eos Live gold/yellow channel box outline
        "ok": "#4ade80",        # Active / Connected green
        "warn": "#fbbf24",      # Amber warning
        "err": "#f87171",       # Stopped / Error red
    },

}


def resource_path(relative_path: str) -> str:
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def get_config_path() -> str:
    appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
    cfg_dir = os.path.join(appdata, APP_NAME)
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, "config.json")


def get_local_ips() -> str:
    lan_ips = []
    link_local = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip.startswith("127."):
                continue
            if ip.startswith("169.254."):
                if ip not in link_local:
                    link_local.append(ip)
            elif ip not in lan_ips:
                lan_ips.append(ip)
    except Exception:
        pass
    ips = lan_ips if lan_ips else link_local
    if not ips:
        return "No active network"
    if len(ips) > 2:
        return f"{ips[0]}, {ips[1]} (+{len(ips) - 2})"
    return ", ".join(ips)



def slip_encode(packet: bytes) -> bytes:
    out = bytearray([SLIP_END])
    for b in packet:
        if b == SLIP_END:
            out.extend([SLIP_ESC, SLIP_ESC_END])
        elif b == SLIP_ESC:
            out.extend([SLIP_ESC, SLIP_ESC_ESC])
        else:
            out.append(b)
    out.append(SLIP_END)
    return bytes(out)


def build_osc_ping() -> bytes:
    return b"/eos/ping\x00\x00\x00,\x00\x00\x00"

def _parse_version(ver_str: str) -> tuple[int, ...]:
    cleaned = ver_str.strip().lstrip("vV").split("-")[0]
    parts = []
    for p in cleaned.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def format_osc_packet(packet: bytes) -> str:
    """Decode raw OSC 1.1 bytes into a clean human-readable address + arguments string."""
    try:
        if not packet.startswith(b"/"):
            return packet.decode("utf-8", errors="replace")

        end_addr = packet.find(b"\x00")
        if end_addr == -1:
            return packet.decode("utf-8", errors="replace")
        address = packet[:end_addr].decode("utf-8", errors="replace")
        idx = (end_addr + 4) & ~3

        if idx >= len(packet) or packet[idx : idx + 1] != b",":
            return address

        end_tags = packet.find(b"\x00", idx)
        if end_tags == -1:
            return address
        tags = packet[idx + 1 : end_tags].decode("ascii", errors="ignore")
        idx = (end_tags + 4) & ~3

        args = []
        for tag in tags:
            if tag == "i" and idx + 4 <= len(packet):
                val = struct.unpack(">i", packet[idx : idx + 4])[0]
                args.append(str(val))
                idx += 4
            elif tag == "f" and idx + 4 <= len(packet):
                val = struct.unpack(">f", packet[idx : idx + 4])[0]
                args.append(f"{val:.3f}".rstrip("0").rstrip(".") or "0")
                idx += 4
            elif tag == "s":
                end_s = packet.find(b"\x00", idx)
                if end_s == -1:
                    break
                s_val = packet[idx:end_s].decode("utf-8", errors="replace")
                args.append(f'"{s_val}"')
                idx = (end_s + 4) & ~3
            elif tag == "T":
                args.append("True")
            elif tag == "F":
                args.append("False")

        return f"{address}  [{', '.join(args)}]" if args else address
    except Exception:
        return repr(packet)



class LighthackBridgeGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                f"ETCLabs.LighthackBridge.{APP_VERSION}"
            )
        except Exception:
            pass

        self.icon_path = resource_path(ICON_FILENAME)
        if os.path.exists(self.icon_path):
            try:
                self.root.iconbitmap(default=self.icon_path)
            except Exception:
                pass
            try:
                ico = Image.open(self.icon_path)
                self._tk_icons = [
                    ImageTk.PhotoImage(ico.resize((s, s), Image.LANCZOS))
                    for s in (16, 32, 48, 64)
                ]
                self.root.iconphoto(True, *self._tk_icons)
            except Exception:
                pass

        self.root.title(f"ETC Lighthack USB-to-UDP Bridge v{APP_VERSION}")
        self.root.geometry("600x540")
        self.root.resizable(False, False)

        self.running = False
        self.reconnecting = False
        self.ser = None
        self.sock = None
        self.tray_icon = None
        self.active_com_port = ""
        self.active_baud = 115200
        self.target_addr = ("10.101.90.101", 8000)
        self.tx_count = 0
        self.rx_count = 0

        self.config = self.load_config()
        self.saved_ips = self.config.get("saved_ips", list(DEFAULT_IP_PRESETS))
        self.theme = self.config.get("theme", "dark")
        if self.theme not in THEMES:
            self.theme = "dark"

        self._build_ui()
        self.refresh_ports()
        self.root.bind("<F1>", self.open_help_shortcut)

        if self.config.get("auto_start", False) and self.port_var.get():
            self.root.after(500, self.start_bridge)

        licensed, _ = check_cached_license()
        self.update_license_banner()
        if not licensed:
            self.root.after(200, lambda: self.show_license_dialog(force_prompt=True))
        elif self.config.get("auto_start", False) and self.port_var.get():
            self.root.after(500, self.start_bridge)


    def open_help_shortcut(self, event=None):
        del event
        self.open_help_pdf()

    def check_for_updates(self, manual: bool = False):
        if "YOUR_USERNAME" in GITHUB_REPO:
            if manual:
                messagebox.showinfo("Update Check", "Set GITHUB_REPO in the script to enable update checks.")
            return

        def _worker():
            api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
            req = urllib.request.Request(
                api_url,
                headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"},
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                latest_tag = data.get("tag_name", "").strip()
                html_url = data.get("html_url", f"https://github.com/{GITHUB_REPO}/releases")

                if latest_tag and _parse_version(latest_tag) > _parse_version(APP_VERSION):
                    self.log(f"Update available: {latest_tag} (current: v{APP_VERSION})")

                    def _prompt():
                        if messagebox.askyesno(
                            "Update Available",
                            f"A newer version ({latest_tag}) of ETC Lighthack Bridge is available!\n"
                            f"You are currently running v{APP_VERSION}.\n\n"
                            "Would you like to open the download page?",
                        ):
                            webbrowser.open(html_url)

                    self.root.after(0, _prompt)
                elif manual:
                    self.log(f"You are running the latest version (v{APP_VERSION}).")
                    self.root.after(
                        0,
                        lambda: messagebox.showinfo(
                            "Up to Date",
                            f"ETC Lighthack Bridge v{APP_VERSION} is the latest release.",
                        ),
                    )
            except Exception as e:
                if manual:
                    self.log(f"Update check failed: {e}")
                    self.root.after(
                        0,
                        lambda: messagebox.showwarning(
                            "Update Check Failed",
                            "Could not reach GitHub to check for updates.\nCheck your internet connection.",
                        ),
                    )

        threading.Thread(target=_worker, daemon=True).start()


    def load_config(self) -> dict:
        defaults = {
            "com_port": "",
            "baud_rate": "115200",
            "element_ip": "10.101.90.101",
            "saved_ips": list(DEFAULT_IP_PRESETS),
            "element_rx_port": "8000",
            "laptop_rx_port": "8001",
            "theme": "dark",
            "auto_start": False,
            "send_handshake": True,
        }

        try:
            with open(get_config_path(), "r", encoding="utf-8") as f:
                defaults.update(json.load(f))
        except Exception:
            pass
        return defaults

    def save_config(self):
        selection = self.port_var.get()
        com_port = selection.split(" - ")[0].strip() if selection else ""
        data = {
            "com_port": com_port,
            "baud_rate": self.baud_var.get().strip(),
            "element_ip": self.ip_var.get().strip(),
            "saved_ips": self.saved_ips,
            "element_rx_port": self.tx_port_var.get().strip(),
            "laptop_rx_port": self.rx_port_var.get().strip(),
            "theme": self.theme,
            "auto_start": bool(self.auto_start_var.get()),
            "send_handshake": bool(self.handshake_var.get()),
        }

        try:
            with open(get_config_path(), "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _build_ui(self):
        pad = {"padx": 10, "pady": 5}

        cfg = ttk.LabelFrame(self.root, text="Connection Settings", padding=10)
        cfg.pack(fill="x", **pad)

        # --- REPLACE ROWS 0, 1, AND 2 WITH THIS BLOCK ---
        # Row 0: COM Port + Baud + Refresh
        ttk.Label(cfg, text="Lighthack COM Port:").grid(row=0, column=0, sticky="w", pady=4)
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(cfg, textvariable=self.port_var, width=22, state="readonly")
        self.port_combo.grid(row=0, column=1, sticky="w", padx=6, pady=4)

        self.baud_var = tk.StringVar(value=str(self.config.get("baud_rate", "115200")))
        self.baud_combo = ttk.Combobox(
            cfg,
            textvariable=self.baud_var,
            values=["115200", "57600", "38400", "9600"],
            width=7,
            state="readonly",
        )
        self.baud_combo.grid(row=0, column=2, sticky="w", padx=(0, 6), pady=4)

        self.refresh_btn = ttk.Button(cfg, text="Refresh", command=self.refresh_ports, width=8)
        self.refresh_btn.grid(row=0, column=3, sticky="e", pady=4)

        # Row 1: Element IP Preset Combobox + Save IP + Test Ping
        ttk.Label(cfg, text="Element IP Address:").grid(row=1, column=0, sticky="w", pady=4)
        self.ip_var = tk.StringVar(value=self.config["element_ip"])
        self.ip_combo = ttk.Combobox(
            cfg,
            textvariable=self.ip_var,
            values=self.saved_ips,
            width=22,
            state="normal",  # Allows both typing custom IPs and picking presets
        )
        self.ip_combo.grid(row=1, column=1, sticky="w", padx=6, pady=4)

        self.save_ip_btn = ttk.Button(cfg, text="Save IP", command=self.save_current_ip, width=7)
        self.save_ip_btn.grid(row=1, column=2, sticky="w", padx=(0, 6), pady=4)

        self.ping_btn = ttk.Button(cfg, text="Test Ping", command=self.test_element_ping, width=8)
        self.ping_btn.grid(row=1, column=3, sticky="e", pady=4)


        # Row 2: Element RX Port + Laptop IP Readout
        ttk.Label(cfg, text="Element OSC RX Port:").grid(row=2, column=0, sticky="w", pady=4)
        self.tx_port_var = tk.StringVar(value=self.config["element_rx_port"])
        self.tx_port_entry = ttk.Entry(cfg, textvariable=self.tx_port_var, width=12)
        self.tx_port_entry.grid(row=2, column=1, sticky="w", padx=6, pady=4)

        self.local_ip_label = ttk.Label(
            cfg, text=f"Laptop IP: {get_local_ips()}", wraplength=230, justify="left"
        )
        self.local_ip_label.grid(row=2, column=2, columnspan=2, sticky="w", pady=4)
        # ------------------------------------------------

        # Row 3: Laptop RX Port + Options (stays right below as-is)
        self.local_ip_label = ttk.Label(cfg, text=f"Laptop IP: {get_local_ips()}")
        self.local_ip_label.grid(row=2, column=2, columnspan=2, sticky="w", pady=4)

        ttk.Label(cfg, text="Laptop OSC RX Port:").grid(row=3, column=0, sticky="w", pady=4)
        self.rx_port_var = tk.StringVar(value=self.config["laptop_rx_port"])
        self.rx_port_entry = ttk.Entry(cfg, textvariable=self.rx_port_var, width=12)
        self.rx_port_entry.grid(row=3, column=1, sticky="w", padx=6, pady=4)

        self.handshake_var = tk.BooleanVar(value=self.config.get("send_handshake", True))
        self.handshake_chk = ttk.Checkbutton(
            cfg, text="Send ETCOSC? handshake",
            variable=self.handshake_var, command=self.save_config,
        )
        self.handshake_chk.grid(row=3, column=2, columnspan=2, sticky="w", pady=4)

        self.auto_start_var = tk.BooleanVar(value=self.config.get("auto_start", False))
        ttk.Checkbutton(
            cfg, text="Auto-start bridge on launch (with USB auto-reconnect)",
            variable=self.auto_start_var, command=self.save_config,
        ).grid(row=4, column=0, columnspan=4, sticky="w", pady=(4, 0))

        ctrl = ttk.Frame(self.root)
        ctrl.pack(fill="x", **pad)
        self.toggle_btn = ttk.Button(ctrl, text="Start Bridge", command=self.toggle_bridge, width=13)
        self.toggle_btn.pack(side="left")
        self.rehandshake_btn = ttk.Button(
            ctrl, text="Re-send Handshake", command=self.send_handshake,
            state="disabled", width=18, style="Rehandshake.TButton",
        )
        self.rehandshake_btn.pack(side="left", padx=6)
        self.help_btn = ttk.Button(ctrl, text="Help (PDF)", command=self.open_help_pdf, width=11)
        self.help_btn.pack(side="left")
        if HAS_TRAY:
            self.tray_btn = ttk.Button(ctrl, text="To Tray", command=self.minimize_to_tray, width=9)
            self.tray_btn.pack(side="left", padx=(6, 0))

        self.status_label = ttk.Label(ctrl, text="● Stopped", font=("Segoe UI", 10, "bold"))
        self.status_label.pack(side="right")

        stats = ttk.Frame(self.root)
        stats.pack(fill="x", padx=10, pady=2)
        self.stats_label = ttk.Label(stats, text="Box → Element: 0   |   Element → Box: 0")
        self.stats_label.pack(side="left")

        self.verbose_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(stats, text="Log OSC packets", variable=self.verbose_var).pack(side="right")

        self.theme_var = tk.StringVar(value=self.theme)
        self.theme_combo = ttk.Combobox(
            stats, textvariable=self.theme_var,
            values=list(THEMES.keys()), state="readonly", width=10,
        )
        self.theme_combo.pack(side="right", padx=(0, 8))
        self.theme_combo.bind("<<ComboboxSelected>>", self.on_theme_change)

        log_frame = ttk.LabelFrame(self.root, text="Activity Log", padding=6)
        log_frame.pack(fill="both", expand=True, **pad)
        self.log_scroll = ttk.Scrollbar(log_frame, orient="vertical")
        self.log_scroll.pack(side="right", fill="y", padx=(4, 0))
        self.log_box = tk.Text(
            log_frame, height=10, state="disabled", font=("Consolas", 9),
            yscrollcommand=self.log_scroll.set, relief="flat",
            borderwidth=0, highlightthickness=1,
        )
        self.log_box.pack(side="left", fill="both", expand=True)
        self.log_scroll.configure(command=self.log_box.yview)

        # Bottom License Status Bar
        lic_bar = ttk.Frame(self.root)
        lic_bar.pack(fill="x", padx=10, pady=(0, 8))

        self.license_label = ttk.Label(lic_bar, text="")
        self.license_label.pack(side="left")

        self.license_btn = ttk.Button(
         lic_bar, text="License...", command=lambda: self.show_license_dialog(False), width=10
        )
        self.license_btn.pack(side="right")

        self.update_btn = ttk.Button(
         lic_bar, text="Updates", command=lambda: self.check_for_updates(manual=True), width=9
        )
        self.update_btn.pack(side="right", padx=(0, 6))


        self.apply_theme()

    def update_license_banner(self):
        ok, status_msg = check_cached_license()
        t = THEMES.get(self.theme, THEMES["dark"])
        self.license_label.configure(text=status_msg, foreground=t["muted"] if ok else t["err"])

    def show_license_dialog(self, force_prompt: bool = False):
        win = tk.Toplevel(self.root)
        win.title("Software License — ETC Lighthack Bridge")
        win.geometry("480x280")
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        t = THEMES.get(self.theme, THEMES["dark"])
        win.configure(bg=t["bg"])

        try:
            win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            val = ctypes.c_int(0 if self.theme == "light" else 1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass

        if force_prompt:
            win.protocol("WM_DELETE_WINDOW", self.on_close)

        frm = ttk.Frame(win, padding=14)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Select License Mode", font=("Segoe UI", 11, "bold")).pack(
            anchor="w", pady=(0, 6)
        )

        ttk.Label(
            frm,
            text=(
                "• Schools, students & non-commercial users: Free under PolyForm Noncommercial 1.0.0. Use key 'NonCommercial'.\n"
                "• Commercial theatres & production companies: Enter your 12-Month License Key."
            ),
            wraplength=450,
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        key_row = ttk.Frame(frm)
        key_row.pack(fill="x", pady=4)
        ttk.Label(key_row, text="License Key:").pack(side="left")
        key_var = tk.StringVar()
        key_entry = ttk.Entry(key_row, textvariable=key_var, width=36)
        key_entry.pack(side="left", padx=8)
        key_entry.focus_set()

        msg_label = ttk.Label(frm, text="", wraplength=450)
        msg_label.pack(anchor="w", pady=6)

        def _activate_key():
            msg_label.configure(text="Verifying License key with Gumroad...", foreground=t["muted"])
            win.update_idletasks()
            ok, msg = verify_gumroad_key(key_var.get())
            if ok:
                self.log(msg)
                self.update_license_banner()
                win.destroy()
                if force_prompt and self.config.get("auto_start", False) and self.port_var.get():
                    self.root.after(300, self.start_bridge)
            else:
                msg_label.configure(text=msg, foreground=t["err"])

        def _use_educational():
            save_license_state({"mode": "educational"})
            self.log("Activated Educational / Non-Commercial License (Free).")
            self.update_license_banner()
            win.destroy()
            if force_prompt and self.config.get("auto_start", False) and self.port_var.get():
                self.root.after(300, self.start_bridge)

        btn_row = ttk.Frame(frm)
        btn_row.pack(fill="x", pady=(10, 0))
        ttk.Button(btn_row, text="Activate Product Key", command=_activate_key).pack(side="left", expand=True)

    def on_theme_change(self, event=None):
        del event
        chosen = self.theme_var.get()
        if chosen in THEMES:
            self.theme = chosen
            self.apply_theme()
            self.save_config()
            self.theme_combo.selection_clear()

    def apply_theme(self):
        t = THEMES.get(self.theme, THEMES["dark"])
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.root.configure(bg=t["bg"])
        style.configure(".", background=t["bg"], foreground=t["fg"], bordercolor=t["border"])
        style.configure("TFrame", background=t["bg"])
        style.configure("TLabelframe", background=t["bg"], foreground=t["fg"])
        style.configure("TLabelframe.Label", background=t["bg"], foreground=t["fg"])
        style.configure("TLabel", background=t["bg"], foreground=t["fg"])
        style.configure("TCheckbutton", background=t["bg"], foreground=t["fg"])
        style.map("TCheckbutton", background=[("active", t["bg"])])

        self.local_ip_label.configure(foreground=t["muted"])

        style.configure(
            "TButton", background=t["btn_bg"], foreground=t["fg"],
            padding=(8, 4), relief="flat",
        )
        style.map(
            "TButton",
            background=[("active", t["btn_active"]), ("pressed", t["btn_active"])],
            foreground=[("disabled", "#64748b")],
        )
        style.configure(
            "Rehandshake.TButton",
            background="#3c5f7a", foreground="#dbeafe",
            padding=(8, 4), relief="flat",
        )
        style.map(
            "Rehandshake.TButton",
            background=[("active", "#507896"), ("pressed", "#294b66")],
            foreground=[("disabled", "#94a3b8")],
        )

        style.configure(
            "TEntry", fieldbackground=t["input_bg"],
            foreground=t["input_fg"], insertcolor=t["fg"], padding=(6, 4),
        )
        style.configure(
            "TCombobox", fieldbackground=t["input_bg"], background=t["input_bg"],
            foreground=t["input_fg"], arrowcolor=t["fg"], padding=(6, 4),
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", t["input_bg"]), ("disabled", t["panel"]), ("!disabled", t["input_bg"])],
            background=[("readonly", t["input_bg"]), ("disabled", t["panel"]), ("!disabled", t["input_bg"])],
            foreground=[("readonly", t["input_fg"]), ("disabled", "#64748b"), ("!disabled", t["input_fg"])],
            selectbackground=[("readonly", t["input_bg"])],
            selectforeground=[("readonly", t["input_fg"])],
        )

        for sb_style in ("TScrollbar", "Vertical.TScrollbar"):
            style.configure(
                sb_style, background=t["btn_bg"], troughcolor=t["log_bg"],
                bordercolor=t["log_bg"], lightcolor=t["btn_bg"],
                darkcolor=t["btn_bg"], arrowcolor=t["fg"], gripcount=0,
            )
            style.map(
                sb_style,
                background=[
                    ("active", t["btn_active"]),
                    ("pressed", t["btn_active"]),
                    ("!disabled", t["btn_bg"]),
                ],
            )

        self.root.option_add("*TCombobox*Listbox*Background", t["input_bg"])
        self.root.option_add("*TCombobox*Listbox*Foreground", t["input_fg"])
        self.root.option_add("*TCombobox*Listbox*selectBackground", t["btn_active"])
        self.root.option_add("*TCombobox*Listbox*selectForeground", t["fg"])

        for cb in (self.port_combo, self.baud_combo, self.ip_combo, self.theme_combo):
            try:
                popdown = cb.tk.eval(f"ttk::combobox::PopdownWindow {cb}")
                cb.tk.call(
                    f"{popdown}.f.l",
                    "configure",
                    "-background", t["input_bg"],
                    "-foreground", t["input_fg"],
                    "-selectbackground", t["btn_active"],
                    "-selectforeground", t["fg"],
                )
            except Exception:
                pass

        self.log_box.configure(
            bg=t["log_bg"], fg=t["log_fg"], insertbackground=t["fg"],
            highlightbackground=t["border"], highlightcolor=t["border"],
        )
        self._refresh_status_label()
        self.update_license_banner()

        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            val = ctypes.c_int(0 if self.theme == "light" else 1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)
            )
        except Exception:
            pass


    def _refresh_status_label(self):
        t = THEMES.get(self.theme, THEMES["dark"])
        if self.reconnecting:
            self.status_label.configure(text="● Reconnecting...", foreground=t["warn"])
        elif self.running:
            self.status_label.configure(text="● Running", foreground=t["ok"])
        else:
            self.status_label.configure(text="● Stopped", foreground=t["err"])

    def open_help_pdf(self):
        pdf_path = resource_path(PDF_FILENAME)
        if not os.path.exists(pdf_path):
            messagebox.showerror("Help Not Found", f"Could not locate {PDF_FILENAME}.")
            return
        try:
            os.startfile(pdf_path)
        except Exception as e:
            messagebox.showerror("Error Opening PDF", str(e))

    def refresh_ports(self):
        self.local_ip_label.configure(text=f"Laptop IP: {get_local_ips()}")
        ports = serial.tools.list_ports.comports()
        items = [f"{p.device} - {p.description}" for p in ports]
        self.port_combo["values"] = items
        if items:
            saved = self.config.get("com_port", "")
            selected = items[0]
            for item in items:
                if saved and item.startswith(saved + " "):
                    selected = item
                    break
                if "Arduino" in item or "CH340" in item or "USB Serial" in item:
                    selected = item
            self.port_combo.set(selected)
        else:
            self.port_combo.set("")

    def test_element_ping(self):
        element_ip = self.ip_var.get().strip()
        try:
            rx_port = int(self.tx_port_var.get().strip())
            listen_port = int(self.rx_port_var.get().strip())
        except ValueError:
            self.log("PING ERROR: Ports must be valid numbers.")
            return

        if not (1 <= rx_port <= 65535 and 1 <= listen_port <= 65535):
            self.log("PING ERROR: Ports must be between 1 and 65535.")
            return

        if self.running and self.sock:
            try:
                self.sock.sendto(build_osc_ping(), (element_ip, rx_port))
                self.log(f"Sent /eos/ping to {element_ip}:{rx_port}.")
            except Exception as e:
                self.log(f"Ping failed: {e}")
            return

        def _probe():
            probe_sock = None
            try:
                probe_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                probe_sock.settimeout(1.2)
                probe_sock.bind(("0.0.0.0", listen_port))
                probe_sock.sendto(build_osc_ping(), (element_ip, rx_port))
                self.log(f"Pinging {element_ip}:{rx_port} (listening on :{listen_port})...")
                data, addr = probe_sock.recvfrom(4096)
                self.log(f"PING OK! Reply from {addr[0]}:{addr[1]} ({len(data)} bytes).")
            except socket.timeout:
                self.log(
                    f"PING TIMEOUT: No reply from {element_ip} on :{listen_port}. "
                    "Check Element IP, Eos OSC TX IP, and Windows Firewall."
                )
            except Exception as e:
                self.log(f"PING ERROR: {e}")
            finally:
                if probe_sock:
                    probe_sock.close()

        threading.Thread(target=_probe, daemon=True).start()

    def log(self, msg: str):
        def _append():
            self.log_box.configure(state="normal")
            timestamp = time.strftime("%H:%M:%S")
            self.log_box.insert("end", f"[{timestamp}] {msg}\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.root.after(0, _append)

    def update_counters(self):
        self.root.after(
            0,
            lambda: self.stats_label.configure(
                text=f"Box → Element: {self.tx_count}   |   Element → Box: {self.rx_count}"
            ),
        )

    def set_inputs_state(self, state: str):
        combo_state = "readonly" if state == "normal" else "disabled"
        self.port_combo.configure(state=combo_state)
        self.baud_combo.configure(state=combo_state)
        self.refresh_btn.configure(state=state)
        self.ip_combo.configure(state="normal" if state == "normal" else "disabled")
        self.save_ip_btn.configure(state=state)
        self.tx_port_entry.configure(state=state)
        self.rx_port_entry.configure(state=state)


    def toggle_bridge(self):
        if not self.running:
            self.start_bridge()
        else:
            self.stop_bridge()

    def start_bridge(self):

        licensed, lic_msg = check_cached_license()
        if not licensed:
            self.log(f"LICENSE REQUIRED: {lic_msg}")
            self.show_license_dialog(force_prompt=False)
            return


        selection = self.port_var.get()
        if not selection:
            self.log("ERROR: No COM port selected.")
            return

        self.active_com_port = selection.split(" - ")[0].strip()
        element_ip = self.ip_var.get().strip()
        try:
            self.active_baud = int(self.baud_var.get().strip())
            element_rx_port = int(self.tx_port_var.get().strip())
            laptop_rx_port = int(self.rx_port_var.get().strip())
        except ValueError:
            self.log("ERROR: Ports and baud rate must be valid numbers.")
            return

        if not (1 <= element_rx_port <= 65535 and 1 <= laptop_rx_port <= 65535):
            self.log("ERROR: Ports must be between 1 and 65535.")
            return

        self.save_config()
        self.tx_count = 0
        self.rx_count = 0
        self.update_counters()

        try:
            self.ser = serial.Serial(self.active_com_port, self.active_baud, timeout=0.05)
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.settimeout(0.5)
            self.sock.bind(("0.0.0.0", laptop_rx_port))
        except Exception as e:
            self.log(f"Connection failed: {e}")
            self.cleanup_sockets()
            return

        self.running = True
        self.reconnecting = False
        self.set_inputs_state("disabled")
        self.toggle_btn.configure(text="Stop Bridge")
        self.rehandshake_btn.configure(state="normal")
        self._refresh_status_label()
        self.target_addr = (element_ip, element_rx_port)
        self.log(
            f"Opened {self.active_com_port} @ {self.active_baud} & UDP "
            f":{laptop_rx_port} -> {element_ip}:{element_rx_port}"
        )
        self.log("Waiting 2s for Arduino bootloader...")

        threading.Thread(target=self._serial_worker, daemon=True).start()
        threading.Thread(target=self._udp_to_serial, daemon=True).start()
        threading.Thread(target=self._keep_alive, daemon=True).start()

    def send_handshake(self):
        if not self.running or not self.ser or not self.ser.is_open:
            return
        try:
            if self.handshake_var.get():
                self.ser.write(slip_encode(b"ETCOSC?"))
                self.sock.sendto(build_osc_ping(), self.target_addr)
                self.log("Sent ETCOSC? handshake to Lighthack + /eos/ping to Element.")
            else:
                self.sock.sendto(build_osc_ping(), self.target_addr)
                self.log("Sent /eos/ping to Element (ETCOSC? handshake skipped).")
        except Exception as e:
            self.log(f"Handshake error: {e}")

    def _serial_worker(self):
        first_connect = True
        while self.running:
            if not first_connect:
                self.reconnecting = True
                self.root.after(0, self._refresh_status_label)
                self.log(f"USB disconnected. Waiting for {self.active_com_port} to return...")
                while self.running:
                    available = [p.device for p in serial.tools.list_ports.comports()]
                    if self.active_com_port in available:
                        try:
                            self.ser = serial.Serial(
                                self.active_com_port, self.active_baud, timeout=0.05
                            )
                            self.reconnecting = False
                            self.root.after(0, self._refresh_status_label)
                            self.log(
                                f"Reconnected to {self.active_com_port}! "
                                "Waiting 2s for bootloader..."
                            )
                            break
                        except Exception:
                            pass
                    time.sleep(1.5)
                if not self.running:
                    break

            first_connect = False
            time.sleep(2.0)
            if not self.running:
                break

            try:
                self.ser.reset_input_buffer()
                self.send_handshake()
            except Exception as e:
                self.log(f"Serial init error: {e}")
                continue

            buf = bytearray()
            esc = False
            while self.running:
                try:
                    data = self.ser.read(256)
                except Exception:
                    break

                for b in data:
                    if b == SLIP_END:
                        if buf:
                            pkt = bytes(buf)
                            if pkt == b"OK":
                                self.log("Lighthack acknowledged handshake (OK).")
                            else:
                                try:
                                    self.sock.sendto(pkt, self.target_addr)
                                    self.tx_count += 1
                                    self.update_counters()
                                    if self.verbose_var.get():
                                        self.log(f"Box -> Eos: {format_osc_packet(pkt)}")
                                except Exception as e:
                                    self.log(f"UDP send error: {e}")
                            buf.clear()
                        esc = False
                    elif esc:
                        if b == SLIP_ESC_END:
                            buf.append(SLIP_END)
                        elif b == SLIP_ESC_ESC:
                            buf.append(SLIP_ESC)
                        esc = False
                    elif b == SLIP_ESC:
                        esc = True
                    else:
                        buf.append(b)

                if self.ser is not None and not self.ser.is_open:
                    break

            if self.running:
                if self.ser:
                    try:
                        self.ser.close()
                    except Exception:
                        pass
                    self.ser = None

    def _udp_to_serial(self):
        while self.running:
            try:
                packet, _ = self.sock.recvfrom(4096)
                if self.ser and self.ser.is_open and not self.reconnecting:
                    self.ser.write(slip_encode(packet))
                    self.rx_count += 1
                    self.update_counters()
                    if self.verbose_var.get():
                        self.log(f"Eos -> Box: {format_osc_packet(packet)}")
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    self.log(f"UDP error: {e}")
                break

    def _keep_alive(self):
        ping_pkt = build_osc_ping()
        while self.running:
            time.sleep(2.0)
            if self.running and self.sock:
                try:
                    self.sock.sendto(ping_pkt, self.target_addr)
                except Exception:
                    pass

    def cleanup_sockets(self):
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def stop_bridge(self):
        self.running = False
        self.reconnecting = False
        self.cleanup_sockets()
        self.set_inputs_state("normal")
        self.toggle_btn.configure(text="Start Bridge")
        self.rehandshake_btn.configure(state="disabled")
        self._refresh_status_label()
        self.log("Bridge stopped.")

    def minimize_to_tray(self):
        if not HAS_TRAY:
            self.root.iconify()
            return
        self.root.withdraw()
        if self.tray_icon:
            return
        if os.path.exists(self.icon_path):
            tray_img = Image.open(self.icon_path).resize((64, 64), Image.LANCZOS)
        else:
            tray_img = Image.new("RGBA", (64, 64), "#0f172a")
        menu = pystray.Menu(
            pystray.MenuItem("Open Lighthack Bridge", self.restore_from_tray, default=True),
            pystray.MenuItem(
                "Start / Stop Bridge",
                lambda: self.root.after(0, self.toggle_bridge),
            ),
            pystray.MenuItem("Quit", lambda: self.root.after(0, self.on_close)),
        )
        self.tray_icon = pystray.Icon(
            APP_NAME, tray_img,
            f"ETC Lighthack Bridge v{APP_VERSION}", menu,
        )
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def restore_from_tray(self, _icon=None, _item=None):
        del _icon, _item

        def _show():
            if self.tray_icon:
                try:
                    self.tray_icon.stop()
                except Exception:
                    pass
                self.tray_icon = None
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()

        self.root.after(0, _show)

    def save_current_ip(self):
        ip = self.ip_var.get().strip()
        if not ip:
            return
        if ip not in self.saved_ips:
            self.saved_ips.insert(0, ip)
            self.ip_combo["values"] = self.saved_ips
            self.log(f"Saved console IP preset: {ip}")
        else:
            self.log(f"IP {ip} is already in presets.")
        self.save_config()


    def on_close(self):
        self.running = False
        self.reconnecting = False
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
            self.tray_icon = None
        self.cleanup_sockets()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = LighthackBridgeGUI(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()
