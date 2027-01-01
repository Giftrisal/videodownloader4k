from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import yt_dlp
import os
import shutil
import socket
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import json
from urllib.parse import urlparse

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


ALLOWED_EXTRACTORS = [
    "youtube",
    "Youtube",
    "TikTok",
    "tiktok:vm",
    "TikTokVM",
    "Instagram",
    "instagram:story",
    "InstagramStory",
    "facebook",
    "Facebook",
    "facebook:reel",
    "FacebookReel",
    "facebook:plugins:video",
    "FacebookPluginsVideo",
    "vimeo",
    "dailymotion",
    "twitch:vod",
    "twitch:clips",
    "twitter",
    "Reddit",
]


def get_ytdl_opts(custom_opts=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "no_color": True,
        "noplaylist": True,
        "socket_timeout": 15,
        "max_filesize": MAX_FILESIZE_BYTES,
        "match_filter": yt_dlp.utils.match_filter_func(f"duration <= {MAX_DURATION_SECONDS}"),
        "allowed_extractors": ALLOWED_EXTRACTORS,
        "postprocessor_args": {"ffmpeg": ["-protocol_whitelist", "file,https,tcp,tls"]},
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        },
    }
    if custom_opts:
        opts.update(custom_opts)
    return opts


def _resolve_short_share_url(validated_url: str) -> str:
    host = (urlparse(validated_url).hostname or "").lower()
    if host not in ("fb.watch", "www.fb.watch", "vt.tiktok.com", "vm.tiktok.com"):
        return validated_url
    try:
        with safe_urlopen(
            validated_url,
            allowed_domains=ALLOWED_VIDEO_SOURCE_DOMAINS,
            require_https=False,
            timeout=10,
        ) as resp:
            final_url = resp.geturl()
            if final_url:
                resolved, _ = validate_external_url(
                    final_url, allowed_domains=ALLOWED_VIDEO_SOURCE_DOMAINS, require_https=False
                )
                return resolved
    except Exception:
        pass
    return validated_url


def _detect_platform_label(url: str, info: dict | None = None) -> str:
    key = ((info or {}).get("extractor_key") or (info or {}).get("extractor") or "").lower()
    u = url.lower()
    if "facebook" in key or "facebook.com" in u or "fb.watch" in u:
        return "Facebook Reel" if "/reel" in u or "reel" in key else "Facebook Video"
    if "instagram" in key or "instagram.com" in u:
        return "Instagram Reel" if "/reel" in u else "Instagram Video"
    if "tiktok" in key or "tiktok.com" in u:
        return "TikTok"
    if "youtube" in key or "youtube.com" in u or "youtu.be" in u:
        return "YouTube Shorts" if "/shorts/" in u else "YouTube"
    if "twitter" in key or "x.com" in u or "twitter.com" in u:
        return "X / Twitter"
    return (info or {}).get("extractor_key") or "Online Video"


def _extract_available_formats(info: dict) -> tuple[list[str], int]:
    heights: set[int] = set()
    for f in info.get("formats") or []:
        if not isinstance(f, dict):
            continue
        if f.get("vcodec") in (None, "none"):
            continue
        h = f.get("height")
        if isinstance(h, (int, float)) and h > 0:
            heights.add(int(h))
    max_h = max(heights) if heights else 0
    available: list[str] = []
    if max_h >= 2160:
        available.append("4k")
    if max_h >= 1080 or not available:
        if max_h >= 1080:
            available.append("1080")
    if max_h >= 720 or not available:
        available.append("720")
    if max_h >= 360:
        available.append("360")
    available.append("mp3")
    return available, max_h


def _classify_extraction_error(exc: Exception) -> tuple[int, str, str]:
    msg = str(exc).lower()
    if isinstance(exc, (TimeoutError, socket.timeout)) or "timed out" in msg:
        return 504, "NETWORK_TIMEOUT", "The upstream video provider timed out. Please try again."
    if any(tok in msg for tok in ("private", "login", "log in", "cookies", "sign in", "only available to")):
        return 403, "PRIVATE_OR_RESTRICTED", "This video requires login or is private/restricted by the provider."
    if "no suitable extractor" in msg or "unsupported url" in msg:
        return 400, "UNSUPPORTED_PLATFORM", "This video URL format is not supported for web extraction."
    if any(tok in msg for tok in ("http error 429", "http error 503", "rate limit", "temporarily unavailable")):
        return 502, "PROVIDER_UNAVAILABLE", "The video provider is temporarily rate-limiting or unavailable."
    if "file is larger than max-filesize" in msg or "does not pass filter" in msg:
        return 413, "SIZE_LIMIT_EXCEEDED", "Video exceeds web download limits (30 minutes / 500 MB)."
    return 400, "PROCESSING_FAILED", "Could not extract video metadata from this URL."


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
        resolved_url = _resolve_short_share_url(validated_url)
        if is_tiktok(resolved_url):
            tt = extract_tiktok(resolved_url)
            if tt:
                return {
                    "success": True,
                    "title": tt["title"],
                    "author": "TikTok Creator",
                    "platform": "TikTok",
                    "thumbnail": tt["thumbnail"],
                    "duration": tt["duration"],
                    "formats": ["720", "mp3"],
                    "max_height": 720,
                }

        with yt_dlp.YoutubeDL(get_ytdl_opts()) as ydl:
            info = ydl.extract_info(resolved_url, download=False)
            formats, max_height = _extract_available_formats(info)
            return {
                "success": True,
                "title": info.get("title", "Video"),
                "author": info.get("uploader") or info.get("channel") or info.get("creator") or "Public Creator",
                "platform": _detect_platform_label(resolved_url, info),
                "thumbnail": info.get("thumbnail", ""),
                "duration": info.get("duration", 0),
                "formats": formats,
                "max_height": max_height,
            }
    except HTTPException:
        raise
    except Exception as exc:
        status_code, error_code, detail = _classify_extraction_error(exc)
        raise HTTPException(status_code=status_code, detail={"code": error_code, "message": detail})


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
        resolved_url = _resolve_short_share_url(validated_url)
        if is_tiktok(resolved_url):
            tt = extract_tiktok(resolved_url)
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
            height_cap = "2160" if safe_format == "4k" else safe_format
            opts = get_ytdl_opts(
                {
                    "format": f"bestvideo[height<={height_cap}]+bestaudio/best[height<={height_cap}][acodec!=none]/bestvideo+bestaudio/best",
                    "outtmpl": out_tmpl,
                    "merge_output_format": "mp4",
                }
            )
            ext = "mp4"
            mime = "video/mp4"

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(resolved_url, download=True)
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
