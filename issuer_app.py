"""GUI lokal penerbit lisensi Accounting Soft."""
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from issuer_service import (
    archive_activation, archive_recovery, copy_output, issue_activation,
    issue_recovery, list_licenses, load_private_key, read_json,
    safe_name, validate_activation, write_json,
)


def default_data_dir():
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "AccountingSoftLicenseIssuer"


class IssuerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Accounting Soft — Penerbit Lisensi")
        self.geometry("900x650")
        self.minsize(820, 580)
        self.private_key_path = tk.StringVar()
        self.archive_root = tk.StringVar(value=str(default_data_dir()))
        self._build()

    def _build(self):
        header = ttk.Frame(self, padding=12)
        header.pack(fill="x")
        ttk.Label(header, text="Penerbit Lisensi Accounting Soft", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(header, text="Aplikasi lokal. Private key tidak pernah disalin ke arsip pelanggan.").pack(anchor="w")

        settings = ttk.LabelFrame(self, text="Keamanan & Penyimpanan", padding=10)
        settings.pack(fill="x", padx=12, pady=(0, 10))
        self._path_row(settings, 0, "Private key PEM", self.private_key_path, self._choose_key)
        self._path_row(settings, 1, "Folder arsip", self.archive_root, self._choose_archive)

        tabs = ttk.Notebook(self)
        tabs.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.activation_tab = ttk.Frame(tabs, padding=14)
        self.recovery_tab = ttk.Frame(tabs, padding=14)
        self.history_tab = ttk.Frame(tabs, padding=14)
        tabs.add(self.activation_tab, text="Terbitkan Aktivasi")
        tabs.add(self.recovery_tab, text="Recovery Password")
        tabs.add(self.history_tab, text="Arsip Lisensi")
        self._build_activation()
        self._build_recovery()
        self._build_history()

    def _path_row(self, parent, row, label, variable, command):
        ttk.Label(parent, text=label, width=18).grid(row=row, column=0, sticky="w", pady=4)
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=6)
        ttk.Button(parent, text="Pilih…", command=command).grid(row=row, column=2)
        parent.columnconfigure(1, weight=1)

    def _choose_key(self):
        path = filedialog.askopenfilename(filetypes=[("PEM key", "*.pem"), ("Semua file", "*.*")])
        if path:
            self.private_key_path.set(path)

    def _choose_archive(self):
        path = filedialog.askdirectory(initialdir=self.archive_root.get())
        if path:
            self.archive_root.set(path)
            self.refresh_history()

    def _password(self):
        dialog = PasswordDialog(self)
        self.wait_window(dialog)
        if dialog.value is None:
            raise RuntimeError("Dibatalkan oleh pengguna.")
        return dialog.value

    def _load_key(self):
        if not self.private_key_path.get():
            raise ValueError("Pilih private key PEM terlebih dahulu.")
        return load_private_key(self.private_key_path.get(), self._password())

    def _build_activation(self):
        self.customer = tk.StringVar()
        self.device_id = tk.StringVar()
        self.edition = tk.StringVar(value="Standard")
        self.support_until = tk.StringVar()
        fields = [
            ("Nama pelanggan", self.customer), ("Device ID", self.device_id),
            ("Edisi", self.edition), ("Dukungan hingga (YYYY-MM-DD)", self.support_until),
        ]
        for row, (label, variable) in enumerate(fields):
            ttk.Label(self.activation_tab, text=label).grid(row=row, column=0, sticky="w", pady=7)
            ttk.Entry(self.activation_tab, textvariable=variable, width=55).grid(row=row, column=1, sticky="ew", padx=8)
        ttk.Button(self.activation_tab, text="Terbitkan File Aktivasi", command=self.create_activation).grid(
            row=len(fields), column=1, sticky="e", pady=16,
        )
        self.activation_tab.columnconfigure(1, weight=1)

    def create_activation(self):
        try:
            key = self._load_key()
            data = issue_activation(
                key, self.customer.get(), self.device_id.get(), self.edition.get(), self.support_until.get().strip() or None,
            )
            archive = archive_activation(data, self.archive_root.get())
            suggested = f"license-{safe_name(data['customer_name'])}.json"
            output = filedialog.asksaveasfilename(
                defaultextension=".json", initialfile=suggested, filetypes=[("JSON", "*.json")],
            )
            if output:
                copy_output(archive, output)
            self.refresh_history()
            messagebox.showinfo("Berhasil", f"Lisensi {data['license_id']} berhasil diterbitkan.\nArsip: {archive}")
        except RuntimeError:
            return
        except Exception as exc:
            messagebox.showerror("Gagal", str(exc))

    def _build_recovery(self):
        self.activation_input = tk.StringVar()
        self.valid_hours = tk.IntVar(value=24)
        ttk.Label(self.recovery_tab, text="File aktivasi dari pelanggan").grid(row=0, column=0, sticky="w", pady=7)
        ttk.Entry(self.recovery_tab, textvariable=self.activation_input).grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Button(self.recovery_tab, text="Pilih…", command=self._choose_activation).grid(row=0, column=2)
        ttk.Label(self.recovery_tab, text="Masa berlaku (jam)").grid(row=1, column=0, sticky="w", pady=7)
        ttk.Spinbox(self.recovery_tab, from_=1, to=168, textvariable=self.valid_hours, width=10).grid(row=1, column=1, sticky="w", padx=8)
        ttk.Label(
            self.recovery_tab,
            text=("File aktivasi diverifikasi dengan public key dari private key penerbit. "
                  "Aktivasi yang sama tidak ditimpa; setiap recovery memperoleh Reset ID baru."),
            wraplength=680,
        ).grid(row=2, column=0, columnspan=3, sticky="w", pady=14)
        ttk.Button(self.recovery_tab, text="Verifikasi & Buat Recovery", command=self.create_recovery).grid(
            row=3, column=1, sticky="e", pady=10,
        )
        self.recovery_tab.columnconfigure(1, weight=1)

    def _choose_activation(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if path:
            self.activation_input.set(path)

    def create_recovery(self):
        try:
            key = self._load_key()
            activation = validate_activation(read_json(self.activation_input.get()), key.public_key())
            archive_activation(activation, self.archive_root.get())
            recovery = issue_recovery(key, activation, self.valid_hours.get())
            archive = archive_recovery(recovery, self.archive_root.get())
            suggested = f"recovery-{safe_name(activation['customer_name'])}-{recovery['reset_id']}.json"
            output = filedialog.asksaveasfilename(
                defaultextension=".json", initialfile=suggested, filetypes=[("JSON", "*.json")],
            )
            if output:
                copy_output(archive, output)
            self.refresh_history()
            messagebox.showinfo(
                "Recovery berhasil",
                f"Target: {activation['license_id']}\nReset ID: {recovery['reset_id']}\nBerlaku sampai: {recovery['expires_at']}\n\nArsip: {archive}",
            )
        except RuntimeError:
            return
        except Exception as exc:
            messagebox.showerror("Gagal", str(exc))

    def _build_history(self):
        columns = ("license", "customer", "device", "issued", "recoveries")
        self.history = ttk.Treeview(self.history_tab, columns=columns, show="headings")
        headings = ("License ID", "Pelanggan", "Device ID", "Terbit", "Recovery")
        widths = (150, 210, 220, 90, 70)
        for column, heading, width in zip(columns, headings, widths):
            self.history.heading(column, text=heading)
            self.history.column(column, width=width, anchor="w")
        self.history.pack(fill="both", expand=True)
        ttk.Button(self.history_tab, text="Muat Ulang", command=self.refresh_history).pack(anchor="e", pady=8)
        self.refresh_history()

    def refresh_history(self):
        if not hasattr(self, "history"):
            return
        self.history.delete(*self.history.get_children())
        for row in list_licenses(self.archive_root.get()):
            self.history.insert("", "end", values=(
                row.get("license_id"), row.get("customer_name"), row.get("device_id"),
                row.get("issued_at"), row.get("recovery_count"),
            ))


class PasswordDialog(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Buka Private Key")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.value = None
        self.password = tk.StringVar()
        frame = ttk.Frame(self, padding=16)
        frame.pack()
        ttk.Label(frame, text="Password private key").grid(row=0, column=0, sticky="w")
        entry = ttk.Entry(frame, textvariable=self.password, show="•", width=34)
        entry.grid(row=1, column=0, columnspan=2, pady=8)
        ttk.Button(frame, text="Batal", command=self.destroy).grid(row=2, column=0, sticky="e", padx=4)
        ttk.Button(frame, text="Buka", command=self._submit).grid(row=2, column=1, sticky="w", padx=4)
        entry.bind("<Return>", lambda _event: self._submit())
        entry.focus_set()

    def _submit(self):
        self.value = self.password.get()
        self.destroy()


if __name__ == "__main__":
    app = IssuerApp()
    app.mainloop()
