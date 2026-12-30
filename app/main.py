import os
import sys

# Ensure current working directory is safe (never C:\Windows\System32)
SAFE_APP_DIR = os.path.join(os.path.expanduser("~"), "AppData", "Local", "GoinfiDownloader")
os.makedirs(SAFE_APP_DIR, exist_ok=True)
try:
    os.chdir(SAFE_APP_DIR)
except Exception:
    pass

SAFE_TEMP_DIR = os.path.join(SAFE_APP_DIR, "temp")
os.makedirs(SAFE_TEMP_DIR, exist_ok=True)
os.environ["TEMP"] = SAFE_TEMP_DIR
os.environ["TMP"] = SAFE_TEMP_DIR
os.environ["TMPDIR"] = SAFE_TEMP_DIR

import io
import time
import subprocess
import threading
import urllib.request
import urllib.parse
try:
    import winreg
except ImportError:
    winreg = None
from PIL import Image

import customtkinter as ctk
from tkinter import filedialog, messagebox

from downloader_engine import VideoEngine
from clipboard_monitor import ClipboardMonitor

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

DEFAULT_DOWNLOAD_DIR = os.path.join(os.path.expanduser("~"), "Downloads", "Goinfi_Downloads")
os.makedirs(DEFAULT_DOWNLOAD_DIR, exist_ok=True)

def register_protocol():
    if not winreg:
        return
    try:
        exe_path = sys.executable if getattr(sys, 'frozen', False) else os.path.abspath(sys.argv[0])
        if not exe_path.endswith('.exe'):
            return
        key_path = r"Software\Classes\goinfi"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Goinfi Protocol")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
            with winreg.CreateKey(k, r"shell\open\command") as ck:
                winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, f'"{exe_path}" "%1"')
    except Exception:
        pass

def get_protocol_startup_url():
    if len(sys.argv) > 1:
        raw_arg = sys.argv[1].strip()
        if raw_arg.startswith("goinfi://"):
            try:
                parsed = urllib.parse.urlparse(raw_arg)
                qs = urllib.parse.parse_qs(parsed.query)
                if 'url' in qs and qs['url']:
                    return qs['url'][0]
            except Exception:
                pass
    return None

class GoinfiVideoDownloader(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Goinfi Video Downloader - Universal 4K & Reels Grabber")
        self.geometry("980x700")
        self.minsize(860, 620)

        # Set Window Icon if exists
        icon_path = os.path.join(os.path.dirname(__file__), "assets", "app.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        self.engine = VideoEngine()
        self.active_video_info = None
        self.download_history = []
        self.download_dir = DEFAULT_DOWNLOAD_DIR

        # Bulk Download State
        self.bulk_items = []
        self.bulk_widgets = []
        self.bulk_in_progress = False
        self.bulk_completed_count = 0
        self.bulk_failed_count = 0

        # Initialize GUI Layout
        self.create_header()
        self.create_url_bar()
        self.create_main_tabs()

        # Start Clipboard Monitor (IDM Style)
        self.clipboard_monitor = ClipboardMonitor(self.on_clipboard_detected)
        self.clipboard_monitor.start()

        # Register custom protocol and check startup URL
        register_protocol()
        startup_url = get_protocol_startup_url()
        if startup_url:
            self.after(500, lambda: self.auto_load_startup_url(startup_url))

    def auto_load_startup_url(self, url):
        try:
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, url)
            self.analyze_video()
        except Exception:
            pass

    def create_header(self):
        header_frame = ctk.CTkFrame(self, fg_color="#0F172A", corner_radius=0, height=75)
        header_frame.pack(fill="x", padx=0, pady=0)
        header_frame.pack_propagate(False)

        # Brand Badge & Title
        title_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_box.pack(side="left", padx=25, pady=12)

        logo_label = ctk.CTkLabel(
            title_box, 
            text="⚡ GOINFI", 
            font=ctk.CTkFont(size=20, weight="bold"),
            text_color="#38BDF8"
        )
        logo_label.pack(side="left")

        app_label = ctk.CTkLabel(
            title_box, 
            text="VIDEO DOWNLOADER", 
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#F8FAFC"
        )
        app_label.pack(side="left", padx=(8, 12))

        pro_badge = ctk.CTkLabel(
            title_box,
            text="PRO v1.0",
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color="#1E293B",
            text_color="#38BDF8",
            corner_radius=6,
            padx=8,
            pady=2
        )
        pro_badge.pack(side="left")

        # Right Header Badges
        right_box = ctk.CTkFrame(header_frame, fg_color="transparent")
        right_box.pack(side="right", padx=25, pady=16)

        self.auto_badge = ctk.CTkLabel(
            right_box,
            text="● IDM Auto-Detect: ACTIVE",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#10B981"
        )
        self.auto_badge.pack(side="right")

    def create_url_bar(self):
        input_container = ctk.CTkFrame(self, fg_color="#1E293B", corner_radius=12)
        input_container.pack(fill="x", padx=25, pady=(18, 10))

        # URL Input
        self.url_entry = ctk.CTkEntry(
            input_container,
            placeholder_text="Paste YouTube, TikTok, Instagram Reels, or Facebook video URL here...",
            height=46,
            font=ctk.CTkFont(size=13),
            fg_color="#0F172A",
            border_color="#334155",
            border_width=1,
            corner_radius=8
        )
        self.url_entry.pack(side="left", fill="x", expand=True, padx=(12, 8), pady=10)

        # Paste Button
        paste_btn = ctk.CTkButton(
            input_container,
            text="📋 Paste",
            width=85,
            height=44,
            fg_color="#334155",
            hover_color="#475569",
            font=ctk.CTkFont(size=12, weight="bold"),
            corner_radius=8,
            command=self.paste_from_clipboard
        )
        paste_btn.pack(side="left", padx=(0, 8), pady=10)

        # Analyze / Fetch Button
        self.analyze_btn = ctk.CTkButton(
            input_container,
            text="🔍 Fetch Video",
            width=120,
            height=44,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            font=ctk.CTkFont(size=13, weight="bold"),
            corner_radius=8,
            command=self.analyze_video
        )
        self.analyze_btn.pack(side="left", padx=(0, 12), pady=10)

        # Notification banner for clipboard detection
        self.notify_bar = ctk.CTkButton(
            self,
            text="⚡ Copied link detected in clipboard! Click to analyze automatically.",
            fg_color="#065F46",
            hover_color="#047857",
            font=ctk.CTkFont(size=12, weight="bold"),
            height=30,
            corner_radius=6,
            command=self.load_detected_clipboard
        )
        # Hidden by default

    def create_main_tabs(self):
        self.tabview = ctk.CTkTabview(self, fg_color="#0F172A", segmented_button_selected_color="#2563EB")
        self.tabview.pack(fill="both", expand=True, padx=25, pady=(5, 18))

        self.tab_downloader = self.tabview.add("⚡ Downloader")
        self.tab_bulk = self.tabview.add("📦 Bulk Downloader")
        self.tab_history = self.tabview.add("📂 Download History")
        self.tab_settings = self.tabview.add("⚙️ Settings & Legal")

        self.setup_downloader_tab()
        self.setup_bulk_tab()
        self.setup_history_tab()
        self.setup_settings_tab()

    def setup_downloader_tab(self):
        # Initial Placeholder Frame
        self.placeholder_frame = ctk.CTkFrame(self.tab_downloader, fg_color="transparent")
        self.placeholder_frame.pack(fill="both", expand=True, padx=20, pady=20)

        intro_icon = ctk.CTkLabel(self.placeholder_frame, text="🎬", font=ctk.CTkFont(size=48))
        intro_icon.pack(pady=(30, 10))

        intro_title = ctk.CTkLabel(
            self.placeholder_frame, 
            text="Ready to Download Any Video in Full HD & 4K", 
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color="#F8FAFC"
        )
        intro_title.pack(pady=(0, 5))

        intro_sub = ctk.CTkLabel(
            self.placeholder_frame, 
            text="Paste any video link above, or simply copy a URL to your clipboard.\nGoinfi Downloader will automatically detect, remove TikTok watermarks, and extract high-bitrate audio.", 
            font=ctk.CTkFont(size=13),
            text_color="#94A3B8",
            justify="center"
        )
        intro_sub.pack(pady=(0, 25))

        # Supported platforms pills
        pills_frame = ctk.CTkFrame(self.placeholder_frame, fg_color="transparent")
        pills_frame.pack(pady=10)

        platforms = [
            ("YouTube 4K & Shorts", "#EF4444"),
            ("TikTok (No Watermark)", "#06B6D4"),
            ("Instagram Reels & Stories", "#EC4899"),
            ("Facebook HD Video", "#3B82F6"),
            ("MP3 High Quality Audio", "#10B981")
        ]
        for name, color in platforms:
            pill = ctk.CTkLabel(
                pills_frame,
                text=name,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="#1E293B",
                text_color=color,
                corner_radius=8,
                padx=12,
                pady=6
            )
            pill.pack(side="left", padx=6)

        # Video Preview & Download Area (Hidden initially)
        self.content_frame = ctk.CTkFrame(self.tab_downloader, fg_color="transparent")

        # Top Video Details Card
        self.card_details = ctk.CTkFrame(self.content_frame, fg_color="#1E293B", corner_radius=12)
        self.card_details.pack(fill="x", padx=10, pady=(10, 12))

        self.thumb_label = ctk.CTkLabel(self.card_details, text="[Thumbnail]", width=160, height=100, fg_color="#0F172A", corner_radius=8)
        self.thumb_label.pack(side="left", padx=12, pady=12)

        meta_box = ctk.CTkFrame(self.card_details, fg_color="transparent")
        meta_box.pack(side="left", fill="both", expand=True, padx=10, pady=12)

        self.lbl_title = ctk.CTkLabel(meta_box, text="Video Title Here", font=ctk.CTkFont(size=14, weight="bold"), anchor="w", justify="left")
        self.lbl_title.pack(fill="x", pady=(2, 4))

        self.lbl_uploader = ctk.CTkLabel(meta_box, text="Channel / Creator", font=ctk.CTkFont(size=12), text_color="#94A3B8", anchor="w")
        self.lbl_uploader.pack(fill="x", pady=(0, 6))

        tags_box = ctk.CTkFrame(meta_box, fg_color="transparent")
        tags_box.pack(fill="x")

        self.lbl_platform = ctk.CTkLabel(tags_box, text="Platform", font=ctk.CTkFont(size=11, weight="bold"), fg_color="#334155", text_color="#38BDF8", corner_radius=6, padx=8, pady=2)
        self.lbl_platform.pack(side="left", padx=(0, 8))

        self.lbl_duration = ctk.CTkLabel(tags_box, text="Duration: 00:00", font=ctk.CTkFont(size=11, weight="bold"), fg_color="#334155", text_color="#E2E8F0", corner_radius=6, padx=8, pady=2)
        self.lbl_duration.pack(side="left")

        # Options Box (Quality & Output Path)
        self.card_options = ctk.CTkFrame(self.content_frame, fg_color="#1E293B", corner_radius=12)
        self.card_options.pack(fill="x", padx=10, pady=(0, 12))

        opt_grid = ctk.CTkFrame(self.card_options, fg_color="transparent")
        opt_grid.pack(fill="x", padx=16, pady=14)

        lbl_q = ctk.CTkLabel(opt_grid, text="Select Quality:", font=ctk.CTkFont(size=12, weight="bold"))
        lbl_q.grid(row=0, column=0, sticky="w", padx=(0, 10), pady=4)

        self.quality_dropdown = ctk.CTkOptionMenu(
            opt_grid,
            values=["Best Quality (4K / Full HD)", "1080p Full HD", "720p HD", "480p SD", "Audio Only (MP3 320kbps)"],
            width=260,
            height=34,
            fg_color="#0F172A",
            button_color="#2563EB",
            button_hover_color="#1D4ED8"
        )
        self.quality_dropdown.grid(row=0, column=1, sticky="w", pady=4)

        lbl_f = ctk.CTkLabel(opt_grid, text="Save Folder:", font=ctk.CTkFont(size=12, weight="bold"))
        lbl_f.grid(row=1, column=0, sticky="w", padx=(0, 10), pady=4)

        path_box = ctk.CTkFrame(opt_grid, fg_color="transparent")
        path_box.grid(row=1, column=1, sticky="w", pady=4)

        self.path_entry = ctk.CTkEntry(path_box, width=320, height=34, fg_color="#0F172A", border_color="#334155")
        self.path_entry.insert(0, self.download_dir)
        self.path_entry.pack(side="left", padx=(0, 6))

        browse_btn = ctk.CTkButton(path_box, text="Browse", width=70, height=34, fg_color="#334155", hover_color="#475569", command=self.browse_folder)
        browse_btn.pack(side="left")

        # Action & Progress Card
        self.card_action = ctk.CTkFrame(self.content_frame, fg_color="#1E293B", corner_radius=12)
        self.card_action.pack(fill="x", padx=10, pady=(0, 10))

        self.download_btn = ctk.CTkButton(
            self.card_action,
            text="⬇️ START DOWNLOAD NOW",
            height=46,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#10B981",
            hover_color="#059669",
            corner_radius=8,
            command=self.start_download_action
        )
        self.download_btn.pack(fill="x", padx=16, pady=(16, 12))

        self.prog_bar = ctk.CTkProgressBar(self.card_action, height=12, corner_radius=6, progress_color="#10B981")
        self.prog_bar.set(0)
        self.prog_bar.pack(fill="x", padx=16, pady=(0, 8))

        stats_line = ctk.CTkFrame(self.card_action, fg_color="transparent")
        stats_line.pack(fill="x", padx=16, pady=(0, 12))

        self.lbl_status = ctk.CTkLabel(stats_line, text="Ready", font=ctk.CTkFont(size=12), text_color="#94A3B8")
        self.lbl_status.pack(side="left")

        self.lbl_speed = ctk.CTkLabel(stats_line, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color="#38BDF8")
        self.lbl_speed.pack(side="right")

        self.lbl_eta = ctk.CTkLabel(stats_line, text="", font=ctk.CTkFont(size=12), text_color="#E2E8F0")
        self.lbl_eta.pack(side="right", padx=(0, 15))

        # Completion buttons row
        self.complete_box = ctk.CTkFrame(self.card_action, fg_color="transparent")
        self.btn_open_file = ctk.CTkButton(self.complete_box, text="▶️ Play Video", fg_color="#2563EB", hover_color="#1D4ED8", width=120, height=36, command=self.play_last_download)
        self.btn_open_file.pack(side="left", padx=(0, 10))

        self.btn_open_folder = ctk.CTkButton(self.complete_box, text="📂 Open Folder", fg_color="#334155", hover_color="#475569", width=120, height=36, command=self.open_download_folder)
        self.btn_open_folder.pack(side="left")
        # Hidden initially
        self.last_downloaded_path = None

    def setup_bulk_tab(self):
        container = ctk.CTkScrollableFrame(self.tab_bulk, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=10, pady=10)

        # 1. Top Input Card
        input_card = ctk.CTkFrame(container, fg_color="#1E293B", corner_radius=12)
        input_card.pack(fill="x", pady=(0, 12), padx=5)

        title_line = ctk.CTkFrame(input_card, fg_color="transparent")
        title_line.pack(fill="x", padx=16, pady=(12, 4))

        ctk.CTkLabel(
            title_line, 
            text="📦 Bulk Video & Playlist Queue", 
            font=ctk.CTkFont(size=15, weight="bold"), 
            text_color="#38BDF8"
        ).pack(side="left")

        ctk.CTkLabel(
            title_line,
            text="Supports multiple URLs (one per line) & YouTube Playlists",
            font=ctk.CTkFont(size=11),
            text_color="#94A3B8"
        ).pack(side="right")

        # Multi-line Textbox
        self.bulk_textbox = ctk.CTkTextbox(
            input_card,
            height=110,
            font=ctk.CTkFont(size=12),
            fg_color="#0F172A",
            border_color="#334155",
            border_width=1,
            corner_radius=8
        )
        self.bulk_textbox.pack(fill="x", padx=16, pady=(4, 8))
        self.bulk_textbox.insert("1.0", "# Paste video links (one URL per line) or a YouTube playlist link here:\n")

        # Buttons Row below Textbox
        btn_row = ctk.CTkFrame(input_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkButton(
            btn_row,
            text="📋 Paste Clipboard",
            width=130,
            height=32,
            fg_color="#334155",
            hover_color="#475569",
            font=ctk.CTkFont(size=12),
            command=self.bulk_paste_clipboard
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="📂 Import .TXT File",
            width=130,
            height=32,
            fg_color="#334155",
            hover_color="#475569",
            font=ctk.CTkFont(size=12),
            command=self.bulk_import_txt
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="🧹 Clear",
            width=80,
            height=32,
            fg_color="#334155",
            hover_color="#475569",
            font=ctk.CTkFont(size=12),
            command=self.bulk_clear_all
        ).pack(side="left", padx=(0, 8))

        self.btn_parse_bulk = ctk.CTkButton(
            btn_row,
            text="⚡ Parse & Load Queue",
            width=160,
            height=32,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self.bulk_parse_and_load
        )
        self.btn_parse_bulk.pack(side="right")

        # 2. Options & Controls Card
        options_card = ctk.CTkFrame(container, fg_color="#1E293B", corner_radius=12)
        options_card.pack(fill="x", pady=(0, 12), padx=5)

        opt_grid = ctk.CTkFrame(options_card, fg_color="transparent")
        opt_grid.pack(fill="x", padx=16, pady=12)

        ctk.CTkLabel(opt_grid, text="Format:", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)

        self.bulk_quality_dropdown = ctk.CTkOptionMenu(
            opt_grid,
            values=["Best Quality (4K / Full HD)", "1080p Full HD", "720p HD", "480p SD", "Audio Only (MP3 320kbps)"],
            width=230,
            height=32,
            fg_color="#0F172A",
            button_color="#2563EB",
            button_hover_color="#1D4ED8"
        )
        self.bulk_quality_dropdown.set("1080p Full HD")
        self.bulk_quality_dropdown.grid(row=0, column=1, sticky="w", pady=4, padx=(0, 20))

        ctk.CTkLabel(opt_grid, text="Save To:", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=2, sticky="w", padx=(0, 8), pady=4)

        bpath_box = ctk.CTkFrame(opt_grid, fg_color="transparent")
        bpath_box.grid(row=0, column=3, sticky="w", pady=4)

        self.bulk_path_entry = ctk.CTkEntry(bpath_box, width=280, height=32, fg_color="#0F172A", border_color="#334155")
        self.bulk_path_entry.insert(0, self.download_dir)
        self.bulk_path_entry.pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            bpath_box, 
            text="Browse", 
            width=65, 
            height=32, 
            fg_color="#334155", 
            hover_color="#475569", 
            command=self.bulk_browse_folder
        ).pack(side="left")

        # Progress & Action Line
        action_line = ctk.CTkFrame(options_card, fg_color="transparent")
        action_line.pack(fill="x", padx=16, pady=(0, 10))

        self.btn_start_bulk = ctk.CTkButton(
            action_line,
            text="🚀 START BULK DOWNLOAD",
            height=40,
            width=220,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#10B981",
            hover_color="#059669",
            corner_radius=8,
            command=self.start_bulk_download_action
        )
        self.btn_start_bulk.pack(side="left", padx=(0, 10))

        self.btn_stop_bulk = ctk.CTkButton(
            action_line,
            text="⏹ Cancel / Stop",
            height=40,
            width=130,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#DC2626",
            hover_color="#B91C1C",
            corner_radius=8,
            state="disabled",
            command=self.cancel_bulk_download_action
        )
        self.btn_stop_bulk.pack(side="left")

        # Stats Badges on the right
        self.lbl_bulk_stats = ctk.CTkLabel(
            action_line,
            text="Queue: 0 | Completed: 0 | Failed: 0",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#38BDF8"
        )
        self.lbl_bulk_stats.pack(side="right")

        # Overall Progress Bar
        self.bulk_prog_bar = ctk.CTkProgressBar(options_card, height=10, corner_radius=5, progress_color="#10B981")
        self.bulk_prog_bar.set(0)
        self.bulk_prog_bar.pack(fill="x", padx=16, pady=(0, 6))

        self.lbl_bulk_status = ctk.CTkLabel(
            options_card, 
            text="Queue ready. Paste links above and click 'Parse & Load Queue'.", 
            font=ctk.CTkFont(size=12), 
            text_color="#94A3B8"
        )
        self.lbl_bulk_status.pack(anchor="w", padx=16, pady=(0, 10))

        # 3. Queue List Frame
        queue_card = ctk.CTkFrame(container, fg_color="#1E293B", corner_radius=12)
        queue_card.pack(fill="both", expand=True, padx=5, pady=(0, 10))

        q_head = ctk.CTkFrame(queue_card, fg_color="transparent")
        q_head.pack(fill="x", padx=16, pady=(10, 6))

        ctk.CTkLabel(q_head, text="Queue Items List", font=ctk.CTkFont(size=13, weight="bold"), text_color="#F8FAFC").pack(side="left")

        self.queue_container = ctk.CTkFrame(queue_card, fg_color="#0F172A", corner_radius=8)
        self.queue_container.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.lbl_empty_queue = ctk.CTkLabel(
            self.queue_container,
            text="No items in bulk queue yet.\nPaste links or a playlist URL and click 'Parse & Load Queue'.",
            font=ctk.CTkFont(size=12),
            text_color="#64748B",
            justify="center"
        )
        self.lbl_empty_queue.pack(pady=40)

    def bulk_paste_clipboard(self):
        try:
            text = self.clipboard_get().strip()
            if text:
                current = self.bulk_textbox.get("1.0", "end").strip()
                if current.startswith("#"):
                    self.bulk_textbox.delete("1.0", "end")
                    self.bulk_textbox.insert("1.0", text + "\n")
                else:
                    self.bulk_textbox.insert("end", "\n" + text + "\n")
        except Exception:
            pass

    def bulk_import_txt(self):
        file_path = filedialog.askopenfilename(
            title="Select Text File with Video URLs",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")]
        )
        if file_path and os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read().strip()
                self.bulk_textbox.delete("1.0", "end")
                self.bulk_textbox.insert("1.0", content + "\n")
                self.bulk_parse_and_load()
            except Exception as e:
                messagebox.showerror("Import Error", f"Failed to read file: {e}")

    def bulk_clear_all(self):
        if self.bulk_in_progress:
            messagebox.showwarning("Busy", "Cannot clear queue while a bulk download is in progress. Click Stop first.")
            return
        self.bulk_textbox.delete("1.0", "end")
        self.bulk_textbox.insert("1.0", "# Paste video links (one URL per line) or a YouTube playlist link here:\n")
        self.bulk_items = []
        self.bulk_widgets = []
        self.bulk_prog_bar.set(0)
        self.lbl_bulk_status.configure(text="Queue cleared.", text_color="#94A3B8")
        self.lbl_bulk_stats.configure(text="Queue: 0 | Completed: 0 | Failed: 0")
        
        # Reset queue view
        for child in self.queue_container.winfo_children():
            child.destroy()
        self.lbl_empty_queue = ctk.CTkLabel(
            self.queue_container,
            text="No items in bulk queue yet.\nPaste links or a playlist URL and click 'Parse & Load Queue'.",
            font=ctk.CTkFont(size=12),
            text_color="#64748B",
            justify="center"
        )
        self.lbl_empty_queue.pack(pady=40)

    def bulk_browse_folder(self):
        selected = filedialog.askdirectory(initialdir=self.download_dir)
        if selected:
            self.download_dir = selected
            self.bulk_path_entry.delete(0, "end")
            self.bulk_path_entry.insert(0, selected)
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, selected)

    def bulk_parse_and_load(self):
        raw_text = self.bulk_textbox.get("1.0", "end").strip()
        if not raw_text or raw_text.startswith("#"):
            messagebox.showwarning("Empty Input", "Please enter or paste at least one video or playlist URL.")
            return

        self.btn_parse_bulk.configure(state="disabled", text="⏳ Analyzing links...")
        self.lbl_bulk_status.configure(text="Analyzing links and expanding playlists...")

        def parse_worker():
            def on_status(msg):
                self.after(0, lambda m=msg: self.lbl_bulk_status.configure(text=m))

            try:
                items = self.engine.parse_bulk_urls(raw_text, on_status)
                self.after(0, lambda: self.on_bulk_parsed(items))
            except Exception as e:
                self.after(0, lambda: self.show_error(f"Failed to parse links: {e}"))
                self.after(0, lambda: self.btn_parse_bulk.configure(state="normal", text="⚡ Parse & Load Queue"))

        threading.Thread(target=parse_worker, daemon=True).start()

    def on_bulk_parsed(self, items):
        self.btn_parse_bulk.configure(state="normal", text="⚡ Parse & Load Queue")
        if not items:
            messagebox.showinfo("No URLs Found", "No valid video or playlist URLs were detected. Please check your links.")
            return

        self.bulk_items = items
        self.bulk_widgets = []
        self.bulk_completed_count = 0
        self.bulk_failed_count = 0

        # Clear existing widgets in queue container
        for child in self.queue_container.winfo_children():
            child.destroy()

        self.lbl_bulk_stats.configure(text=f"Queue: {len(items)} | Completed: 0 | Failed: 0")
        self.lbl_bulk_status.configure(text=f"✓ Successfully loaded {len(items)} items ready for bulk download!", text_color="#10B981")

        for idx, item in enumerate(items):
            row = ctk.CTkFrame(self.queue_container, fg_color="#1E293B", corner_radius=6)
            row.pack(fill="x", padx=6, pady=3)

            idx_lbl = ctk.CTkLabel(row, text=f"#{idx+1}", width=38, font=ctk.CTkFont(size=12, weight="bold"), text_color="#38BDF8")
            idx_lbl.pack(side="left", padx=(8, 4), pady=6)

            title_txt = item['title']
            if len(title_txt) > 65:
                title_txt = title_txt[:62] + "..."
            title_lbl = ctk.CTkLabel(row, text=title_txt, font=ctk.CTkFont(size=12), anchor="w")
            title_lbl.pack(side="left", fill="x", expand=True, padx=6, pady=6)

            status_badge = ctk.CTkLabel(
                row, 
                text="⏳ Queued", 
                font=ctk.CTkFont(size=11, weight="bold"), 
                fg_color="#0F172A", 
                text_color="#94A3B8",
                corner_radius=5,
                padx=8,
                pady=2
            )
            status_badge.pack(side="right", padx=10, pady=6)

            self.bulk_widgets.append({
                'row': row,
                'status_badge': status_badge,
                'title_lbl': title_lbl
            })

    def start_bulk_download_action(self):
        if not self.bulk_items:
            messagebox.showwarning("Empty Queue", "No items in the bulk queue! Please paste links and click 'Parse & Load Queue' first.")
            return

        if self.bulk_in_progress:
            return

        self.bulk_in_progress = True
        self.bulk_completed_count = 0
        self.bulk_failed_count = 0
        self.bulk_prog_bar.set(0)

        self.btn_start_bulk.configure(state="disabled", text="⏳ DOWNLOADING BATCH...")
        self.btn_stop_bulk.configure(state="normal")
        self.btn_parse_bulk.configure(state="disabled")

        quality = self.bulk_quality_dropdown.get()
        out_dir = self.bulk_path_entry.get().strip() or self.download_dir

        def on_item_start(idx, total, item):
            self.after(0, lambda: self._on_bulk_item_start_ui(idx, total, item))

        def on_item_prog(idx, d):
            self.after(0, lambda: self._on_bulk_item_prog_ui(idx, d))

        def on_item_done(idx, total, item, path):
            self.after(0, lambda: self._on_bulk_item_done_ui(idx, total, item, path))

        def on_item_err(idx, total, item, err):
            self.after(0, lambda: self._on_bulk_item_err_ui(idx, total, item, err))

        def on_all_done(was_cancelled):
            self.after(0, lambda: self._on_bulk_all_done_ui(was_cancelled))

        self.engine.start_bulk_download(
            self.bulk_items,
            out_dir,
            quality,
            on_item_start,
            on_item_prog,
            on_item_done,
            on_item_err,
            on_all_done
        )

    def cancel_bulk_download_action(self):
        self.engine.cancel_download()
        self.lbl_bulk_status.configure(text="Cancelling download queue...", text_color="#EF4444")
        self.btn_stop_bulk.configure(state="disabled")

    def _on_bulk_item_start_ui(self, idx, total, item):
        if idx < len(self.bulk_widgets):
            self.bulk_widgets[idx]['status_badge'].configure(
                text="⬇️ Starting...", 
                fg_color="#1E3A8A", 
                text_color="#60A5FA"
            )
        self.lbl_bulk_status.configure(
            text=f"Downloading item {idx+1} of {total}: {item['title'][:45]}...", 
            text_color="#38BDF8"
        )

    def _on_bulk_item_prog_ui(self, idx, d):
        percent = d.get('percent', 0)
        speed = d.get('speed_str', '')
        if idx < len(self.bulk_widgets):
            self.bulk_widgets[idx]['status_badge'].configure(
                text=f"⬇️ {percent:.0f}% ({speed})",
                fg_color="#1E3A8A",
                text_color="#60A5FA"
            )
        total_items = max(1, len(self.bulk_items))
        overall = (idx + (percent / 100.0)) / total_items
        self.bulk_prog_bar.set(overall)

    def _on_bulk_item_done_ui(self, idx, total, item, path):
        self.bulk_completed_count += 1
        if idx < len(self.bulk_widgets):
            self.bulk_widgets[idx]['status_badge'].configure(
                text="✓ Done", 
                fg_color="#064E3B", 
                text_color="#34D399"
            )
        self.lbl_bulk_stats.configure(
            text=f"Queue: {total} | Completed: {self.bulk_completed_count} | Failed: {self.bulk_failed_count}"
        )
        self.add_to_history(path)

    def _on_bulk_item_err_ui(self, idx, total, item, err):
        self.bulk_failed_count += 1
        if idx < len(self.bulk_widgets):
            self.bulk_widgets[idx]['status_badge'].configure(
                text="✗ Failed", 
                fg_color="#7F1D1D", 
                text_color="#F87171"
            )
        self.lbl_bulk_stats.configure(
            text=f"Queue: {total} | Completed: {self.bulk_completed_count} | Failed: {self.bulk_failed_count}"
        )

    def _on_bulk_all_done_ui(self, was_cancelled):
        self.bulk_in_progress = False
        self.btn_start_bulk.configure(state="normal", text="🚀 START BULK DOWNLOAD")
        self.btn_stop_bulk.configure(state="disabled")
        self.btn_parse_bulk.configure(state="normal")

        if was_cancelled:
            self.lbl_bulk_status.configure(text="⏹ Bulk download cancelled by user.", text_color="#EF4444")
            messagebox.showwarning("Cancelled", "Bulk download operation was stopped.")
        else:
            self.bulk_prog_bar.set(1.0)
            self.lbl_bulk_status.configure(
                text=f"✓ All downloads complete! {self.bulk_completed_count} succeeded, {self.bulk_failed_count} failed.", 
                text_color="#10B981"
            )
            messagebox.showinfo(
                "Batch Complete", 
                f"Bulk download finished!\n\n• Successfully downloaded: {self.bulk_completed_count}\n• Failed: {self.bulk_failed_count}"
            )

    def setup_history_tab(self):
        hist_header = ctk.CTkFrame(self.tab_history, fg_color="transparent")
        hist_header.pack(fill="x", padx=15, pady=10)

        ctk.CTkLabel(hist_header, text="Downloaded Files History", font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")

        open_folder_btn = ctk.CTkButton(hist_header, text="📂 Open Downloads Folder", width=160, height=32, fg_color="#334155", command=self.open_download_folder)
        open_folder_btn.pack(side="right")

        self.history_scroll = ctk.CTkScrollableFrame(self.tab_history, fg_color="#1E293B", corner_radius=10)
        self.history_scroll.pack(fill="both", expand=True, padx=15, pady=(0, 15))

        self.lbl_empty_hist = ctk.CTkLabel(self.history_scroll, text="No downloads completed yet in this session.", text_color="#94A3B8")
        self.lbl_empty_hist.pack(pady=40)

    def setup_settings_tab(self):
        settings_scroll = ctk.CTkScrollableFrame(self.tab_settings, fg_color="transparent")
        settings_scroll.pack(fill="both", expand=True, padx=10, pady=10)

        # General Preferences Card
        pref_card = ctk.CTkFrame(settings_scroll, fg_color="#1E293B", corner_radius=12)
        pref_card.pack(fill="x", pady=(0, 14), padx=10)

        ctk.CTkLabel(pref_card, text="General Preferences", font=ctk.CTkFont(size=15, weight="bold"), text_color="#38BDF8").pack(anchor="w", padx=16, pady=(14, 10))

        self.chk_clipboard = ctk.CTkCheckBox(
            pref_card, 
            text="Enable IDM-Style Clipboard Auto-Detect (Auto-monitor video links)",
            font=ctk.CTkFont(size=13),
            command=self.toggle_clipboard_monitor
        )
        self.chk_clipboard.select()
        self.chk_clipboard.pack(anchor="w", padx=16, pady=(0, 10))

        # Legal & Fair Use Policy Card
        legal_card = ctk.CTkFrame(settings_scroll, fg_color="#1E293B", corner_radius=12)
        legal_card.pack(fill="x", pady=(0, 14), padx=10)

        ctk.CTkLabel(legal_card, text="Legal & Fair Use Policy", font=ctk.CTkFont(size=15, weight="bold"), text_color="#F59E0B").pack(anchor="w", padx=16, pady=(14, 8))

        legal_text = (
            "Goinfi Video Downloader is an open utility software developed by Goinfi Technologies Pvt. Ltd.\n"
            "This tool is engineered strictly for personal archiving, educational fair use, content backup, and authorized media access.\n\n"
            "• Goinfi does not host, store, or redistribute any copyrighted materials on its servers.\n"
            "• All downloading processes occur locally between the user's computer and the public stream origin.\n"
            "• Users must ensure they possess the necessary rights or permission before downloading media for public distribution.\n"
            "• Digital Rights Management (DRM) bypass is strictly disabled."
        )
        lbl_legal = ctk.CTkLabel(legal_card, text=legal_text, font=ctk.CTkFont(size=12), text_color="#94A3B8", justify="left")
        lbl_legal.pack(anchor="w", padx=16, pady=(0, 16))

        # About Goinfi Card
        about_card = ctk.CTkFrame(settings_scroll, fg_color="#1E293B", corner_radius=12)
        about_card.pack(fill="x", padx=10)

        ctk.CTkLabel(about_card, text="About Goinfi Technologies", font=ctk.CTkFont(size=15, weight="bold"), text_color="#38BDF8").pack(anchor="w", padx=16, pady=(14, 6))

        about_text = "Goinfi Video Downloader Pro | Official Release\nDeveloped by Goinfi Technologies Pvt. Ltd.\nPortal: https://www.goinfi.biz"
        ctk.CTkLabel(about_card, text=about_text, font=ctk.CTkFont(size=12), text_color="#E2E8F0", justify="left").pack(anchor="w", padx=16, pady=(0, 14))

    def paste_from_clipboard(self):
        try:
            text = self.clipboard_get()
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, text)
            self.analyze_video()
        except Exception:
            pass

    def on_clipboard_detected(self, url):
        # Trigger banner in main UI thread
        self.after(0, lambda: self.show_clipboard_notification(url))

    def show_clipboard_notification(self, url):
        self.detected_url = url
        self.notify_bar.configure(text=f"⚡ Video link detected in clipboard! Click here to analyze: {url[:45]}...")
        self.notify_bar.pack(fill="x", padx=25, pady=(0, 5), before=self.tabview)

    def load_detected_clipboard(self):
        if hasattr(self, 'detected_url') and self.detected_url:
            self.url_entry.delete(0, "end")
            self.url_entry.insert(0, self.detected_url)
            self.notify_bar.pack_forget()
            self.analyze_video()

    def analyze_video(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Empty URL", "Please enter or paste a valid video URL.")
            return

        self.analyze_btn.configure(state="disabled", text="Analyzing...")
        self.lbl_status.configure(text="Fetching video metadata...")

        def fetch_worker():
            try:
                info = self.engine.fetch_info(url)
                self.after(0, lambda: self.render_video_info(info))
            except Exception as e:
                self.after(0, lambda: self.show_error(f"Failed to fetch video: {str(e)}"))

        threading.Thread(target=fetch_worker, daemon=True).start()

    def render_video_info(self, info):
        self.analyze_btn.configure(state="normal", text="🔍 Fetch Video")
        self.active_video_info = info

        # Hide placeholder and show content
        self.placeholder_frame.pack_forget()
        self.content_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Update details
        title = info['title']
        if len(title) > 80:
            title = title[:77] + "..."
        self.lbl_title.configure(text=title)
        self.lbl_uploader.configure(text=f"By: {info['uploader']}")
        self.lbl_platform.configure(text=f"● {info['platform']}")
        self.lbl_duration.configure(text=f"Duration: {info['duration']}")

        # Reset Progress UI
        self.prog_bar.set(0)
        self.lbl_status.configure(text="Ready to download.")
        self.lbl_speed.configure(text="")
        self.lbl_eta.configure(text="")
        self.download_btn.configure(state="normal", text="⬇️ START DOWNLOAD NOW")
        self.complete_box.pack_forget()

        # Load Thumbnail asynchronously
        if info.get('thumbnail'):
            threading.Thread(target=self.load_thumbnail, args=(info['thumbnail'],), daemon=True).start()

    def load_thumbnail(self, thumb_url):
        try:
            req = urllib.request.Request(thumb_url, headers={'User-Agent': 'Mozilla/5.0'})
            raw_data = urllib.request.urlopen(req, timeout=8).read()
            img = Image.open(io.BytesIO(raw_data))
            img = img.resize((160, 95), Image.Resampling.LANCZOS)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(160, 95))
            self.after(0, lambda: self.thumb_label.configure(image=ctk_img, text=""))
        except Exception:
            self.after(0, lambda: self.thumb_label.configure(text="No Thumbnail"))

    def browse_folder(self):
        selected = filedialog.askdirectory(initialdir=self.download_dir)
        if selected:
            self.download_dir = selected
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, selected)

    def start_download_action(self):
        if not self.active_video_info:
            return

        url = self.active_video_info['url']
        quality = self.quality_dropdown.get()
        out_dir = self.path_entry.get().strip() or self.download_dir

        self.download_btn.configure(state="disabled", text="⏳ DOWNLOADING IN PROGRESS...")
        self.prog_bar.set(0)
        self.complete_box.pack_forget()

        def on_prog(d):
            self.after(0, lambda: self.update_progress_ui(d))

        def on_done(final_path):
            self.after(0, lambda: self.on_download_complete(final_path))

        def on_err(err_msg):
            self.after(0, lambda: self.on_download_error(err_msg))

        self.engine.start_download(url, out_dir, quality, on_prog, on_done, on_err)

    def update_progress_ui(self, d):
        percent = d.get('percent', 0) / 100.0
        self.prog_bar.set(percent)
        self.lbl_status.configure(text=f"Downloaded: {d.get('downloaded_str')} of {d.get('total_str')}")
        self.lbl_speed.configure(text=f"⚡ {d.get('speed_str')}")
        self.lbl_eta.configure(text=f"⏳ {d.get('eta_str')}")

    def on_download_complete(self, final_path):
        self.prog_bar.set(1.0)
        self.lbl_status.configure(text="✓ Download Finished Successfully!", text_color="#10B981")
        self.lbl_speed.configure(text="")
        self.lbl_eta.configure(text="")
        self.download_btn.configure(state="normal", text="⬇️ DOWNLOAD ANOTHER QUALITY")
        self.last_downloaded_path = final_path

        # Show Play & Open buttons
        self.complete_box.pack(padx=16, pady=(0, 14))

        # Add to History tab
        self.add_to_history(final_path)

        messagebox.showinfo("Download Complete", f"Successfully downloaded:\n\n{os.path.basename(final_path)}")

    def on_download_error(self, err_msg):
        self.download_btn.configure(state="normal", text="⬇️ START DOWNLOAD NOW")
        self.lbl_status.configure(text="Download failed", text_color="#EF4444")
        self.show_error(f"Download Error:\n{err_msg}")

    def add_to_history(self, file_path):
        if hasattr(self, 'lbl_empty_hist') and self.lbl_empty_hist.winfo_exists():
            self.lbl_empty_hist.pack_forget()

        row = ctk.CTkFrame(self.history_scroll, fg_color="#0F172A", corner_radius=8)
        row.pack(fill="x", padx=6, pady=4)

        fname = os.path.basename(file_path)
        lbl = ctk.CTkLabel(row, text=f"🎬  {fname}", font=ctk.CTkFont(size=12, weight="bold"), anchor="w")
        lbl.pack(side="left", fill="x", expand=True, padx=12, pady=10)

        play_btn = ctk.CTkButton(row, text="Play", width=60, height=28, fg_color="#2563EB", command=lambda p=file_path: self.play_file(p))
        play_btn.pack(side="right", padx=(4, 10))

        show_btn = ctk.CTkButton(row, text="Folder", width=60, height=28, fg_color="#334155", command=lambda p=file_path: self.show_in_folder(p))
        show_btn.pack(side="right")

    def play_file(self, file_path):
        if os.path.exists(file_path):
            os.startfile(file_path)

    def show_in_folder(self, file_path):
        if os.path.exists(file_path):
            subprocess.run(['explorer', '/select,', os.path.normpath(file_path)])

    def play_last_download(self):
        if self.last_downloaded_path and os.path.exists(self.last_downloaded_path):
            os.startfile(self.last_downloaded_path)

    def open_download_folder(self):
        path = self.path_entry.get().strip() or self.download_dir
        if os.path.exists(path):
            os.startfile(path)

    def toggle_clipboard_monitor(self):
        val = self.chk_clipboard.get()
        self.clipboard_monitor.enabled = bool(val)
        status_txt = "● IDM Auto-Detect: ACTIVE" if val else "○ IDM Auto-Detect: PAUSED"
        color = "#10B981" if val else "#94A3B8"
        self.auto_badge.configure(text=status_txt, text_color=color)

    def show_error(self, msg):
        self.analyze_btn.configure(state="normal", text="🔍 Fetch Video")
        messagebox.showerror("Error", msg)

if __name__ == "__main__":
    app = GoinfiVideoDownloader()
    app.mainloop()
