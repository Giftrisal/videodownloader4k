import os
import sys
import shutil
import zipfile
import threading
import subprocess
import winreg
import tkinter as tk
from tkinter import ttk, messagebox

# Default paths
LOCAL_PROGRAMS = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Programs")
DEFAULT_INSTALL_DIR = os.path.join(LOCAL_PROGRAMS, "Goinfi Video Downloader")

def get_bundle_zip():
    """Locate the bundled payload zip archive."""
    if hasattr(sys, '_MEIPASS'):
        p = os.path.join(sys._MEIPASS, 'payload.zip')
        if os.path.isfile(p):
            return p
    # Look in adjacent folders
    current_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(current_dir, 'payload.zip'),
        os.path.join(current_dir, 'Goinfi_Video_Downloader_v2.0_Windows.zip'),
        os.path.join(os.path.dirname(current_dir), 'website', 'Goinfi_Video_Downloader_v2.0_Windows.zip'),
        os.path.join(current_dir, '..', 'website', 'Goinfi_Video_Downloader_v2.0_Windows.zip'),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None

def create_windows_shortcut(target_exe, link_path, icon_path=None, work_dir=None):
    """Create a Windows .lnk shortcut using a temporary VBScript."""
    if not work_dir:
        work_dir = os.path.dirname(target_exe)
    if not icon_path:
        icon_path = target_exe

    vbs_content = (
        'Set oWS = WScript.CreateObject("WScript.Shell")\r\n'
        f'sLinkFile = "{link_path}"\r\n'
        'Set oLink = oWS.CreateShortcut(sLinkFile)\r\n'
        f'oLink.TargetPath = "{target_exe}"\r\n'
        f'oLink.WorkingDirectory = "{work_dir}"\r\n'
        f'oLink.IconLocation = "{icon_path},0"\r\n'
        'oLink.Save\r\n'
    )
    temp_vbs = os.path.join(os.environ.get("TEMP", os.path.expanduser("~")), "goinfi_lnk.vbs")
    try:
        with open(temp_vbs, "w", encoding="utf-8") as f:
            f.write(vbs_content)
        subprocess.run(["cscript", "//nologo", temp_vbs], capture_output=True, check=False)
    finally:
        if os.path.isfile(temp_vbs):
            try:
                os.remove(temp_vbs)
            except Exception:
                pass

def register_system_protocol(exe_path):
    """Register goinfi:// protocol in Windows Current User Registry."""
    try:
        key_path = r"Software\Classes\goinfi"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Goinfi Protocol")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
            with winreg.CreateKey(k, r"shell\open\command") as ck:
                winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, f'"{exe_path}" "%1"')
    except Exception:
        pass

def perform_install(target_dir, create_desktop, progress_callback, status_callback, finish_callback):
    try:
        zip_path = get_bundle_zip()
        if not zip_path:
            status_callback("Error: Installation payload not found!", error=True)
            return

        status_callback("Preparing installation folder...")
        os.makedirs(target_dir, exist_ok=True)

        with zipfile.ZipFile(zip_path, 'r') as z:
            members = z.infolist()
            total = len(members)
            prefix = ""
            # Check if all items share a root folder like Goinfi_Video_Downloader/
            first_parts = members[0].filename.split('/')
            if len(first_parts) > 1 and all(m.filename.startswith(first_parts[0] + '/') or m.filename == first_parts[0] for m in members):
                prefix = first_parts[0] + '/'

            for idx, member in enumerate(members):
                # Strip prefix if needed
                rel_path = member.filename
                if prefix and rel_path.startswith(prefix):
                    rel_path = rel_path[len(prefix):]
                if not rel_path:
                    continue

                dest_file = os.path.join(target_dir, rel_path.replace('/', os.sep))
                if member.is_dir():
                    os.makedirs(dest_file, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(dest_file), exist_ok=True)
                    with z.open(member) as src, open(dest_file, "wb") as dst:
                        shutil.copyfileobj(src, dst)

                if idx % 15 == 0 or idx == total - 1:
                    pct = int(((idx + 1) / total) * 85)
                    progress_callback(pct)
                    status_callback(f"Extracting: {os.path.basename(rel_path)} ({idx+1}/{total})")

        exe_path = os.path.join(target_dir, "Goinfi_Video_Downloader.exe")
        if not os.path.isfile(exe_path):
            # Check subfolder
            cand = os.path.join(target_dir, "Goinfi_Video_Downloader", "Goinfi_Video_Downloader.exe")
            if os.path.isfile(cand):
                exe_path = cand
                target_dir = os.path.dirname(cand)

        progress_callback(90)
        status_callback("Registering goinfi:// protocol...")
        register_system_protocol(exe_path)

        if create_desktop:
            progress_callback(95)
            status_callback("Creating Desktop shortcut...")
            desktop_dir = subprocess.run(
                ['powershell', '-NoProfile', '-Command', "[Environment]::GetFolderPath('Desktop')"],
                capture_output=True, text=True
            ).stdout.strip()
            if not desktop_dir or not os.path.isdir(desktop_dir):
                desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")
            desktop_lnk = os.path.join(desktop_dir, "Goinfi Video Downloader.lnk")
            create_windows_shortcut(exe_path, desktop_lnk)

        # Start menu shortcut
        appdata_roaming = os.environ.get("APPDATA", os.path.expanduser("~"))
        programs_menu = os.path.join(appdata_roaming, "Microsoft", "Windows", "Start Menu", "Programs")
        if os.path.isdir(programs_menu):
            start_lnk = os.path.join(programs_menu, "Goinfi Video Downloader.lnk")
            create_windows_shortcut(exe_path, start_lnk)

        progress_callback(100)
        status_callback("✅ Installation completed successfully!")
        finish_callback(exe_path)

    except Exception as e:
        status_callback(f"Installation failed: {str(e)}", error=True)

class SetupWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Goinfi Video Downloader Setup")
        self.geometry("540x480")
        self.resizable(False, False)
        self.configure(bg="#0c0e17")

        # Center on screen
        self.eval('tk::PlaceWindow . center')

        self.installed_exe = None

        self.create_widgets()

    def create_widgets(self):
        # Header banner frame
        header_frame = tk.Frame(self, bg="#131726", padx=24, pady=20)
        header_frame.pack(fill="x")

        title_lbl = tk.Label(
            header_frame,
            text="⚡ Goinfi Video Downloader",
            font=("Segoe UI", 18, "bold"),
            fg="#60a5fa",
            bg="#131726"
        )
        title_lbl.pack(anchor="w")

        subtitle_lbl = tk.Label(
            header_frame,
            text="Version 2.0 Pro • 64-bit Windows Setup (Built-in 4K & FFmpeg)",
            font=("Segoe UI", 10),
            fg="#94a3b8",
            bg="#131726"
        )
        subtitle_lbl.pack(anchor="w", pady=(2, 0))

        # Main content
        content_frame = tk.Frame(self, bg="#0c0e17", padx=24, pady=16)
        content_frame.pack(fill="both", expand=True)

        features_title = tk.Label(
            content_frame,
            text="Included in Version 2.0 Pro:",
            font=("Segoe UI", 11, "bold"),
            fg="#f8fafc",
            bg="#0c0e17"
        )
        features_title.pack(anchor="w", pady=(0, 8))

        features = [
            "⚡ Multi-Threaded 4K & Full HD Video Downloader",
            "🎬 Lossless FFmpeg Audio-Video Merging Engine (No Muted Videos)",
            "📦 Bulk Video & YouTube Playlist Batch Grabber",
            "🎵 TikTok (No Watermark) & Instagram Reels Downloader",
            "📋 IDM-Style Background Clipboard URL Detection"
        ]

        for feat in features:
            f_lbl = tk.Label(
                content_frame,
                text=feat,
                font=("Segoe UI", 9),
                fg="#cbd5e1",
                bg="#0c0e17"
            )
            f_lbl.pack(anchor="w", pady=2)

        # Separator line
        sep = tk.Frame(content_frame, bg="#1e293b", height=1)
        sep.pack(fill="x", pady=14)

        # Destination preview
        dest_lbl = tk.Label(
            content_frame,
            text=f"Install location:\n{DEFAULT_INSTALL_DIR}",
            font=("Segoe UI", 8),
            fg="#64748b",
            bg="#0c0e17",
            justify="left"
        )
        dest_lbl.pack(anchor="w")

        # Desktop checkbox
        self.desktop_var = tk.BooleanVar(value=True)
        self.chk_desktop = tk.Checkbutton(
            content_frame,
            text="Create Desktop Shortcut",
            variable=self.desktop_var,
            font=("Segoe UI", 9),
            fg="#e2e8f0",
            bg="#0c0e17",
            selectcolor="#1e293b",
            activebackground="#0c0e17",
            activeforeground="#38bdf8"
        )
        self.chk_desktop.pack(anchor="w", pady=(8, 12))

        # Progress bar
        style = ttk.Style()
        style.theme_use('default')
        style.configure("Goinfi.Horizontal.TProgressbar",
            troughcolor='#1e293b',
            background='#3b82f6',
            thickness=10,
            borderwidth=0
        )
        self.progress = ttk.Progressbar(
            content_frame,
            style="Goinfi.Horizontal.TProgressbar",
            orient="horizontal",
            mode="determinate",
            maximum=100
        )
        self.progress.pack(fill="x", pady=(0, 6))

        # Status text
        self.status_lbl = tk.Label(
            content_frame,
            text="Click 'Install Now' to begin installation.",
            font=("Segoe UI", 9),
            fg="#94a3b8",
            bg="#0c0e17"
        )
        self.status_lbl.pack(anchor="w")

        # Action buttons
        btn_frame = tk.Frame(self, bg="#131726", padx=24, pady=14)
        btn_frame.pack(fill="x", side="bottom")

        self.btn_cancel = tk.Button(
            btn_frame,
            text="Cancel",
            command=self.destroy,
            font=("Segoe UI", 10),
            fg="#cbd5e1",
            bg="#1e293b",
            activebackground="#334155",
            activeforeground="#ffffff",
            relief="flat",
            padx=16,
            pady=6,
            cursor="hand2"
        )
        self.btn_cancel.pack(side="right", padx=(8, 0))

        self.btn_install = tk.Button(
            btn_frame,
            text="Install Now ⚡",
            command=self.start_installation,
            font=("Segoe UI", 10, "bold"),
            fg="#ffffff",
            bg="#4f46e5",
            activebackground="#4338ca",
            activeforeground="#ffffff",
            relief="flat",
            padx=20,
            pady=6,
            cursor="hand2"
        )
        self.btn_install.pack(side="right")

    def start_installation(self):
        self.btn_install.config(state="disabled", text="Installing...")
        self.chk_desktop.config(state="disabled")
        self.btn_cancel.config(state="disabled")

        t = threading.Thread(
            target=perform_install,
            args=(
                DEFAULT_INSTALL_DIR,
                self.desktop_var.get(),
                self.update_progress,
                self.update_status,
                self.on_finished
            ),
            daemon=True
        )
        t.start()

    def update_progress(self, val):
        self.after(0, lambda: self.progress.configure(value=val))

    def update_status(self, text, error=False):
        def _update():
            self.status_lbl.configure(
                text=text,
                fg="#ef4444" if error else "#38bdf8"
            )
            if error:
                self.btn_install.config(state="normal", text="Retry")
                self.btn_cancel.config(state="normal")
        self.after(0, _update)

    def on_finished(self, exe_path):
        self.installed_exe = exe_path
        def _done():
            self.btn_install.config(
                state="normal",
                text="🚀 Launch Goinfi Downloader",
                bg="#10b981",
                activebackground="#059669",
                command=self.launch_app
            )
            self.btn_cancel.config(text="Close", state="normal")
        self.after(0, _done)

    def launch_app(self):
        if self.installed_exe and os.path.isfile(self.installed_exe):
            try:
                subprocess.Popen([self.installed_exe], cwd=os.path.dirname(self.installed_exe))
            except Exception:
                pass
        self.destroy()

def main():
    # Handle silent install flag
    if "/S" in sys.argv or "/silent" in sys.argv or "--silent" in sys.argv:
        def noop(*args, **kwargs): pass
        perform_install(DEFAULT_INSTALL_DIR, True, noop, noop, noop)
        sys.exit(0)

    app = SetupWindow()
    app.mainloop()

if __name__ == "__main__":
    main()
