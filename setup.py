"""
Windows Installer for ibro-scroller
===================================
Installs Python dependencies (mediapipe, opencv-python, Pillow),
downloads the MediaPipe face_landmarker.task model, and creates
a Desktop shortcut for ibro-scroller.
"""

import os
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import scrolledtext
import urllib.request

INSTALL_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "ibro-scroller")
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)


def resource_path(filename):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, filename)


def find_system_python():
    for cmd in (["python", "--version"], ["py", "-3", "--version"]):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, creationflags=0x08000000)
            if res.returncode == 0:
                return cmd[:-1]
        except OSError:
            pass
    return None


class SetupApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("ibro-scroller Setup")
        self.root.geometry("520x380")
        self.root.configure(bg="#121216")
        self.root.resizable(False, False)

        tk.Label(
            self.root,
            text="ibro-scroller Setup",
            fg="#f4f4f5",
            bg="#121216",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", padx=16, pady=(14, 2))

        tk.Label(
            self.root,
            text=f"Install location: {INSTALL_DIR}",
            fg="#a1a1aa",
            bg="#121216",
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=16, pady=(0, 10))

        self.log_box = scrolledtext.ScrolledText(
            self.root,
            bg="#18181b",
            fg="#d4d4d8",
            font=("Consolas", 9),
            height=14,
            bd=0,
            state="disabled",
        )
        self.log_box.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        btn_row = tk.Frame(self.root, bg="#121216")
        btn_row.pack(fill="x", padx=16, pady=(0, 14))

        self.install_btn = tk.Button(
            btn_row,
            text="Install Dependencies & Setup",
            command=self.start_install,
            bg="#4ade80",
            fg="#052e16",
            activebackground="#22c55e",
            font=("Segoe UI", 10, "bold"),
            bd=0,
            padx=14,
            pady=6,
            cursor="hand2",
        )
        self.install_btn.pack(side="left")

        self.launch_btn = tk.Button(
            btn_row,
            text="Launch ibro-scroller",
            command=self.launch_app,
            bg="#3b82f6",
            fg="#eff6ff",
            activebackground="#2563eb",
            font=("Segoe UI", 10, "bold"),
            bd=0,
            padx=14,
            pady=6,
            state="disabled",
            cursor="hand2",
        )
        self.launch_btn.pack(side="right")

    def log(self, text):
        def _append():
            self.log_box.config(state="normal")
            self.log_box.insert("end", text + "\n")
            self.log_box.see("end")
            self.log_box.config(state="disabled")

        self.root.after(0, _append)

    def run_cmd(self, cmd, cwd=None):
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=0x08000000,
        )
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                self.log(line)
        proc.wait()
        return proc.returncode

    def start_install(self):
        self.install_btn.config(state="disabled")
        threading.Thread(target=self._install_worker, daemon=True).start()

    def _install_worker(self):
        try:
            os.makedirs(INSTALL_DIR, exist_ok=True)
            self.log(f"Preparing {INSTALL_DIR}...")

            for fname in ("eyebrow_scroller.py", "requirements.txt"):
                src = resource_path(fname)
                dst = os.path.join(INSTALL_DIR, fname)
                if os.path.exists(src):
                    shutil.copy2(src, dst)
                    self.log(f"Copied {fname}")

            py_cmd = find_system_python()
            if not py_cmd:
                self.log("Python not found. Installing Python 3.12 via winget...")
                rc = self.run_cmd([
                    "winget", "install", "-e", "--id", "Python.Python.3.12",
                    "--accept-package-agreements", "--accept-source-agreements",
                ])
                if rc != 0:
                    self.log("ERROR: Could not install Python automatically. Install Python 3.10+ from python.org and re-run setup.exe.")
                    self.root.after(0, lambda: self.install_btn.config(state="normal"))
                    return
                py_cmd = find_system_python() or ["py", "-3"]

            venv_dir = os.path.join(INSTALL_DIR, ".venv")
            venv_python = os.path.join(venv_dir, "Scripts", "python.exe")
            venv_pythonw = os.path.join(venv_dir, "Scripts", "pythonw.exe")

            if not os.path.exists(venv_python):
                self.log("Creating virtual environment...")
                if self.run_cmd(py_cmd + ["-m", "venv", venv_dir]) != 0:
                    self.log("ERROR: Failed to create virtual environment.")
                    self.root.after(0, lambda: self.install_btn.config(state="normal"))
                    return

            self.log("Installing mediapipe, opencv-python, and Pillow...")
            req_path = os.path.join(INSTALL_DIR, "requirements.txt")
            if self.run_cmd([venv_python, "-m", "pip", "install", "--upgrade", "pip"]) != 0:
                self.log("Warning: pip upgrade returned non-zero, continuing...")

            if self.run_cmd([venv_python, "-m", "pip", "install", "-r", req_path]) != 0:
                self.log("ERROR: Failed to install dependencies.")
                self.root.after(0, lambda: self.install_btn.config(state="normal"))
                return

            model_dst = os.path.join(INSTALL_DIR, "face_landmarker.task")
            if not os.path.exists(model_dst):
                self.log("Downloading MediaPipe face_landmarker.task model...")
                urllib.request.urlretrieve(MODEL_URL, model_dst)
                self.log("Model downloaded.")

            bat_path = os.path.join(INSTALL_DIR, "ibro-scroller.bat")
            with open(bat_path, "w", encoding="utf-8") as f:
                f.write(f'@echo off\nstart "" "{venv_pythonw}" "{os.path.join(INSTALL_DIR, "eyebrow_scroller.py")}"\n')

            ps_script = (
                f'$desktop = [Environment]::GetFolderPath("Desktop"); '
                f'$lnk = Join-Path $desktop "ibro-scroller.lnk"; '
                f'$ws = New-Object -ComObject WScript.Shell; '
                f'$s = $ws.CreateShortcut($lnk); '
                f'$s.TargetPath = "{venv_pythonw}"; '
                f'$s.Arguments = \'"{os.path.join(INSTALL_DIR, "eyebrow_scroller.py")}"\'; '
                f'$s.WorkingDirectory = "{INSTALL_DIR}"; '
                f'$s.Save()'
            )
            if self.run_cmd(["powershell", "-NoProfile", "-Command", ps_script]) == 0:
                self.log("\nSetup complete! Desktop shortcut created.")
            else:
                self.log("\nSetup complete! (Could not create Desktop shortcut automatically.)")
            self.root.after(0, lambda: self.launch_btn.config(state="normal"))
        except Exception as exc:
            self.log(f"ERROR: {exc}")
            self.root.after(0, lambda: self.install_btn.config(state="normal"))

    def launch_app(self):
        venv_pythonw = os.path.join(INSTALL_DIR, ".venv", "Scripts", "pythonw.exe")
        script_path = os.path.join(INSTALL_DIR, "eyebrow_scroller.py")
        subprocess.Popen([venv_pythonw, script_path], cwd=INSTALL_DIR)
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    SetupApp().run()
