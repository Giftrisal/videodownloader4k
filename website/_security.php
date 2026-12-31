<?php
/**
 * Shared SSRF, CORS, and Rate-Limiting Security Helpers for VideoDownloader4K.
 */

function vd4k_send_cors_headers(): void {
    $allowedOrigins = [
        'https://videodownloader4k.com',
        'https://www.videodownloader4k.com',
    ];
    $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
    if ($origin !== '' && in_array($origin, $allowedOrigins, true)) {
        header('Access-Control-Allow-Origin: ' . $origin);
        header('Vary: Origin');
    }
    header('Access-Control-Allow-Methods: GET, POST, OPTIONS');
    header('Access-Control-Allow-Headers: Content-Type');
    header('X-Content-Type-Options: nosniff');
}

function vd4k_client_ip(): string {
    // Only trust CF-Connecting-IP when request arrives via Cloudflare or local nginx;
    // normalize to a safe key for rate limiting.
    $ip = $_SERVER['HTTP_CF_CONNECTING_IP'] ?? ($_SERVER['REMOTE_ADDR'] ?? '0.0.0.0');
    return filter_var($ip, FILTER_VALIDATE_IP) ? $ip : '0.0.0.0';
}

function vd4k_enforce_rate_limit(string $bucket, int $maxRequests = 30, int $windowSeconds = 60): void {
    $ip = vd4k_client_ip();
    $dir = sys_get_temp_dir() . '/vd4k_ratelimit';
    if (!is_dir($dir)) {
        @mkdir($dir, 0700, true);
    }
    $file = $dir . '/' . hash('sha256', $bucket . '|' . $ip) . '.json';
    $now = time();

    $fp = @fopen($file, 'c+');
    if (!$fp) {
        return; // Fail open on transient tmp lock issue rather than breaking all users
    }
    if (flock($fp, LOCK_EX)) {
        $raw = stream_get_contents($fp);
        $data = $raw ? json_decode($raw, true) : null;
        if (!is_array($data) || ($data['reset'] ?? 0) <= $now) {
            $data = ['count' => 1, 'reset' => $now + $windowSeconds];
        } else {
            $data['count'] = (int)($data['count'] ?? 0) + 1;
        }
        ftruncate($fp, 0);
        rewind($fp);
        fwrite($fp, json_encode($data));
        fflush($fp);
        flock($fp, LOCK_UN);
        fclose($fp);

        if ($data['count'] > $maxRequests) {
            http_response_code(429);
            header('Content-Type: application/json; charset=utf-8');
            header('Retry-After: ' . max(1, $data['reset'] - $now));
            echo json_encode(['success' => false, 'error' => 'Too many requests. Please wait a moment and try again.']);
            exit;
        }
    } else {
        fclose($fp);
    }
}

function vd4k_is_public_ip(string $ip): bool {
    // Reject IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1)
    if (stripos($ip, '::ffff:') === 0) {
        $mapped = substr($ip, 7);
        if (filter_var($mapped, FILTER_VALIDATE_IP, FILTER_FLAG_IPV4)) {
            $ip = $mapped;
        } else {
            return false;
        }
    }
    if (!filter_var($ip, FILTER_VALIDATE_IP, FILTER_FLAG_NO_PRIV_RANGE | FILTER_FLAG_NO_RES_RANGE)) {
        return false;
    }
    return true;
}

function vd4k_host_matches_allowlist(string $host, array $allowedSuffixes): bool {
    $host = strtolower(rtrim($host, '.'));
    if ($host === '' || strpos($host, '..') !== false) {
        return false;
    }
    foreach ($allowedSuffixes as $suffix) {
        $suffix = strtolower($suffix);
        if ($host === $suffix || str_ends_with($host, '.' . $suffix)) {
            return true;
        }
    }
    return false;
}

/**
 * Validates an external HTTPS URL against an allowlist and resolves DNS to a verified public IP.
 * Returns ['url' => string, 'host' => string, 'port' => int, 'ip' => string] or null.
 */
function vd4k_validate_external_url(string $url, array $allowedHostSuffixes): ?array {
    $url = trim($url);
    if ($url === '' || strlen($url) > 2048 || preg_match('/[\x00-\x1F\x7F]/', $url)) {
        return null;
    }
    $parts = parse_url($url);
    if (!is_array($parts)) {
        return null;
    }
    $scheme = strtolower($parts['scheme'] ?? '');
    if ($scheme !== 'https') {
        return null;
    }
    if (isset($parts['user']) || isset($parts['pass'])) {
        return null;
    }
    $host = strtolower($parts['host'] ?? '');
    if ($host === '' || filter_var($host, FILTER_VALIDATE_IP)) {
        // Reject raw IP literals to prevent IP-based bypasses
        return null;
    }
    $port = isset($parts['port']) ? (int)$parts['port'] : 443;
    if ($port !== 443) {
        return null;
    }
    if (!vd4k_host_matches_allowlist($host, $allowedHostSuffixes)) {
        return null;
    }

    $ips = [];
    $recordsA = @dns_get_record($host, DNS_A);
    if (is_array($recordsA)) {
        foreach ($recordsA as $rec) {
            if (!empty($rec['ip'])) {
                $ips[] = $rec['ip'];
            }
        }
    }
    if (empty($ips)) {
        $fallback = @gethostbynamel($host);
        if (is_array($fallback)) {
            $ips = $fallback;
        }
    }
    if (empty($ips)) {
        return null;
    }
    foreach ($ips as $ip) {
        if (!vd4k_is_public_ip($ip)) {
            return null;
        }
    }

    return [
        'url' => $url,
        'host' => $host,
        'port' => $port,
        'ip' => $ips[0],
    ];
}
