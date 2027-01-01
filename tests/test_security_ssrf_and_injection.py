"""
Security regression tests for VideoDownloader4K backend guards (SSRF, injection, rate limiting, CORS).
Runs completely offline using mocked DNS; FastAPI endpoint tests run when fastapi is installed.
"""
import unittest
from unittest.mock import patch

import security_guards

try:
    from fastapi.testclient import TestClient
    import server_app
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


class SecurityGuardsTestCase(unittest.TestCase):
    def test_rejects_loopback_and_private_ips(self):
        for bad_ip in ("127.0.0.1", "10.0.0.1", "172.16.0.5", "192.168.1.1", "169.254.169.254", "::1", "::ffff:127.0.0.1"):
            self.assertFalse(security_guards.is_public_ip(bad_ip), f"Should reject {bad_ip}")
        self.assertTrue(security_guards.is_public_ip("142.250.190.46"))

    def test_rejects_ssrf_schemes_ips_and_metadata(self):
        bad_urls = [
            "http://127.0.0.1:8088/health",
            "http://169.254.169.254/latest/meta-data/",
            "file:///etc/passwd",
            "gopher://127.0.0.1:6379/_INFO",
            "https://user:pass@youtube.com/watch?v=123",
            "https://youtube.com:8443/watch?v=123",
            "https://evil-ssrf.example.com/payload",
            "--exec=touch /tmp/pwned",
            "https://youtube.com/watch?v=1\x00evil",
        ]
        for u in bad_urls:
            with self.assertRaises(ValueError, msg=f"Expected rejection for {u}"):
                security_guards.validate_external_url(
                    u, allowed_domains=security_guards.ALLOWED_VIDEO_SOURCE_DOMAINS
                )

    def test_rejects_dns_rebinding_to_private_ip(self):
        with patch("security_guards.socket.getaddrinfo") as mock_dns:
            mock_dns.return_value = [(2, 1, 6, "", ("127.0.0.1", 443))]
            with self.assertRaises(ValueError):
                security_guards.validate_external_url(
                    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    allowed_domains=security_guards.ALLOWED_VIDEO_SOURCE_DOMAINS,
                )

    def test_allows_public_allowlisted_url(self):
        with patch("security_guards.socket.getaddrinfo") as mock_dns:
            mock_dns.return_value = [(2, 1, 6, "", ("142.250.190.46", 443))]
            norm_url, ip = security_guards.validate_external_url(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                allowed_domains=security_guards.ALLOWED_VIDEO_SOURCE_DOMAINS,
            )
            self.assertEqual(ip, "142.250.190.46")
            self.assertTrue(norm_url.startswith("https://www.youtube.com/"))

    def test_format_validation_rejects_flag_injection(self):
        for bad_fmt in ("720 --exec id", "mp4;rm -rf /", "../etc/passwd", "99999"):
            with self.assertRaises(ValueError):
                security_guards.validate_format_option(bad_fmt)
        self.assertEqual(security_guards.validate_format_option("1080"), "1080")
        self.assertEqual(security_guards.validate_format_option("mp3"), "mp3")

    def test_sanitize_filename_blocks_traversal(self):
        safe = security_guards.sanitize_filename("../../etc/passwd\r\nSet-Cookie: x=1")
        self.assertNotIn("/", safe)
        self.assertNotIn("..", safe)
        self.assertNotIn("\r", safe)

    def test_rejects_ipv6_ula_and_link_local(self):
        for bad_ip in ("fc00::1", "fd12:3456::1", "fe80::1", "::", "::ffff:169.254.169.254", "::ffff:10.0.0.1"):
            self.assertFalse(security_guards.is_public_ip(bad_ip), f"Should reject {bad_ip}")

    def test_rejects_redirect_or_untrusted_cdn_hosts(self):
        for bad_cdn in ("https://127.0.0.1/video.mp4", "http://tikwm.com/video.mp4", "https://evil.com/video.mp4"):
            with self.assertRaises(ValueError):
                security_guards.validate_external_url(
                    bad_cdn, allowed_domains=security_guards.ALLOWED_CDN_HOSTS, require_https=True
                )

    def test_safe_redirect_handler_blocks_internal_redirect(self):
        handler = security_guards.SafeRedirectHandler(security_guards.ALLOWED_CDN_HOSTS, require_https=True)
        for bad_target in ("http://127.0.0.1:8088/health", "https://169.254.169.254/latest", "https://evil.example.com/a.mp4"):
            with self.assertRaises(ValueError):
                handler.redirect_request(None, None, 302, "Found", {}, bad_target)

    def test_rate_limiter_enforces_429_threshold(self):
        limiter = security_guards.SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
        self.assertTrue(limiter.allow("1.2.3.4"))
        self.assertTrue(limiter.allow("1.2.3.4"))
        self.assertFalse(limiter.allow("1.2.3.4"))
        self.assertTrue(limiter.allow("5.6.7.8"))


@unittest.skipUnless(HAS_FASTAPI, "fastapi not installed in local Windows Python")
class FastApiEndpointSecurityTestCase(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server_app.app)

    def test_api_info_blocks_ssrf_and_does_not_leak_cors_wildcard(self):
        resp = self.client.get(
            "/info",
            params={"url": "http://127.0.0.1:8088/health"},
            headers={"Origin": "https://evil.example.com"},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertNotIn("access-control-allow-origin", {k.lower() for k in resp.headers.keys()})

    def test_api_allows_only_official_cors_origin(self):
        resp = self.client.get(
            "/health",
            headers={"Origin": "https://videodownloader4k.com"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("access-control-allow-origin"), "https://videodownloader4k.com")


    def test_ytdl_opts_enforces_protocol_and_resource_limits(self):
        opts = server_app.get_ytdl_opts()
        self.assertTrue(opts["noplaylist"])
        self.assertEqual(opts["max_filesize"], server_app.MAX_FILESIZE_BYTES)
        self.assertIn("-protocol_whitelist", opts["postprocessor_args"]["ffmpeg"])
        self.assertEqual(opts["postprocessor_args"]["ffmpeg"][1], "file,https,tcp,tls")

    def test_synthetic_download_and_temp_cleanup(self):
        import glob, tempfile
        class FakeYDL:
            def __init__(self, opts): self.opts = opts
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def extract_info(self, url, download=False):
                if download:
                    with open(self.opts["outtmpl"].replace("%(ext)s", "mp4"), "wb") as f:
                        f.write(b"SYNTHETIC_MP4_OK")
                return {"title": "Synthetic Test Video", "thumbnail": "", "duration": 12}

        before = set(glob.glob(tempfile.gettempdir() + "/vd4k_*"))
        with patch("security_guards.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("142.250.190.46", 443))]),              patch("server_app.yt_dlp.YoutubeDL", FakeYDL):
            resp = self.client.get("/download", params={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw", "format": "720"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, b"SYNTHETIC_MP4_OK")
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertIn("Synthetic_Test_Video.mp4", resp.headers.get("content-disposition", ""))
        after = set(glob.glob(tempfile.gettempdir() + "/vd4k_*"))
        self.assertEqual(before, after)

    def test_failed_download_cleans_up_temp_dir_and_releases_semaphore(self):
        import glob, tempfile
        class FailingYDL:
            def __init__(self, opts): self.opts = opts
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def extract_info(self, url, download=False):
                with open(self.opts["outtmpl"].replace("%(ext)s", "part"), "wb") as f:
                    f.write(b"PARTIAL")
                raise RuntimeError("Simulated yt-dlp failure")

        before = set(glob.glob(tempfile.gettempdir() + "/vd4k_*"))
        with patch("security_guards.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("142.250.190.46", 443))]),              patch("server_app.yt_dlp.YoutubeDL", FailingYDL):
            resp = self.client.get("/download", params={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw", "format": "720"})
        self.assertEqual(resp.status_code, 400)
        after = set(glob.glob(tempfile.gettempdir() + "/vd4k_*"))
        self.assertEqual(before, after)
        # Semaphore must still be acquirable 3 times
        for _ in range(3):
            self.assertTrue(server_app.DOWNLOAD_SEMAPHORE.acquire(blocking=False))
        for _ in range(3):
            server_app.DOWNLOAD_SEMAPHORE.release()

    def test_oversized_download_rejected_413_and_cleaned_up(self):
        import glob, tempfile
        class BigYDL:
            def __init__(self, opts): self.opts = opts
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def extract_info(self, url, download=False):
                with open(self.opts["outtmpl"].replace("%(ext)s", "mp4"), "wb") as f:
                    f.write(b"X")
                return {"title": "Too Big", "thumbnail": "", "duration": 12}

        before = set(glob.glob(tempfile.gettempdir() + "/vd4k_*"))
        with patch("security_guards.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("142.250.190.46", 443))]),              patch("server_app.yt_dlp.YoutubeDL", BigYDL),              patch("server_app.os.path.getsize", return_value=server_app.MAX_FILESIZE_BYTES + 1):
            resp = self.client.get("/download", params={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw", "format": "720"})
        self.assertEqual(resp.status_code, 413)
        self.assertEqual(before, set(glob.glob(tempfile.gettempdir() + "/vd4k_*")))

    def test_concurrency_limit_returns_429(self):
        for _ in range(3):
            self.assertTrue(server_app.DOWNLOAD_SEMAPHORE.acquire(blocking=False))
        try:
            with patch("security_guards.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("142.250.190.46", 443))]):
                resp = self.client.get("/download", params={"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw", "format": "720"})
            self.assertEqual(resp.status_code, 429)
        finally:
            for _ in range(3):
                server_app.DOWNLOAD_SEMAPHORE.release()

    def test_allowed_extractors_include_facebook_reel_and_exclude_generic(self):
        opts = server_app.get_ytdl_opts()
        allowed = [x.lower() for x in opts["allowed_extractors"]]
        self.assertIn("facebook:reel", allowed)
        self.assertIn("facebookreel", allowed)
        self.assertIn("facebook", allowed)
        self.assertIn("instagram", allowed)
        self.assertIn("tiktok", allowed)
        self.assertIn("youtube", allowed)
        self.assertNotIn("generic", allowed)

    def test_error_classification_returns_safe_categories(self):
        code, key, _ = server_app._classify_extraction_error(Exception("Login required to view this video"))
        self.assertEqual(code, 403)
        self.assertEqual(key, "PRIVATE_OR_RESTRICTED")

        code2, key2, _ = server_app._classify_extraction_error(Exception("No suitable extractor found"))
        self.assertEqual(code2, 400)
        self.assertEqual(key2, "UNSUPPORTED_PLATFORM")

        code3, key3, _ = server_app._classify_extraction_error(TimeoutError("timed out"))
        self.assertEqual(code3, 504)
        self.assertEqual(key3, "NETWORK_TIMEOUT")


if __name__ == "__main__":
    unittest.main()
