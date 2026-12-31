"""
SSRF, Argument-Injection, CORS, Filename, and Rate-Limit Security Guards
for VideoDownloader4K FastAPI backend (server_app.py).
"""
from __future__ import annotations

import ipaddress
import re
import socket
import threading
import time
from collections import defaultdict, deque
from typing import Iterable
from urllib.parse import urlparse

ALLOWED_VIDEO_SOURCE_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "tiktok.com",
    "vt.tiktok.com",
    "vm.tiktok.com",
    "instagram.com",
    "facebook.com",
    "fb.watch",
    "vimeo.com",
    "dailymotion.com",
    "twitch.tv",
    "x.com",
    "twitter.com",
    "reddit.com",
)

ALLOWED_CDN_HOSTS = (
    "tikwm.com",
    "tiktokcdn.com",
    "tiktokcdn-us.com",
    "tiktokv.com",
    "akamaized.net",
    "cloudfront.net",
    "savenow.to",
    "oceansaver.in",
)

ALLOWED_FORMATS = frozenset({"mp3", "360", "480", "720", "1080", "4k"})

ALLOWED_CORS_ORIGINS = [
    "https://videodownloader4k.com",
    "https://www.videodownloader4k.com",
]


def host_matches_allowlist(host: str, allowlist: Iterable[str]) -> bool:
    clean = host.strip().lower().rstrip(".")
    if not clean or ".." in clean:
        return False
    for suffix in allowlist:
        s = suffix.lower().lstrip(".")
        if clean == s or clean.endswith("." + s):
            return True
    return False


def is_public_ip(ip_str: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return False

    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    return not (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def resolve_and_validate_host(host: str, port: int) -> str:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("Unable to resolve destination host.") from exc

    if not infos:
        raise ValueError("No DNS records returned for destination host.")

    resolved_ips: list[str] = []
    for info in infos:
        addr = info[4][0]
        # Strip IPv6 zone index if present
        addr_clean = addr.split("%", 1)[0]
        if not is_public_ip(addr_clean):
            raise ValueError("Destination resolves to a restricted or non-public network address.")
        resolved_ips.append(addr_clean)

    return resolved_ips[0]


def validate_external_url(
    raw_url: str,
    *,
    allowed_domains: Iterable[str],
    require_https: bool = False,
) -> tuple[str, str]:
    """
    Validates URL syntax, scheme, absence of embedded credentials/control chars/leading dashes,
    domain allowlist, port, and post-DNS public IP addresses.
    Returns (normalized_url, first_resolved_public_ip).
    """
    if not isinstance(raw_url, str):
        raise ValueError("URL must be a string.")
    url = raw_url.strip()
    if not url or len(url) > 2048:
        raise ValueError("URL length is invalid.")
    if url.startswith("-"):
        raise ValueError("Invalid URL prefix.")
    if re.search(r"[\x00-\x1f\x7f]", url):
        raise ValueError("URL contains invalid control characters.")

    parsed = urlparse(url)
    scheme = (parsed.scheme or "").lower()
    allowed_schemes = ("https",) if require_https else ("http", "https")
    if scheme not in allowed_schemes:
        raise ValueError("Unsupported URL scheme.")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Embedded URL credentials are not permitted.")

    host = (parsed.hostname or "").lower()
    if not host:
        raise ValueError("URL hostname is missing.")

    # Reject raw IP literals
    try:
        ipaddress.ip_address(host)
        raise ValueError("Direct IP address URLs are not permitted.")
    except ValueError as exc:
        if "Direct IP address URLs" in str(exc):
            raise

    port = parsed.port or (443 if scheme == "https" else 80)
    if port not in (80, 443):
        raise ValueError("Unsupported destination port.")

    if not host_matches_allowlist(host, allowed_domains):
        raise ValueError("URL domain is not on the supported allowlist.")

    resolved_ip = resolve_and_validate_host(host, port)
    return url, resolved_ip


def validate_format_option(fmt: str) -> str:
    clean = (fmt or "720").strip().lower()
    if clean not in ALLOWED_FORMATS:
        raise ValueError("Unsupported format option.")
    return clean


def sanitize_filename(name: str, default: str = "VideoDownloader4K_Video") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name or "")).strip("._-")
    if not cleaned:
        return default
    return cleaned[:80]


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                return False
            q.append(now)
            return True


import urllib.request


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Validates every HTTP redirect destination against SSRF allowlist & post-DNS public IP checks."""

    def __init__(self, allowed_domains: Iterable[str], require_https: bool = True) -> None:
        super().__init__()
        self.allowed_domains = tuple(allowed_domains)
        self.require_https = require_https

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_external_url(newurl, allowed_domains=self.allowed_domains, require_https=self.require_https)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def safe_urlopen(url: str, *, allowed_domains: Iterable[str], require_https: bool = True, timeout: int = 15):
    validate_external_url(url, allowed_domains=allowed_domains, require_https=require_https)
    opener = urllib.request.build_opener(SafeRedirectHandler(allowed_domains, require_https=require_https))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return opener.open(req, timeout=timeout)
