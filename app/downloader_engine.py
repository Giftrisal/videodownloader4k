import os
import sys
import re
import time
import shutil
import glob
import threading
import yt_dlp

APP_DATA_DIR = os.path.join(os.path.expanduser("~"), "AppData", "Local", "GoinfiDownloader")
APP_CACHE_DIR = os.path.join(APP_DATA_DIR, "cache")
APP_BIN_DIR = os.path.join(APP_DATA_DIR, "bin")
os.makedirs(APP_CACHE_DIR, exist_ok=True)
os.makedirs(APP_BIN_DIR, exist_ok=True)

def find_ffmpeg():
    """Locate ffmpeg folder across all potential installation paths."""
    candidates = []
    bin_name = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    
    # 1. Local execution / frozen app folder
    if getattr(sys, 'frozen', False):
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, bin_name))
        candidates.append(os.path.join(exe_dir, '_internal', bin_name))
        candidates.append(os.path.join(os.path.dirname(exe_dir), 'Resources', bin_name))
        if hasattr(sys, '_MEIPASS'):
            candidates.append(os.path.join(sys._MEIPASS, bin_name))
    
    current_dir = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(current_dir, bin_name))
    candidates.append(os.path.join(current_dir, 'bin', bin_name))
    candidates.append(os.path.join(os.path.dirname(current_dir), bin_name))
    candidates.append(os.path.join(current_dir, 'dist', bin_name))
    candidates.append(os.path.join(current_dir, 'dist', 'Goinfi_Video_Downloader', bin_name))

    # 2. Goinfi AppData bin
    candidates.append(os.path.join(APP_BIN_DIR, bin_name))

    # 3. System PATH via shutil & macOS Homebrew fallbacks
    which_path = shutil.which('ffmpeg')
    if which_path:
        candidates.append(which_path)
    if os.name != 'nt':
        candidates.extend(['/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg'])

    # 4. WinGet package paths
    winget_dir = os.path.join(os.path.expanduser('~'), 'AppData', 'Local', 'Microsoft', 'WinGet', 'Packages')
    if os.path.exists(winget_dir):
        try:
            matches = glob.glob(os.path.join(winget_dir, '**', 'ffmpeg.exe'), recursive=True)
            candidates.extend(matches)
        except Exception:
            pass

    # 5. Common fallback software paths
    candidates.append(r'C:\Program Files\BlueStacks_nxt\ffmpeg.exe')
    candidates.append(r'C:\Program Files (x86)\vMix\streaming\ffmpeg.exe')

    for c in candidates:
        if c and os.path.isfile(c):
            return os.path.dirname(os.path.abspath(c))
    return None

def clean_media_url(url):
    """Strip playlist and tracking parameters to analyze single video instantly."""
    if not url:
        return ""
    u = url.strip()
    if ("watch?v=" in u or "youtu.be/" in u) and ("&list=" in u or "?list=" in u):
        u = re.sub(r'([?&]list=[^&]+|[?&]index=\d+)', '', u)
        # Ensure watch?v= is properly formed if ? was replaced
        if "watch&v=" in u:
            u = u.replace("watch&v=", "watch?v=")
    return u

def sanitize_filename(name):
    """Clean string to be a valid Windows filename."""
    return re.sub(r'[\\/*?:"<>|]', "", name).strip()

def format_bytes(bytes_num):
    if not bytes_num:
        return "0 B"
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_num < 1024.0:
            return f"{bytes_num:.1f} {unit}"
        bytes_num /= 1024.0
    return f"{bytes_num:.1f} TB"

def format_seconds(seconds):
    if seconds is None:
        return "--:--"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"

def identify_platform(url):
    u = url.lower()
    if 'youtube.com' in u or 'youtu.be' in u:
        return 'YouTube'
    if 'tiktok.com' in u:
        return 'TikTok'
    if 'instagram.com' in u:
        return 'Instagram'
    if 'facebook.com' in u or 'fb.watch' in u:
        return 'Facebook'
    if 'twitter.com' in u or 'x.com' in u:
        return 'X (Twitter)'
    return 'Web Video'

class VideoEngine:
    def __init__(self):
        self.current_download_thread = None
        self.stop_requested = False

    def fetch_info(self, url):
        """Extract metadata for preview without downloading media."""
        target_url = clean_media_url(url)
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
            'extract_flat': False,
            'noplaylist': True,
            'cachedir': APP_CACHE_DIR,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(target_url, download=False)
            
            title = info.get('title', 'Unknown Title')
            duration = info.get('duration', 0)
            uploader = info.get('uploader') or info.get('channel') or info.get('creator') or 'Unknown Creator'
            thumbnail = info.get('thumbnail')
            platform = identify_platform(target_url)

            # Check available heights
            available_qualities = ["Best Quality (4K / Full HD)", "1080p Full HD", "720p HD", "480p SD", "Audio Only (MP3 320kbps)"]

            return {
                'title': title,
                'duration': format_seconds(duration),
                'duration_raw': duration,
                'uploader': uploader,
                'thumbnail': thumbnail,
                'platform': platform,
                'qualities': available_qualities,
                'url': target_url
            }

    def _download_media_core(self, url, output_dir, quality_choice, progress_callback):
        """Core synchronous download logic using yt-dlp and ffmpeg, strictly saving MP4 (or MP3 for audio)."""
        os.makedirs(output_dir, exist_ok=True)
        
        # Setup format selector
        is_audio = "Audio Only" in quality_choice
        out_template = os.path.join(output_dir, '%(title)s.%(ext)s')

        if is_audio:
            ydl_format = 'bestaudio/best'
            postprocessors = [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '320',
            }]
        elif "1080p" in quality_choice:
            ydl_format = 'bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[height<=1080][ext=mp4]/best[height<=1080]/best'
            postprocessors = [{'key': 'FFmpegVideoRemuxer', 'preferedformat': 'mp4'}]
        elif "720p" in quality_choice:
            ydl_format = 'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=720]+bestaudio/best[height<=720][ext=mp4]/best[height<=720]/best'
            postprocessors = [{'key': 'FFmpegVideoRemuxer', 'preferedformat': 'mp4'}]
        elif "480p" in quality_choice:
            ydl_format = 'bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=480]+bestaudio/best[height<=480][ext=mp4]/best[height<=480]/best'
            postprocessors = [{'key': 'FFmpegVideoRemuxer', 'preferedformat': 'mp4'}]
        else:
            # Best 4K / Max
            ydl_format = 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best'
            postprocessors = [{'key': 'FFmpegVideoRemuxer', 'preferedformat': 'mp4'}]

        def hook(d):
            if self.stop_requested:
                raise Exception("Download cancelled by user.")

            status = d.get('status')
            if status == 'downloading':
                downloaded = d.get('downloaded_bytes', 0)
                total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                speed = d.get('speed') or 0
                eta = d.get('eta')

                if total > 0:
                    percent = (downloaded / total) * 100
                else:
                    percent = 0

                info_dict = {
                    'percent': percent,
                    'downloaded_str': format_bytes(downloaded),
                    'total_str': format_bytes(total),
                    'speed_str': f"{format_bytes(speed)}/s" if speed else "-- KB/s",
                    'eta_str': f"{format_seconds(eta)} left" if eta else "Calculating...",
                    'filename': os.path.basename(d.get('filename', ''))
                }
                if progress_callback:
                    progress_callback(info_dict)
            elif status == 'finished':
                if progress_callback:
                    progress_callback({
                        'percent': 100,
                        'downloaded_str': 'Complete',
                        'total_str': 'Complete',
                        'speed_str': 'Done',
                        'eta_str': 'Finalizing MP4 media...',
                        'filename': os.path.basename(d.get('filename', ''))
                    })

        ffmpeg_dir = find_ffmpeg()

        # If ffmpeg is missing, gracefully fallback to progressive stream so download never crashes
        if not ffmpeg_dir and not is_audio:
            ydl_format = 'best[ext=mp4]/best'
            postprocessors = []

        ydl_opts = {
            'format': ydl_format,
            'outtmpl': out_template,
            'progress_hooks': [hook],
            'postprocessors': postprocessors,
            'windowsfilenames': True,
            'quiet': True,
            'no_warnings': True,
            'updatetime': False,
            'noplaylist': True,
            'cachedir': APP_CACHE_DIR,
        }

        if not is_audio:
            ydl_opts['merge_output_format'] = 'mp4'
            ydl_opts['postprocessor_args'] = {
                'merger': ['-c:v', 'copy', '-c:a', 'aac']
            }

        if ffmpeg_dir:
            ydl_opts['ffmpeg_location'] = ffmpeg_dir

        target_url = clean_media_url(url)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            res = ydl.extract_info(target_url, download=True)
            prep_filename = ydl.prepare_filename(res)

        base_no_ext = os.path.splitext(prep_filename)[0]

        # If user selected MP3 Audio
        if is_audio:
            target_mp3 = base_no_ext + '.mp3'
            if os.path.isfile(target_mp3):
                return target_mp3
            if os.path.isfile(prep_filename):
                return prep_filename
            return target_mp3

        # For Video: Guarantee file is strictly MP4
        target_mp4 = base_no_ext + '.mp4'
        if os.path.isfile(target_mp4):
            return target_mp4

        # Check if downloaded under another extension (.mkv, .webm, etc.) and remux to .mp4
        found_file = None
        if os.path.isfile(prep_filename):
            found_file = prep_filename
        else:
            for ext_candidate in ['.mkv', '.webm', '.ts', '.flv', '.avi', '.mov', '.3gp']:
                cand = base_no_ext + ext_candidate
                if os.path.isfile(cand):
                    found_file = cand
                    break

        if found_file and not found_file.lower().endswith('.mp4'):
            if ffmpeg_dir:
                ffmpeg_bin = os.path.join(ffmpeg_dir, 'ffmpeg.exe') if os.name == 'nt' else 'ffmpeg'
                cmd = [
                    ffmpeg_bin, '-y', '-i', found_file,
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                    target_mp4
                ]
                res_remux = subprocess.run(cmd, capture_output=True)
                if res_remux.returncode == 0 and os.path.isfile(target_mp4):
                    try:
                        os.remove(found_file)
                    except Exception:
                        pass
                    return target_mp4

        return found_file or prep_filename

    def start_download(self, url, output_dir, quality_choice, progress_callback, completion_callback, error_callback):
        self.stop_requested = False

        def run():
            try:
                final_path = self._download_media_core(url, output_dir, quality_choice, progress_callback)
                if completion_callback:
                    completion_callback(final_path)
            except Exception as e:
                if error_callback:
                    error_callback(str(e))

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        self.current_download_thread = thread

    def cancel_download(self):
        self.stop_requested = True

    def parse_bulk_urls(self, text, status_callback=None):
        """
        Extract clean URLs from multiline text, splitting by lines, commas, or spaces.
        Also expands YouTube Playlists into individual video items.
        Returns list of dicts: [{'url': ..., 'title': ..., 'platform': ..., 'status': 'Pending'}]
        """
        raw_items = []
        for line in text.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            parts = re.split(r'[,\s]+', line)
            for p in parts:
                p = p.strip()
                if p.startswith('http://') or p.startswith('https://'):
                    raw_items.append(p)

        unique_urls = list(dict.fromkeys(raw_items))
        results = []

        ydl_flat_opts = {
            'quiet': True,
            'extract_flat': True,
            'skip_download': True,
            'no_warnings': True,
        }

        for i, u in enumerate(unique_urls):
            if status_callback:
                status_callback(f"Analyzing link {i+1} of {len(unique_urls)}...")

            # Check if it's a playlist URL
            is_playlist = ('list=' in u or '/playlist' in u) and not ('watch?v=' in u and '&index=' not in u)
            if is_playlist:
                try:
                    with yt_dlp.YoutubeDL(ydl_flat_opts) as ydl:
                        info = ydl.extract_info(u, download=False)
                        entries = info.get('entries') or []
                        for entry in entries:
                            if entry:
                                v_url = entry.get('url') or entry.get('webpage_url')
                                if v_url:
                                    if not v_url.startswith('http'):
                                        v_url = f"https://www.youtube.com/watch?v={v_url}"
                                    results.append({
                                        'url': v_url,
                                        'title': entry.get('title') or 'Video in Playlist',
                                        'platform': identify_platform(v_url),
                                        'status': 'Pending'
                                    })
                        continue
                except Exception:
                    pass

            # Regular single video URL
            clean_u = clean_media_url(u) if ('youtube.com' in u or 'youtu.be' in u) else u
            results.append({
                'url': clean_u,
                'title': clean_u,
                'platform': identify_platform(clean_u),
                'status': 'Pending'
            })

        return results

    def start_bulk_download(self, items, output_dir, quality_choice, on_item_start, on_item_progress, on_item_complete, on_item_error, on_all_done):
        """
        Download multiple items sequentially.
        on_item_start(index, total, item)
        on_item_progress(index, progress_dict)
        on_item_complete(index, total, item, file_path)
        on_item_error(index, total, item, err_str)
        on_all_done(was_cancelled)
        """
        self.stop_requested = False

        def bulk_worker():
            total = len(items)
            for idx, item in enumerate(items):
                if self.stop_requested:
                    break
                url = item['url']
                if on_item_start:
                    on_item_start(idx, total, item)

                try:
                    def prog(d):
                        if on_item_progress:
                            on_item_progress(idx, d)

                    final_path = self._download_media_core(url, output_dir, quality_choice, prog)
                    if on_item_complete:
                        on_item_complete(idx, total, item, final_path)
                except Exception as e:
                    if on_item_error:
                        on_item_error(idx, total, item, str(e))

            if on_all_done:
                on_all_done(self.stop_requested)

        t = threading.Thread(target=bulk_worker, daemon=True)
        t.start()
        self.current_download_thread = t
