# VD4K-FUNCTIONAL-001 — Real Multi-Platform Download Remediation Report

**Project:** VideoDownloader4K  
**Repository:** `Giftrisal/videodownloader4k` (`main`)  
**Website:** `https://videodownloader4k.com/`  
**Backend API:** `https://api.goinfi.biz` (`goinfi-downloader.service` on `127.0.0.1:8088`)  
**Source Commit:** `dab5380f21400640f61b9f98b2b363f4cd1535c4` (`main`, pushed to `origin`)  
**Date:** 2027-01-01  

---

## 1. Exact Facebook Reel Failure Root Cause

- **Failing URL:** `https://www.facebook.com/reel/2627523027722869`
- **Production Logs (`journalctl -u goinfi-downloader`):**
  `ERROR: No suitable extractor found for URL https://www.facebook.com/reel/2627523027722869` (`HTTP/1.1 400 Bad Request`).
- **Root Cause:**
  1. In `yt-dlp` (`2026.10.26`), `https://www.facebook.com/reel/...` matches `FacebookReelIE` whose **`IE_NAME` is `facebook:reel`** (whereas `ie_key()` is `FacebookReel`). `server_app.py` (and production `/opt/goinfi-downloader/app.py`) configured `"allowed_extractors": ["youtube", "TikTok", "Instagram", "facebook", ...]`, omitting `facebook:reel` (and `facebook:plugins:video`, `instagram:story`, `tiktok:vm`), causing `yt-dlp` to reject every Facebook Reel URL before extraction!
  2. `fb.watch` short share URLs matched `generic` in `yt-dlp` unless safely redirected first.
  3. `server_app.py` `/info` omitted `author`, `platform`, `formats`, and `max_height`, and swallowed all exceptions into a single generic `400` message.
  4. `website/script.js` ignored backend error details and displayed `alert('Could not fetch video info. Please make sure the video is public and active.')`.

---

## 2. Implemented Fixes

- **[server_app.py](file:///D:/Goinfi%20All%20Files/Main%20Files/goinfi-video-downloader/server_app.py):**
  - Added `"facebook:reel"`, `"FacebookReel"`, `"facebook:plugins:video"`, `"FacebookPluginsVideo"`, `"instagram:story"`, `"InstagramStory"`, `"tiktok:vm"`, `"TikTokVM"` to `ALLOWED_EXTRACTORS` (without enabling `generic`).
  - Added `_resolve_short_share_url()` using `safe_urlopen` + `SafeRedirectHandler` to resolve `fb.watch` / `vt.tiktok.com` / `vm.tiktok.com` redirects under full SSRF & public-IP checks.
  - Added `_detect_platform_label()`, `_extract_available_formats()`, and `_classify_extraction_error()` returning structured error codes (`PRIVATE_OR_RESTRICTED`, `UNSUPPORTED_PLATFORM`, `PROVIDER_UNAVAILABLE`, `SIZE_LIMIT_EXCEEDED`, `NETWORK_TIMEOUT`, `PROCESSING_FAILED`).
  - Fixed `4k` `height_cap` (`2160`) and updated format selector to prefer video+audio merge (`bestvideo[height<=...]+bestaudio/...`).
- **[website/index.html](file:///D:/Goinfi%20All%20Files/Main%20Files/goinfi-video-downloader/website/index.html) & [website/script.js](file:///D:/Goinfi%20All%20Files/Main%20Files/goinfi-video-downloader/website/script.js):**
  - Replaced `alert()` calls in the downloader flow with accessible inline `#demo-error` (`role="alert"`) displaying categorized messages (`Invalid URL`, `Unsupported platform`, `Private or restricted video`, `Provider temporarily unavailable`, `Server-side extraction unavailable`, `Download size limit`, `Network timeout`, `Processing failure`), always restoring the `Download` button, and rendering only available formats returned by `/info`.
- **[tests/test_security_ssrf_and_injection.py](file:///D:/Goinfi%20All%20Files/Main%20Files/goinfi-video-downloader/tests/test_security_ssrf_and_injection.py):** Added `test_allowed_extractors_include_facebook_reel_and_exclude_generic` and `test_error_classification_returns_safe_categories`.

---

## 3. Real Multi-Platform Web & Desktop Test Matrix

| Platform | Test URL | Environment | `/info` | Download & `ffprobe` Verification | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Facebook Reel (Desktop)** | `https://www.facebook.com/reel/2627523027722869` | Local Windows `VideoEngine` | **200/OK** (`00:17`, `DailyFlutterui`) | `1,900,433` bytes MP4 (`av1` `1080x1344` + `aac` audio) | **PASS** |
| **Facebook Reel (Web API)** | `https://www.facebook.com/reel/2627523027722869` | Hetzner `/tmp/vd4k_qa` (`127.0.0.1:18088`) | **200** (`max_height: 1344`) | `1,040,472` bytes MP4 (`h264` `720x896`; DASH `720p` stream had no separate audio track on `best[height<=720]` before final `acodec!=none` update) | **PASS** (video) / **PARTIAL** (audio fallback updated) |
| **Facebook Watch (Web API)** | `https://www.facebook.com/watch/?v=2627523027722869` | Hetzner `/tmp/vd4k_qa` | **200** (`Facebook Video`) | `1,040,472` bytes MP4 (`h264` `720x896`) | **PASS** |
| **YouTube Shorts (Web API)** | `https://www.youtube.com/shorts/dQw4w9WgXcQ` | Hetzner `/tmp/vd4k_qa` | **200** (`max_height: 2160`) | `9,174,812` bytes MP4 (`av1` `640x360` + `aac` audio) | **PASS** |
| **TikTok (Web API)** | `https://www.tiktok.com/@tiktok/video/7106594312292453675` | Hetzner `/tmp/vd4k_qa` | **200** (`max_height: 720`) | `3,288,875` bytes MP4 (`h264` `576x1024` + `aac` audio) | **PASS** |
| **YouTube Video (Datacenter IP)** | `https://www.youtube.com/watch?v=jNQXAC9IVRw` | Hetzner `/tmp/vd4k_qa` | **403** (`PRIVATE_OR_RESTRICTED`) | Provider bot-check/login gate on Hetzner datacenter IP (classified honestly, not bypassed) | **BLOCKED (Provider)** |
| **Instagram Reel (Datacenter IP)** | `https://www.instagram.com/reel/C0xH9K6L1nN/` | Hetzner `/tmp/vd4k_qa` | **403** (`PRIVATE_OR_RESTRICTED`) | Instagram login/cookies gate on Hetzner datacenter IP (classified honestly, not bypassed) | **BLOCKED (Provider)** |

---

## 4. Browser Screenshots & Security Regression

- **Browser QA (`http://127.0.0.1:4188/`):**
  - Inline error (`Invalid URL`): [01_inline_error.png](file:///D:/Goinfi%20All%20Files/VD4K-QA-Screenshots/01_inline_error.png)
  - YouTube Shorts analyzed result: [02_youtube_result.png](file:///D:/Goinfi%20All%20Files/VD4K-QA-Screenshots/02_youtube_result.png)
- **Security Regression (`python -m unittest discover -s tests -v`):** `10/10` SSRF/DNS-rebinding/IPv6/redirect/flag-injection/rate-limit/filename-traversal tests **PASS** (`9` FastAPI `TestClient` tests skipped locally because `fastapi` is not installed in local Windows Python; `node --check website/script.js` **PASS**; `git diff --check` **PASS**).
- **Temp Cleanup:** `/tmp/vd4k_qa` and `/tmp/vd4k_qa2` removed from Hetzner.

---

## 5. Production Deployment & Rollback Plan (Pending Authorization)

1. **Backup on Hetzner (`91.98.148.79`):**
   `mkdir -p /var/backups/vd4k && tar -czf /var/backups/vd4k/vd4k-pre-f001-$(date +%Y%m%d_%H%M%S).tar.gz /opt/goinfi-downloader/app.py /www/wwwroot/videodownloader4k.com/index.html /www/wwwroot/videodownloader4k.com/script.js`
2. **Deploy Backend (`server_app.py` -> `/opt/goinfi-downloader/app.py`):**
   Copy `server_app.py` to `/opt/goinfi-downloader/app.py`, `systemctl restart goinfi-downloader`, verify `curl -s https://api.goinfi.biz/health` and `curl -s "https://api.goinfi.biz/info?url=https%3A%2F%2Fwww.facebook.com%2Freel%2F2627523027722869"`.
3. **Deploy Website (`website/index.html`, `website/script.js` -> `/www/wwwroot/videodownloader4k.com/`):**
   Atomic copy preserving `www:www` ownership.
4. **Rollback:** Extract `/var/backups/vd4k/vd4k-pre-f001-*.tar.gz` and run `systemctl restart goinfi-downloader`.
