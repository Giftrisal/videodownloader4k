document.addEventListener('DOMContentLoaded', () => {
  // 1. FAQ Accordion Logic
  const faqItems = document.querySelectorAll('.faq-item');
  faqItems.forEach(item => {
    const questionBtn = item.querySelector('.faq-question');
    questionBtn.addEventListener('click', () => {
      const isActive = item.classList.contains('active');
      faqItems.forEach(i => i.classList.remove('active'));
      if (!isActive) {
        item.classList.add('active');
      }
    });
  });

  // 2. Dedicated Private Engine (Hetzner Cloud VPS)
  const HETZNER_API = 'https://api.goinfi.biz';

  const demoBtn = document.getElementById('demo-btn');
  const demoUrlInput = document.getElementById('demo-url');
  const demoResult = document.getElementById('demo-result');
  const demoError = document.getElementById('demo-error');
  const demoImg = document.getElementById('demo-img');
  const demoTitle = document.getElementById('demo-title');
  const demoChannel = document.getElementById('demo-channel');
  const demoPlatform = document.getElementById('demo-platform');
  const demoQuality = document.getElementById('demo-quality');
  const downloadActions = document.getElementById('download-actions');
  const DEFAULT_BTN_HTML = '<span>Download</span>';

  const SUPPORTED_DOMAINS = [
    'youtube.com', 'youtu.be', 'tiktok.com', 'vt.tiktok.com', 'vm.tiktok.com',
    'instagram.com', 'facebook.com', 'fb.watch', 'vimeo.com', 'dailymotion.com',
    'twitch.tv', 'x.com', 'twitter.com', 'reddit.com'
  ];

  function isSupportedDomain(hostname) {
    const h = (hostname || '').toLowerCase().replace(/\.$/, '');
    return SUPPORTED_DOMAINS.some((d) => h === d || h.endsWith('.' + d));
  }

  function clearInlineError() {
    if (!demoError) return;
    demoError.style.display = 'none';
    demoError.classList.add('hidden');
    demoError.textContent = '';
  }

  function showInlineError(category, message, offerDesktopApp = false) {
    if (!demoError) return;
    demoError.textContent = '';
    const titleEl = document.createElement('strong');
    titleEl.textContent = `${category}: `;
    demoError.appendChild(titleEl);
    demoError.appendChild(document.createTextNode(message));
    if (offerDesktopApp) {
      const wrap = document.createElement('div');
      wrap.style.marginTop = '8px';
      const a = document.createElement('a');
      a.href = 'VideoDownloader4K_Setup.exe?v=2.2';
      a.style.cssText = 'color:#0276DB;font-weight:600;text-decoration:underline;';
      a.textContent = 'You can also try the Windows Desktop App';
      wrap.appendChild(a);
      demoError.appendChild(wrap);
    }
    demoError.classList.remove('hidden');
    demoError.style.display = 'block';
  }

  function restoreAnalyzeBtn() {
    demoBtn.disabled = false;
    demoBtn.innerHTML = DEFAULT_BTN_HTML;
  }

  demoUrlInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      demoBtn.click();
    }
  });

  demoBtn.addEventListener('click', async () => {
    const rawUrl = demoUrlInput.value.trim();
    clearInlineError();
    if (!rawUrl) {
      showInlineError('Invalid URL', 'Please paste a valid public video link (YouTube, TikTok, Instagram, or Facebook).');
      demoUrlInput.focus();
      return;
    }

    let parsedInputUrl;
    try {
      parsedInputUrl = new URL(rawUrl);
      if (parsedInputUrl.protocol !== 'http:' && parsedInputUrl.protocol !== 'https:') {
        throw new Error('scheme');
      }
    } catch (_) {
      showInlineError('Invalid URL', 'Please enter a full http:// or https:// video URL.');
      demoUrlInput.focus();
      return;
    }

    if (!isSupportedDomain(parsedInputUrl.hostname)) {
      showInlineError('Unsupported platform', 'This platform domain is not supported by the web downloader.');
      demoUrlInput.focus();
      return;
    }

    demoBtn.disabled = true;
    demoBtn.innerHTML = '<span>Analyzing...</span>';
    demoResult.classList.add('hidden');
    downloadActions.innerHTML = '';

    const u = rawUrl.toLowerCase();
    const isYouTube = u.includes('youtube.com') || u.includes('youtu.be');
    const isTikTok = u.includes('tiktok.com') || u.includes('douyin.com');

    try {
      // =======================================================================
      // 1. INSTANT YOUTUBE ANALYZER (Under 0.3s - Just like Y2Mate / SaveFrom)
      // =======================================================================
      if (isYouTube) {
        const ytMatch = rawUrl.match(/(?:youtu\.be\/|youtube\.com\/(?:embed\/|v\/|watch\?v=|shorts\/|live\/))([a-zA-Z0-9_-]{11})/);
        if (!ytMatch) {
          showInlineError('Invalid URL', 'That YouTube link does not contain a valid video ID.');
          return;
        }

        const videoId = ytMatch[1];
        const thumbUrl = `https://i.ytimg.com/vi/${videoId}/hqdefault.jpg`;
        let videoTitle = 'YouTube Video';
        let channelName = 'YouTube Creator';

        // Fast parallel metadata fetch via official YouTube oEmbed API (takes 0.2s)
        try {
          const res = await fetch(`https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=${videoId}&format=json`);
          if (res.ok) {
            const data = await res.json();
            videoTitle = data.title || videoTitle;
            channelName = data.author_name || channelName;
          }
        } catch (_) {}

        demoPlatform.textContent = 'YouTube 4K & Shorts';
        if (demoQuality) demoQuality.textContent = 'Highest 4K 60fps / 1080p / MP3';
        demoTitle.textContent = videoTitle;
        demoChannel.textContent = channelName;
        demoImg.src = thumbUrl;

        downloadActions.innerHTML = `
          <div style="background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 14px; padding: 18px 20px; width: 100%; text-align: center; margin-bottom: 12px;">
            <div style="font-size: 16px; font-weight: 700; color: #0F172A; margin-bottom: 6px;">
              ⚡ Online YouTube Download (Zero Wait)
            </div>
            <p style="font-size: 13px; color: #475569; margin: 0 0 14px 0; line-height: 1.5;">
              Choose a format to download directly in your browser, or use the Desktop App for 4K &amp; playlists:
            </p>

            <div style="display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; margin-bottom: 12px;">
              <button type="button" class="btn-web-dl video yt-web-dl" data-format="1080" style="font-size: 13px; padding: 10px 16px; cursor: pointer;">
                <span>⬇️ MP4 1080p HD</span>
              </button>
              <button type="button" class="btn-web-dl video yt-web-dl" data-format="720" style="font-size: 13px; padding: 10px 16px; cursor: pointer;">
                <span>⬇️ MP4 720p</span>
              </button>
              <button type="button" class="btn-web-dl audio yt-web-dl" data-format="mp3" style="font-size: 13px; padding: 10px 16px; cursor: pointer;">
                <span>🎵 MP3 Audio</span>
              </button>
            </div>

            <div id="yt-web-status" style="display:none; font-size: 13px; color: #0F172A; margin-bottom: 12px; padding: 10px; background: #E2E8F0; border-radius: 8px;"></div>

            <div style="display: flex; flex-direction: column; gap: 8px; align-items: center; justify-content: center; border-top: 1px solid rgba(148, 163, 184, 0.15); padding-top: 12px;">
              <a href="goinfi://download?url=${encodeURIComponent(rawUrl)}" id="btn-open-installed-app" class="btn-web-dl" style="font-size: 14px; padding: 11px 22px; background: linear-gradient(135deg, #10b981, #059669); color: #fff; font-weight: 700; border-radius: 10px; display: inline-flex; align-items: center; gap: 8px; text-decoration: none; width: 100%; max-width: 380px; justify-content: center;">
                <span>🚀 4K / Playlist? Open in Desktop App</span>
              </a>
              <a href="VideoDownloader4K_Setup.exe?v=2.2" class="btn-web-dl app-promo" style="font-size: 13px; padding: 9px 18px; background: linear-gradient(135deg, #6366f1, #a855f7); color: #fff; font-weight: 600; border-radius: 10px; display: inline-flex; align-items: center; gap: 8px; text-decoration: none; width: 100%; max-width: 380px; justify-content: center;">
                <span>📥 Download Free Windows App (.exe)</span>
              </a>
            </div>
          </div>
        `;

        demoResult.classList.remove('hidden');

        // Bind Online YouTube Download buttons via api.php (0% Hetzner / video bandwidth load)
        const ytStatusEl = document.getElementById('yt-web-status');
        document.querySelectorAll('.yt-web-dl').forEach((btn) => {
          btn.addEventListener('click', async () => {
            const fmt = btn.getAttribute('data-format') || '720';
            document.querySelectorAll('.yt-web-dl').forEach(b => b.disabled = true);
            ytStatusEl.style.display = 'block';
            ytStatusEl.innerHTML = '⏳ Preparing your download link...';

            try {
              const initRes = await fetch(`api.php?action=init&url=${encodeURIComponent(rawUrl)}&format=${encodeURIComponent(fmt)}`);
              const initJson = await initRes.json();
              if (!initJson || !initJson.success || !initJson.id) {
                throw new Error(initJson?.message || initJson?.error || 'Service is temporarily busy. Please try the Desktop App.');
              }

              if (initJson.direct_download_url) {
                let safeHref = '';
                try {
                  const u = new URL(initJson.direct_download_url, window.location.origin);
                  if (u.protocol === 'https:') safeHref = u.href;
                } catch {}
                ytStatusEl.textContent = '';
                if (safeHref) {
                  const a = document.createElement('a');
                  a.href = safeHref;
                  a.target = '_blank';
                  a.rel = 'noopener noreferrer';
                  a.style.cssText = 'color:#059669;font-weight:700;text-decoration:underline;';
                  a.textContent = '✅ Ready! Click here if download does not start automatically';
                  ytStatusEl.appendChild(a);
                  window.open(safeHref, '_blank', 'noopener,noreferrer');
                } else {
                  ytStatusEl.textContent = '⚠️ Invalid download link returned. Please try again.';
                }
                return;
              }

              let done = false;
              for (let attempt = 0; attempt < 30; attempt++) {
                await new Promise(r => setTimeout(r, 1500));
                const progUrl = `api.php?action=progress&id=${encodeURIComponent(initJson.id)}&poll_url=${encodeURIComponent(initJson.progress_url || '')}`;
                const pRes = await fetch(progUrl);
                const pJson = await pRes.json();
                if (pJson && pJson.success) {
                  const pct = pJson.progress || 0;
                  ytStatusEl.innerHTML = `⏳ Converting (${pct}%)...`;
                  if (pJson.completed && pJson.download_url) {
                    let safeHref = '';
                    try {
                      const u = new URL(pJson.download_url, window.location.origin);
                      if (u.protocol === 'https:') safeHref = u.href;
                    } catch {}
                    ytStatusEl.textContent = '';
                    if (safeHref) {
                      const a = document.createElement('a');
                      a.href = safeHref;
                      a.target = '_blank';
                      a.rel = 'noopener noreferrer';
                      a.style.cssText = 'color:#059669;font-weight:700;text-decoration:underline;';
                      a.textContent = '✅ Ready! Click here if download does not start automatically';
                      ytStatusEl.appendChild(a);
                      window.open(safeHref, '_blank', 'noopener,noreferrer');
                    } else {
                      ytStatusEl.textContent = '⚠️ Invalid download link returned. Please try again.';
                    }
                    done = true;
                    break;
                  }
                }
              }
              if (!done) {
                ytStatusEl.innerHTML = '⚠️ Conversion timed out. Please try 720p or use the Windows App above.';
              }
            } catch (e) {
              ytStatusEl.textContent = `⚠️ ${(e && e.message) ? e.message : 'Conversion busy. Try again or use the Windows App above.'}`;
            } finally {
              document.querySelectorAll('.yt-web-dl').forEach(b => b.disabled = false);
            }
          });
        });

        // Smart handler for the Open button
        const openBtn = document.getElementById('btn-open-installed-app');
        if (openBtn) {
          openBtn.addEventListener('click', function() {
            let appDetected = false;
            const timer = setTimeout(() => {
              if (!appDetected) {
                if (confirm('It looks like Desktop App is not open or installed on your PC.\n\nWould you like to download the free setup installer?')) {
                  window.location.href = 'VideoDownloader4K_Setup.exe?v=2.2';
                }
              }
            }, 2500);

            window.addEventListener('blur', () => {
              appDetected = true;
              clearTimeout(timer);
            }, { once: true });
          });
        }

        demoBtn.disabled = false;
        demoBtn.innerHTML = '<span>⚡ Download Video</span>';
        return;
      }

      // =======================================================================
      // 2. INSTANT TIKTOK ANALYZER (Under 0.5s - Clean HD No Watermark)
      // =======================================================================
      if (isTikTok) {
        try {
          const res = await fetch(`https://tikwm.com/api/?url=${encodeURIComponent(rawUrl)}&hd=1`);
          if (res.ok) {
            const json = await res.json();
            if (json && json.data) {
              const d = json.data;
              demoPlatform.textContent = 'TikTok (No Watermark)';
              if (demoQuality) demoQuality.textContent = 'Clean HD MP4 / MP3';
              demoTitle.textContent = d.title || 'TikTok Video';
              demoChannel.textContent = d.author?.nickname ? `@${d.author.nickname}` : '@tiktok_creator';
              demoImg.src = d.cover || d.origin_cover || '';

              downloadActions.innerHTML = `
                <a href="${HETZNER_API}/download?url=${encodeURIComponent(rawUrl)}&format=720" class="btn-web-dl video" style="font-size: 14px; padding: 12px 20px; text-decoration: none; display: inline-flex; align-items: center; justify-content: center;">
                  <span>⬇️ Direct Download MP4 (Clean HD)</span>
                </a>
                <a href="${HETZNER_API}/download?url=${encodeURIComponent(rawUrl)}&format=mp3" class="btn-web-dl audio" style="font-size: 14px; padding: 12px 20px; text-decoration: none; display: inline-flex; align-items: center; justify-content: center;">
                  <span>🎵 Direct Download MP3 Audio</span>
                </a>
                <a href="VideoDownloader4K_Setup.exe?v=2.2" class="btn-web-dl app-promo" style="font-size: 14px; padding: 12px 20px; text-decoration: none; display: inline-flex; align-items: center; justify-content: center;">
                  <span>⚡ Desktop App</span>
                </a>
              `;

              demoResult.classList.remove('hidden');
              demoBtn.disabled = false;
              demoBtn.innerHTML = '<span>⚡ Download Video</span>';
              return;
            }
          }
        } catch (_) {}
      }

      // =======================================================================
      // 3. GENERAL / FACEBOOK / INSTAGRAM (Via Private Hetzner Core)
      // =======================================================================
      let videoInfo = null;
      let errCategory = 'Server-side extraction unavailable';
      let errMessage = 'Could not extract video info from this link.';
      let offerDesktop = true;

      try {
        const infoRes = await fetch(`${HETZNER_API}/info?url=${encodeURIComponent(rawUrl)}`, { cache: 'no-store' });
        const infoJson = await infoRes.json();
        if (infoRes.ok && infoJson && infoJson.success) {
          videoInfo = infoJson;
        } else {
          const detailObj = infoJson && infoJson.detail && typeof infoJson.detail === 'object' ? infoJson.detail : null;
          const code = detailObj ? detailObj.code : '';
          const msg = detailObj ? detailObj.message : (typeof infoJson?.detail === 'string' ? infoJson.detail : '');
          if (code === 'PRIVATE_OR_RESTRICTED' || infoRes.status === 403) {
            errCategory = 'Private or restricted video';
          } else if (code === 'UNSUPPORTED_PLATFORM') {
            errCategory = 'Unsupported platform';
            offerDesktop = false;
          } else if (code === 'PROVIDER_UNAVAILABLE' || infoRes.status === 429) {
            errCategory = 'Provider temporarily unavailable';
          } else if (code === 'SIZE_LIMIT_EXCEEDED' || infoRes.status === 413) {
            errCategory = 'Download size limit';
          } else if (code === 'NETWORK_TIMEOUT' || infoRes.status === 504) {
            errCategory = 'Network timeout';
          } else if (code === 'PROCESSING_FAILED') {
            errCategory = 'Processing failure';
          } else if (infoRes.status === 400 && msg && /domain|url|allowlist/i.test(msg)) {
            errCategory = 'Unsupported platform';
            offerDesktop = false;
          }
          if (msg) errMessage = msg;
        }
      } catch (_) {
        errCategory = 'Network timeout';
        errMessage = 'Unable to reach the extraction server. Please try again shortly.';
      }

      if (videoInfo) {
        demoPlatform.textContent = videoInfo.platform || 'Online Video';
        const maxH = Number(videoInfo.max_height || 0);
        if (demoQuality) {
          demoQuality.textContent = maxH >= 2160 ? 'Up to 4K' : maxH >= 1080 ? 'Up to 1080p HD' : maxH >= 720 ? 'Up to 720p HD' : 'MP4 / MP3';
        }
        demoTitle.textContent = videoInfo.title || 'Video';
        demoChannel.textContent = videoInfo.author || 'Public Creator';
        demoImg.src = videoInfo.thumbnail || '';

        const formats = Array.isArray(videoInfo.formats) && videoInfo.formats.length > 0 ? videoInfo.formats : ['720', 'mp3'];
        const buttons = [];
        for (const fmt of formats) {
          if (fmt === 'mp3') {
            buttons.push(`
              <a href="${HETZNER_API}/download?url=${encodeURIComponent(rawUrl)}&format=mp3" class="btn-web-dl audio" style="font-size: 14px; padding: 12px 20px; text-decoration: none; display: inline-flex; align-items: center; justify-content: center;">
                <span>🎵 Direct Download MP3</span>
              </a>
            `);
          } else {
            const label = fmt === '4k' ? '4K MP4' : `${fmt}p MP4`;
            buttons.push(`
              <a href="${HETZNER_API}/download?url=${encodeURIComponent(rawUrl)}&format=${encodeURIComponent(fmt)}" class="btn-web-dl video" style="font-size: 14px; padding: 12px 20px; text-decoration: none; display: inline-flex; align-items: center; justify-content: center;">
                <span>⬇️ Download ${label}</span>
              </a>
            `);
          }
        }
        buttons.push(`
          <a href="VideoDownloader4K_Setup.exe?v=2.2" class="btn-web-dl app-promo" style="font-size: 14px; padding: 12px 20px; text-decoration: none; display: inline-flex; align-items: center; justify-content: center;">
            <span>⚡ Windows App</span>
          </a>
        `);
        downloadActions.innerHTML = buttons.join('');

        demoResult.classList.remove('hidden');
        return;
      }

      showInlineError(errCategory, errMessage, offerDesktop);
    } catch (err) {
      showInlineError('Processing failure', 'Error analyzing video. Please check the URL and try again.', true);
    } finally {
      restoreAnalyzeBtn();
    }
  });
});



// Mac (.dmg) button handler: downloads if uploaded, else shows clear status
document.addEventListener('DOMContentLoaded', () => {
  const macBtn = document.getElementById('mac-dl-btn');
  if (macBtn) {
    macBtn.addEventListener('click', async (e) => {
      e.preventDefault();
      try {
        const res = await fetch('VideoDownloader4K_Mac_Setup.dmg', { method: 'HEAD' });
        if (res.ok) {
          window.location.href = 'VideoDownloader4K_Mac_Setup.dmg';
          return;
        }
      } catch (_) {}
      alert('macOS (.dmg) installer build is being finalized via GitHub Actions. Meanwhile, you can use the Online Web Downloader directly in Safari above!');
    });
  }
});

