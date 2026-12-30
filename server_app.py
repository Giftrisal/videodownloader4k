import os
import re
import urllib.parse
import urllib.request
import json
import yt_dlp
from yt_dlp.networking.impersonate import ImpersonateTarget
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Goinfi Turbo Media Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

COOKIE_FILE = "/opt/goinfi-downloader/cookies.txt"

def get_ytdl_opts(custom_opts=None):
    opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False,
    }
    try:
        opts['impersonate'] = ImpersonateTarget.from_str('chrome')
    except Exception:
        pass
    if os.path.exists(COOKIE_FILE) and os.path.getsize(COOKIE_FILE) > 50:
        opts['cookiefile'] = COOKIE_FILE
    if custom_opts:
        opts.update(custom_opts)
    return opts

def is_tiktok(url: str) -> bool:
    return any(d in url.lower() for d in ['tiktok.com', 'douyin.com', 'vm.tiktok.com', 'vt.tiktok.com'])

def extract_tiktok(url: str):
    api_url = f"https://www.tikwm.com/api/?url={urllib.parse.quote(url)}"
    req = urllib.request.Request(api_url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    with urllib.request.urlopen(req, timeout=12) as resp:
        res = json.loads(resp.read().decode('utf-8'))
        if res.get('code') == 0 and 'data' in res:
            d = res['data']
            return {
                "success": True,
                "title": d.get('title') or 'TikTok Video',
                "author": d.get('author', {}).get('nickname') or d.get('author', {}).get('unique_id') or 'TikTok Creator',
                "thumbnail": d.get('cover') or d.get('origin_cover') or '',
                "duration": d.get('duration') or 0,
                "platform": "TikTok",
                "has_1080p": False,
                "has_720p": True,
                "direct_video": d.get('play'),
                "direct_audio": d.get('music')
            }
        else:
            raise Exception(res.get('msg') or "TikTok parsing failed")

@app.get("/health")
def health():
    return {
        "status": "ok",
        "engine": "Goinfi Turbo Media Core 2.0",
        "cookies_loaded": os.path.exists(COOKIE_FILE) and os.path.getsize(COOKIE_FILE) > 50
    }

@app.get("/info")
def get_info(url: str = Query(...)):
    clean_url = urllib.parse.unquote(url).strip()
    
    # 1. Try TikTok Turbo Handler
    if is_tiktok(clean_url):
        try:
            info = extract_tiktok(clean_url)
            return info
        except Exception as e:
            # Fall through to yt-dlp if TikWM has an issue
            pass

    # 2. General yt-dlp Handler (YouTube, Instagram, Facebook, etc.)
    ydl_opts = get_ytdl_opts({'skip_download': True})
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(clean_url, download=False)
            return {
                "success": True,
                "title": info.get('title', 'Video Media'),
                "author": info.get('uploader') or info.get('channel') or 'Online Creator',
                "thumbnail": info.get('thumbnail') or '',
                "duration": info.get('duration') or 0,
                "platform": info.get('extractor_key') or 'Online Video',
                "has_1080p": True,
                "has_720p": True
            }
    except Exception as e:
        return JSONResponse(status_code=400, content={"success": False, "message": str(e)})

@app.get("/download")
def download_stream(url: str = Query(...), format: str = Query('720')):
    clean_url = urllib.parse.unquote(url).strip()
    
    # 1. Direct TikTok Turbo Stream
    if is_tiktok(clean_url):
        try:
            tt_data = extract_tiktok(clean_url)
            safe_title = re.sub(r'[^a-zA-Z0-9_\- ]', '_', tt_data['title'])[:50].strip() or "tiktok_video"
            if format == 'mp3' and tt_data.get('direct_audio'):
                target_url = tt_data['direct_audio']
                download_name = f"{safe_title}.mp3"
                content_type = "audio/mpeg"
            else:
                target_url = tt_data['direct_video']
                download_name = f"{safe_title}.mp4"
                content_type = "video/mp4"

            req = urllib.request.Request(target_url, headers={'User-Agent': 'Mozilla/5.0'})
            resp = urllib.request.urlopen(req, timeout=30)
            file_size = resp.headers.get('Content-Length')
            headers = {
                "Content-Disposition": f'attachment; filename="{download_name}"',
                "Cache-Control": "no-cache",
            }
            if file_size:
                headers["Content-Length"] = str(file_size)

            def iter_remote():
                try:
                    while True:
                        chunk = resp.read(1024 * 128)
                        if not chunk:
                            break
                        yield chunk
                finally:
                    resp.close()

            return StreamingResponse(iter_remote(), media_type=content_type, headers=headers)
        except Exception as e:
            # Fallback to yt-dlp
            pass

    # 2. General yt-dlp Stream
    temp_dir = "/tmp/goinfi_cache"
    os.makedirs(temp_dir, exist_ok=True)
    
    ydl_opts_base = {}
    if format == 'mp3':
        ydl_opts_base['format'] = 'bestaudio/best'
        ydl_opts_base['postprocessors'] = [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}]
        ext = 'mp3'
    elif format == '1080':
        ydl_opts_base['format'] = 'bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best'
        ydl_opts_base['merge_output_format'] = 'mp4'
        ext = 'mp4'
    else:
        ydl_opts_base['format'] = 'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=720]+bestaudio/best[height<=720]/best'
        ydl_opts_base['merge_output_format'] = 'mp4'
        ext = 'mp4'

    out_template = f"{temp_dir}/%(id)s_{format}.%(ext)s"
    ydl_opts = get_ytdl_opts({
        **ydl_opts_base,
        'outtmpl': out_template,
        'max_filesize': 1000 * 1024 * 1024,
    })

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            meta = ydl.extract_info(clean_url, download=True)
            filename = ydl.prepare_filename(meta)
            target_file = f"{os.path.splitext(filename)[0]}.{ext}"

        if not os.path.exists(target_file):
            raise HTTPException(status_code=500, detail="File processing failed")

        title = meta.get('title', 'video')
        safe_title = re.sub(r'[^a-zA-Z0-9_\- ]', '_', title)[:60].strip() or "video"
        download_name = f"{safe_title}.{ext}"
        file_size = os.path.getsize(target_file)

        def iterfile():
            try:
                with open(target_file, mode="rb") as f:
                    while chunk := f.read(1024 * 1024):
                        yield chunk
            finally:
                if os.path.exists(target_file):
                    try:
                        os.remove(target_file)
                    except Exception:
                        pass

        content_type = "audio/mpeg" if ext == "mp3" else "video/mp4"
        headers = {
            "Content-Disposition": f'attachment; filename="{download_name}"',
            "Content-Length": str(file_size),
            "Cache-Control": "no-cache"
        }
        return StreamingResponse(iterfile(), media_type=content_type, headers=headers)
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8088)
