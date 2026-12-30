cat << 'APP_EOF' > /opt/goinfi-downloader/app.py
import os
import re
import urllib.parse
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
import yt_dlp

app = FastAPI(title="Goinfi Video Engine")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

COMMON_YTDL_OPTS = {
    'source_address': '0.0.0.0',
    'extractor_args': {
        'youtube': {
            'player_client': ['android', 'ios', 'mweb']
        }
    }
}

@app.get("/health")
def health():
    return {"status": "ok", "engine": "Goinfi Turbo Media Core 1.0"}

@app.get("/info")
def get_info(url: str = Query(...)):
    try:
        clean_url = urllib.parse.unquote(url)
        ydl_opts = {
            **COMMON_YTDL_OPTS,
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
            'extract_flat': False
        }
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
                "has_720p": True,
            }
    except Exception as e:
        return JSONResponse(status_code=400, content={"success": False, "message": str(e)})

@app.get("/download")
def download_stream(url: str = Query(...), format: str = Query('720')):
    clean_url = urllib.parse.unquote(url)
    temp_dir = "/tmp/goinfi_cache"
    os.makedirs(temp_dir, exist_ok=True)
    
    if format == 'mp3':
        ydl_format = 'bestaudio/best'
        postprocessors = [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3', 'preferredquality': '192'}]
        ext = 'mp3'
    elif format == '1080':
        ydl_format = 'bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=1080]+bestaudio/best[height<=1080]/best'
        postprocessors = []
        ext = 'mp4'
    else:
        ydl_format = 'bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=720]+bestaudio/best[height<=720]/best'
        postprocessors = []
        ext = 'mp4'

    out_template = f"{temp_dir}/%(id)s_{format}.%(ext)s"
    ydl_opts = {
        **COMMON_YTDL_OPTS,
        'outtmpl': out_template,
        'format': ydl_format,
        'merge_output_format': 'mp4' if ext == 'mp4' else None,
        'postprocessors': postprocessors,
        'quiet': True,
        'no_warnings': True,
        'max_filesize': 1000 * 1024 * 1024,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            meta = ydl.extract_info(clean_url, download=True)
            filename = ydl.prepare_filename(meta)
            target_file = f"{os.path.splitext(filename)[0]}.{ext}"

        if not os.path.exists(target_file):
            raise HTTPException(status_code=500, detail="File encoding failed")

        title = meta.get('title', 'video')
        safe_title = re.sub(r'[^a-zA-Z0-9_\- ]', '_', title)[:60].strip()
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
APP_EOF

systemctl restart goinfi-downloader
echo "Engine updated & restarted successfully!"
