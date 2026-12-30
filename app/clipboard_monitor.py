import time
import re
import threading
import pyperclip

SUPPORTED_PATTERNS = [
    r'https?://(?:www\.)?youtube\.com/watch\?v=[\w-]+',
    r'https?://(?:www\.)?youtu\.be/[\w-]+',
    r'https?://(?:www\.)?youtube\.com/shorts/[\w-]+',
    r'https?://(?:www\.)?tiktok\.com/@[\w.-]+/video/\d+',
    r'https?://(?:vm|vt)\.tiktok\.com/[\w-]+',
    r'https?://(?:www\.)?instagram\.com/(?:p|reel|tv)/[\w-]+',
    r'https?://(?:www\.)?facebook\.com/.+/videos/\d+',
    r'https?://(?:www\.)?facebook\.com/reel/\d+',
    r'https?://fb\.watch/[\w-]+',
    r'https?://(?:www\.)?twitter\.com/\w+/status/\d+',
    r'https?://(?:www\.)?x\.com/\w+/status/\d+'
]

def is_supported_video_url(text):
    if not text or not isinstance(text, str):
        return False
    text = text.strip()
    for pattern in SUPPORTED_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False

class ClipboardMonitor:
    def __init__(self, on_detected_callback):
        self.on_detected_callback = on_detected_callback
        self.last_clipboard = ""
        self.running = False
        self.enabled = True
        self.thread = None

    def start(self):
        if self.running:
            return
        self.running = True
        try:
            self.last_clipboard = pyperclip.paste().strip()
        except Exception:
            self.last_clipboard = ""
        
        self.thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False

    def _monitor_loop(self):
        while self.running:
            try:
                if self.enabled:
                    current = pyperclip.paste().strip()
                    if current and current != self.last_clipboard:
                        self.last_clipboard = current
                        if is_supported_video_url(current):
                            if self.on_detected_callback:
                                self.on_detected_callback(current)
            except Exception:
                pass
            time.sleep(1.0)
