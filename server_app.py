from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import yt_dlp
import os
import shutil
import tempfile
import threading
import time
import urllib.request
import json

from security_guards import (
    ALLOWED_CDN_HOSTS,
    ALLOWED_CORS_ORIGINS,
    ALLOWED_VIDEO_SOURCE_DOMAINS,
    SlidingWindowRateLimiter,
    safe_urlopen,
    sanitize_filename,
    validate_external_url,
    validate_format_option,
)

app = FastAPI(title="VideoDownloader4K API", docs_url=None, redoc_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["Content-Type"],
)

INFO_LIMITER = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
DOWNLOAD_LIMITER = SlidingWindowRateLimiter(max_requests=10, window_seconds=60)
DOWNLOAD_SEMAPHORE = threading.BoundedSemaphore(value=3)

MAX_DURATION_SECONDS = 1800  # 30 minutes
MAX_FILESIZE_BYTES = 500 * 1024 * 1024  # 500 MB


def _client_ip(request: Request) -> str:
    # Only trust X-Real-IP / X-Forwarded-For from local reverse proxy
    if request.client and request.client.host in ("127.0.0.1", "::1"):
        fwd = request.headers.get("cf-connecting-ip") or request.headers.get("x-real-ip")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "0.0.0.0"


def get_ytdl_opts(custom_opts=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "no_color": True,
        "noplaylist": True,
        "socket_timeout": 15,
        "max_filesize": MAX_FILESIZE_BYTES,
        "match_filter": yt_dlp.utils.match_filter_func(f"duration <= {MAX_DURATION_SECONDS}"),
        "allowed_extractors": ["youtube", "TikTok", "Instagram", "facebook", "vimeo", "dailymotion", "twitch", "twitter", "Reddit"],
        "postprocessor_args": {"ffmpeg": ["-protocol_whitelist", "file,https,tcp,tls"]},
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        },
    }
    if custom_opts:
        opts.update(custom_opts)
    return opts


def is_tiktok(url: str) -> bool:
    u = url.lower()
    return "tiktok.com" in u


def extract_tiktok(url: str):
    validated_url, _ = validate_external_url(url, allowed_domains=("tiktok.com", "vt.tiktok.com", "vm.tiktok.com"))
    api_url = f"https://www.tikwm.com/api/?url={urllib.parse.quote(validated_url, safe='')}"
    with safe_urlopen(api_url, allowed_domains=("tikwm.com",), require_https=True, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if data.get("code") == 0 and data.get("data"):
            d = data["data"]
            return {
                "title": d.get("title") or "TikTok Video",
                "thumbnail": d.get("cover") or d.get("origin_cover") or "",
                "duration": d.get("duration") or 0,
                "play_url": d.get("play"),
                "hdplay_url": d.get("hdplay"),
                "music_url": d.get("music"),
            }
    return None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/info")
def get_info(request: Request, url: str = Query(..., max_length=2048)):
    if not INFO_LIMITER.allow(_client_ip(request)):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment.")

    try:
        validated_url, _ = validate_external_url(
            url, allowed_domains=ALLOWED_VIDEO_SOURCE_DOMAINS, require_https=False
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        if is_tiktok(validated_url):
            tt = extract_tiktok(validated_url)
            if tt:
                return {
                    "success": True,
                    "title": tt["title"],
                    "thumbnail": tt["thumbnail"],
                    "duration": tt["duration"],
                }

        with yt_dlp.YoutubeDL(get_ytdl_opts()) as ydl:
            info = ydl.extract_info(validated_url, download=False)
            return {
                "success": True,
                "title": info.get("title", "Video"),
                "thumbnail": info.get("thumbnail", ""),
                "duration": info.get("duration", 0),
            }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Could not extract metadata for this URL.")


@app.get("/download")
def download_stream(
    request: Request,
    url: str = Query(..., max_length=2048),
    format: str = Query("720"),
):
    if not DOWNLOAD_LIMITER.allow(_client_ip(request)):
        raise HTTPException(status_code=429, detail="Too many download requests. Please wait.")

    try:
        validated_url, _ = validate_external_url(
            url, allowed_domains=ALLOWED_VIDEO_SOURCE_DOMAINS, require_https=False
        )
        safe_format = validate_format_option(format)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not DOWNLOAD_SEMAPHORE.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="Server is busy processing other downloads. Try again shortly.")

    tmp_dir = None
    try:
        if is_tiktok(validated_url):
            tt = extract_tiktok(validated_url)
            if tt:
                media_url = tt["music_url"] if safe_format == "mp3" else (tt["hdplay_url"] or tt["play_url"])
                if media_url:
                    validate_external_url(media_url, allowed_domains=ALLOWED_CDN_HOSTS, require_https=True)
                    ext = "mp3" if safe_format == "mp3" else "mp4"
                    mime = "audio/mpeg" if safe_format == "mp3" else "video/mp4"
                    safe_name = sanitize_filename(tt["title"], "tiktok_video")

                    def iter_remote():
                        total = 0
                        try:
                            with safe_urlopen(media_url, allowed_domains=ALLOWED_CDN_HOSTS, require_https=True, timeout=30) as resp:
                                while True:
                                    chunk = resp.read(65536)
                                    if not chunk:
                                        break
                                    total += len(chunk)
                                    if total > MAX_FILESIZE_BYTES:
                                        break
                                    yield chunk
                        finally:
                            DOWNLOAD_SEMAPHORE.release()

                    return StreamingResponse(
                        iter_remote(),
                        media_type=mime,
                        headers={
                            "Content-Disposition": f'attachment; filename="{safe_name}.{ext}"',
                            "X-Content-Type-Options": "nosniff",
                        },
                    )

        tmp_dir = tempfile.mkdtemp(prefix="vd4k_")
        out_tmpl = os.path.join(tmp_dir, "media.%(ext)s")

        if safe_format == "mp3":
            opts = get_ytdl_opts(
                {
                    "format": "bestaudio/best",
                    "outtmpl": out_tmpl,
                    "postprocessors": [
                        {
                            "key": "FFmpegExtractAudio",
                            "preferredcodec": "mp3",
                            "preferredquality": "192",
                        }
                    ],
                }
            )
            ext = "mp3"
            mime = "audio/mpeg"
        else:
            height_cap = "1080" if safe_format in ("1080", "4k") else safe_format
            opts = get_ytdl_opts(
                {
                    "format": f"bestvideo[height<={height_cap}][ext=mp4]+bestaudio[ext=m4a]/best[height<={height_cap}][ext=mp4]/best[ext=mp4]/best",
                    "outtmpl": out_tmpl,
                    "merge_output_format": "mp4",
                }
            )
            ext = "mp4"
            mime = "video/mp4"

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(validated_url, download=True)
            title = sanitize_filename(info.get("title", "video"), "video")

        files = [os.path.join(tmp_dir, f) for f in os.listdir(tmp_dir) if os.path.isfile(os.path.join(tmp_dir, f))]
        if not files:
            raise HTTPException(status_code=500, detail="Media file generation failed.")

        target_file = files[0]
        if os.path.getsize(target_file) > MAX_FILESIZE_BYTES:
            raise HTTPException(status_code=413, detail="Requested media exceeds maximum allowed size.")

        def iterfile():
            try:
                with open(target_file, mode="rb") as file_like:
                    while True:
                        chunk = file_like.read(65536)
                        if not chunk:
                            break
                        yield chunk
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                DOWNLOAD_SEMAPHORE.release()

        return StreamingResponse(
            iterfile(),
            media_type=mime,
            headers={
                "Content-Disposition": f'attachment; filename="{title}.{ext}"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    except HTTPException:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        DOWNLOAD_SEMAPHORE.release()
        raise
    except Exception:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        DOWNLOAD_SEMAPHORE.release()
        raise HTTPException(status_code=400, detail="Unable to process download for this URL.")
