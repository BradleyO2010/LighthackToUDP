import json
import os
import socket
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import serial
import serial.tools.list_ports
import ctypes
from PIL import Image, ImageTk


SLIP_END = 0xC0
SLIP_ESC = 0xDB
SLIP_ESC_END = 0xDC
SLIP_ESC_ESC = 0xDD

APP_NAME = "LighthackBridge"
PDF_FILENAME = "Lighthack_Bridge_Help.pdf"


def resource_path(relative_path: str) -> str:
    """Resolve asset paths for both dev scripts and PyInstaller bundles."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def get_config_path() -> str:
    appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
    cfg_dir = os.path.join(appdata, APP_NAME)
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, "config.json")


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


class LighthackBridgeGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
                # Give Windows its own taskbar identity instead of generic Tk/Python
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "ETCLabs.LighthackBridge.1.0"
            )
        except Exception:
            pass

        icon_path = resource_path("osc-bridge-256.ico")
        if os.path.exists(icon_path):
            try:
                self.root.iconbitmap(default=icon_path)
            except Exception:
                pass
            try:
                ico = Image.open(icon_path)
                self._tk_icons = [
                    ImageTk.PhotoImage(ico.resize((s, s), Image.LANCZOS))
                    for s in (16, 32, 48, 64)
                ]
                self.root.iconphoto(True, *self._tk_icons)
            except Exception:
                pass

        self.root.title("ETC Lighthack USB-to-UDP Bridge")
        self.root.geometry("560x480")
        self.root.resizable(False, False)

        self.running = False
        self.ser = None
        self.sock = None

        self.tx_count = 0
        self.rx_count = 0

        self.config = self.load_config()
        self._build_ui()
        self.refresh_ports()
        self.root.bind("<F1>", lambda _e: self.open_help_pdf())

    def load_config(self) -> dict:
        defaults = {
            "com_port": "",
            "element_ip": "10.101.90.101",
            "element_rx_port": "8000",
            "laptop_rx_port": "8001",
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
            "element_ip": self.ip_var.get().strip(),
            "element_rx_port": self.tx_port_var.get().strip(),
            "laptop_rx_port": self.rx_port_var.get().strip(),
        }
        try:
            with open(get_config_path(), "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        cfg = ttk.LabelFrame(self.root, text="Connection Settings", padding=10)
        cfg.pack(fill="x", **pad)

        ttk.Label(cfg, text="Lighthack COM Port:").grid(row=0, column=0, sticky="w", pady=4)
        self.port_var = tk.StringVar()
        self.port_combo = ttk.Combobox(cfg, textvariable=self.port_var, width=26, state="readonly")
        self.port_combo.grid(row=0, column=1, sticky="w", padx=6, pady=4)

        self.refresh_btn = ttk.Button(cfg, text="Refresh", command=self.refresh_ports, width=10)
        self.refresh_btn.grid(row=0, column=2, sticky="w", pady=4)

        ttk.Label(cfg, text="Element IP Address:").grid(row=1, column=0, sticky="w", pady=4)
        self.ip_var = tk.StringVar(value=self.config["element_ip"])
        self.ip_entry = ttk.Entry(cfg, textvariable=self.ip_var, width=29)
        self.ip_entry.grid(row=1, column=1, sticky="w", padx=6, pady=4)

        ttk.Label(cfg, text="Element OSC RX Port:").grid(row=2, column=0, sticky="w", pady=4)
        self.tx_port_var = tk.StringVar(value=self.config["element_rx_port"])
        self.tx_port_entry = ttk.Entry(cfg, textvariable=self.tx_port_var, width=12)
        self.tx_port_entry.grid(row=2, column=1, sticky="w", padx=6, pady=4)

        ttk.Label(cfg, text="Laptop OSC RX Port:").grid(row=3, column=0, sticky="w", pady=4)
        self.rx_port_var = tk.StringVar(value=self.config["laptop_rx_port"])
        self.rx_port_entry = ttk.Entry(cfg, textvariable=self.rx_port_var, width=12)
        self.rx_port_entry.grid(row=3, column=1, sticky="w", padx=6, pady=4)

        ctrl = ttk.Frame(self.root)
        ctrl.pack(fill="x", **pad)

        self.toggle_btn = ttk.Button(ctrl, text="Start Bridge", command=self.toggle_bridge, width=14)
        self.toggle_btn.pack(side="left")

        self.rehandshake_btn = ttk.Button(
            ctrl, text="Re-send Handshake", command=self.send_handshake, state="disabled", width=18
        )
        self.rehandshake_btn.pack(side="left", padx=6)

        self.help_btn = ttk.Button(ctrl, text="Help Guide (PDF)", command=self.open_help_pdf, width=16)
        self.help_btn.pack(side="left", padx=2)

        self.status_label = ttk.Label(ctrl, text="● Stopped", foreground="#b00020", font=("Segoe UI", 10, "bold"))
        self.status_label.pack(side="right")

        stats = ttk.Frame(self.root)
        stats.pack(fill="x", padx=10, pady=2)

        self.stats_label = ttk.Label(stats, text="Box → Element: 0   |   Element → Box: 0")
        self.stats_label.pack(side="left")

        self.verbose_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(stats, text="Log OSC packets (debug)", variable=self.verbose_var).pack(side="right")

        log_frame = ttk.LabelFrame(self.root, text="Activity Log", padding=6)
        log_frame.pack(fill="both", expand=True, **pad)

        self.log_box = scrolledtext.ScrolledText(log_frame, height=11, state="disabled", font=("Consolas", 9))
        self.log_box.pack(fill="both", expand=True)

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
        self.port_combo.configure(state="readonly" if state == "normal" else "disabled")
        self.refresh_btn.configure(state=state)
        self.ip_entry.configure(state=state)
        self.tx_port_entry.configure(state=state)
        self.rx_port_entry.configure(state=state)

    def toggle_bridge(self):
        if not self.running:
            self.start_bridge()
        else:
            self.stop_bridge()

    def start_bridge(self):
        selection = self.port_var.get()
        if not selection:
            self.log("ERROR: No COM port selected.")
            return

        com_port = selection.split(" - ")[0].strip()
        element_ip = self.ip_var.get().strip()
        try:
            element_rx_port = int(self.tx_port_var.get().strip())
            laptop_rx_port = int(self.rx_port_var.get().strip())
        except ValueError:
            self.log("ERROR: Ports must be valid numbers.")
            return

        self.save_config()
        self.tx_count = 0
        self.rx_count = 0
        self.update_counters()

        try:
            self.ser = serial.Serial(com_port, 115200, timeout=0.05)
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.settimeout(0.5)
            self.sock.bind(("0.0.0.0", laptop_rx_port))
        except Exception as e:
            self.log(f"Connection failed: {e}")
            self.cleanup_sockets()
            return

        self.running = True
        self.set_inputs_state("disabled")
        self.toggle_btn.configure(text="Stop Bridge")
        self.rehandshake_btn.configure(state="normal")
        self.status_label.configure(text="● Running", foreground="#1b7a2b")

        self.target_addr = (element_ip, element_rx_port)
        self.log(f"Opened {com_port} & UDP :{laptop_rx_port} -> {element_ip}:{element_rx_port}")
        self.log("Waiting 2s for Arduino bootloader...")

        threading.Thread(target=self._init_and_run_serial, daemon=True).start()
        threading.Thread(target=self._udp_to_serial, daemon=True).start()
        threading.Thread(target=self._keep_alive, daemon=True).start()

    def send_handshake(self):
        if not self.running or not self.ser:
            return
        try:
            self.ser.write(slip_encode(b"ETCOSC?"))
            self.sock.sendto(build_osc_ping(), self.target_addr)
            self.log("Sent ETCOSC? handshake to Lighthack + /eos/ping to Element.")
        except Exception as e:
            self.log(f"Handshake error: {e}")

    def _init_and_run_serial(self):
        time.sleep(2.0)
        if not self.running:
            return
        try:
            self.ser.reset_input_buffer()
            self.send_handshake()
        except Exception as e:
            self.log(f"Serial init error: {e}")
            self.root.after(0, self.stop_bridge)
            return

        buf = bytearray()
        esc = False
        while self.running:
            try:
                data = self.ser.read(256)
                for b in data:
                    if b == SLIP_END:
                        if buf:
                            pkt = bytes(buf)
                            if pkt == b"OK":
                                self.log("Lighthack acknowledged handshake (OK).")
                            else:
                                self.sock.sendto(pkt, self.target_addr)
                                self.tx_count += 1
                                self.update_counters()
                                if self.verbose_var.get():
                                    self.log(f"Box -> Eos: {pkt}")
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
            except Exception as e:
                if self.running:
                    self.log(f"Serial read error: {e}")
                    self.root.after(0, self.stop_bridge)
                break

    def _udp_to_serial(self):
        while self.running:
            try:
                packet, _ = self.sock.recvfrom(4096)
                if self.ser and self.ser.is_open:
                    self.ser.write(slip_encode(packet))
                    self.rx_count += 1
                    self.update_counters()
                    if self.verbose_var.get():
                        self.log(f"Eos -> Box: {packet}")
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
        self.cleanup_sockets()
        self.set_inputs_state("normal")
        self.toggle_btn.configure(text="Start Bridge")
        self.rehandshake_btn.configure(state="disabled")
        self.status_label.configure(text="● Stopped", foreground="#b00020")
        self.log("Bridge stopped.")

    def on_close(self):
        self.running = False
        self.cleanup_sockets()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = LighthackBridgeGUI(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()
