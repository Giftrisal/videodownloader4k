<?php
/**
 * Secure Media Download Proxy for VideoDownloader4K.
 * Enforces HTTPS-only, strict CDN host allowlist, post-DNS public IP pinning,
 * TLS certificate verification, streaming size caps, and rate limiting.
 */
require_once __DIR__ . '/_security.php';

vd4k_send_cors_headers();
if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'OPTIONS') {
    http_response_code(204);
    exit;
}

vd4k_enforce_rate_limit('download_proxy', 20, 60);

$rawUrl = $_GET['url'] ?? '';
$rawTitle = $_GET['title'] ?? 'VideoDownloader4K_Video';

$allowedMediaHosts = [
    'savenow.to',
    'oceansaver.in',
    'loader.to',
    'affadaffa.com',
    'tikwm.com',
    'tiktokcdn.com',
    'tiktokcdn-us.com',
    'tiktokv.com',
    'fbcdn.net',
    'cdninstagram.com',
    'googlevideo.com',
    'akamaized.net',
    'cloudfront.net',
    'api.goinfi.biz',
];

$validated = vd4k_validate_external_url($rawUrl, $allowedMediaHosts);
if ($validated === null) {
    http_response_code(400);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['success' => false, 'error' => 'Invalid or unsupported download URL.']);
    exit;
}

// Sanitize filename safely
$safeBase = preg_replace('/[^A-Za-z0-9._-]+/', '_', (string)$rawTitle);
$safeBase = trim((string)$safeBase, '._-');
if ($safeBase === '') {
    $safeBase = 'VideoDownloader4K_Video';
}
$safeBase = substr($safeBase, 0, 80);
$ext = preg_match('/\.(mp3|m4a|webm)$/i', parse_url($validated['url'], PHP_URL_PATH) ?? '', $m) ? strtolower($m[1]) : 'mp4';
$filename = $safeBase . '.' . $ext;

$maxBytes = 500 * 1024 * 1024; // 500 MB hard cap
$bytesWritten = 0;
$headersSent = false;

$ch = curl_init();
curl_setopt_array($ch, [
    CURLOPT_URL => $validated['url'],
    CURLOPT_RESOLVE => ["{$validated['host']}:{$validated['port']}:{$validated['ip']}"],
    CURLOPT_PROTOCOLS => CURLPROTO_HTTPS,
    CURLOPT_REDIR_PROTOCOLS => CURLPROTO_HTTPS,
    CURLOPT_FOLLOWLOCATION => false,
    CURLOPT_SSL_VERIFYPEER => true,
    CURLOPT_SSL_VERIFYHOST => 2,
    CURLOPT_CONNECTTIMEOUT => 10,
    CURLOPT_TIMEOUT => 180,
    CURLOPT_USERAGENT => 'VideoDownloader4K/2.0',
    CURLOPT_HEADERFUNCTION => function ($ch, $headerLine) use (&$headersSent, $filename, $ext) {
        if (!$headersSent && stripos($headerLine, 'HTTP/') === 0) {
            $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
            if ($status >= 200 && $status < 300) {
                $headersSent = true;
                $mime = ($ext === 'mp3') ? 'audio/mpeg' : (($ext === 'webm') ? 'video/webm' : 'video/mp4');
                header('Content-Type: ' . $mime);
                header('Content-Disposition: attachment; filename="' . $filename . '"');
                header('X-Content-Type-Options: nosniff');
                header('Cache-Control: no-store');
            }
        }
        return strlen($headerLine);
    },
    CURLOPT_WRITEFUNCTION => function ($ch, $chunk) use (&$bytesWritten, $maxBytes) {
        $len = strlen($chunk);
        $bytesWritten += $len;
        if ($bytesWritten > $maxBytes) {
            return 0; // Abort transfer
        }
        echo $chunk;
        if (ob_get_level() > 0) {
            @ob_flush();
        }
        flush();
        return $len;
    },
]);

$ok = curl_exec($ch);
$httpCode = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);

if (!$ok || $httpCode < 200 || $httpCode >= 300) {
    if (!$headersSent) {
        http_response_code(502);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['success' => false, 'error' => 'Upstream media transfer could not be completed.']);
    }
}
