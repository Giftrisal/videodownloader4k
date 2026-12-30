#!/bin/bash
# ==============================================================================
# GOINFI VIDEO DOWNLOADER - DEDICATED PRIVATE ENGINE INSTALLER
# For Hetzner Linux Server (Ubuntu / Debian)
# ==============================================================================

set -e

echo "=========================================================="
echo "🚀 Installing Goinfi Video Downloader Engine on Hetzner..."
echo "=========================================================="

# 1. Update packages & install dependencies
echo "📦 [1/5] Installing FFmpeg, Python3 and Nginx dependencies..."
apt-get update -y
apt-get install -y ffmpeg python3 python3-pip python3-venv nginx curl

# 2. Setup directory
INSTALL_DIR="/opt/goinfi-downloader"
echo "📁 [2/5] Setting up directory: $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
mkdir -p "/tmp/goinfi_cache"
chmod 777 "/tmp/goinfi_cache"

cd "$INSTALL_DIR"

# 3. Create Python Virtual Environment & Install yt-dlp, FastAPI, Uvicorn
echo "🐍 [3/5] Setting up Python virtual environment & packages..."
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install "yt-dlp>=2024.8.6" "fastapi>=0.110.0" "uvicorn>=0.28.0"

# 4. Write app.py
echo "⚙️ [4/5] Creating Backend Service (app.py)..."
cat << 'EOF' > "$INSTALL_DIR/app.py"
import os
import re
import urllib.parse
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
import yt_dlp

app = FastAPI(title="Goinfi Video Downloader Engine")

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
            
            title = info.get('title', 'Unknown Title')
            author = info.get('uploader') or info.get('channel') or 'Online Creator'
            thumbnail = info.get('thumbnail') or ''
            duration = info.get('duration') or 0
            extractor = info.get('extractor_key') or 'Video'

            has_1080 = False
            has_720 = False
            for f in info.get('formats', []):
                h = f.get('height') or 0
                if h >= 1080: has_1080 = True
                if h >= 720: has_720 = True

            return {
                "success": True,
                "title": title,
                "author": author,
                "thumbnail": thumbnail,
                "duration": duration,
                "platform": extractor,
                "has_1080p": has_1080,
                "has_720p": has_720,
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
        postprocessors = [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }]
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
            
            if ext == 'mp3':
                base, _ = os.path.splitext(filename)
                target_file = base + ".mp3"
            elif ext == 'mp4' and not filename.endswith('.mp4'):
                base, _ = os.path.splitext(filename)
                target_file = base + ".mp4"
            else:
                target_file = filename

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
EOF

# 5. Create Systemd Service for Auto-start & Reliability
echo "🔄 [5/5] Configuring systemd background service..."
cat << 'EOF' > /etc/systemd/system/goinfi-downloader.service
[Unit]
Description=Goinfi Video Downloader Engine
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/goinfi-downloader
ExecStart=/opt/goinfi-downloader/venv/bin/uvicorn app:app --host 127.0.0.1 --port 8088 --workers 2
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable goinfi-downloader
systemctl restart goinfi-downloader

# 6. Configure Nginx for api.goinfi.biz
NGINX_CONF="/etc/nginx/sites-available/api.goinfi.biz"
cat << 'EOF' > "$NGINX_CONF"
server {
    listen 80;
    server_name api.goinfi.biz;

    client_max_body_size 1000M;

    location / {
        proxy_pass http://127.0.0.1:8088;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 600s;
        proxy_send_timeout 600s;
    }
}
EOF

ln -sf "$NGINX_CONF" /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

echo ""
echo "=========================================================="
echo "🎉 SUCCESS! Goinfi Video Engine is running on port 8088!"
echo "   Nginx configured for domain: api.goinfi.biz"
echo "   Service Status: ACTIVE & RUNNING"
echo "=========================================================="
systemctl status goinfi-downloader --no-pager
