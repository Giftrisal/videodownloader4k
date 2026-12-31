<?php
/**
 * Secure API Proxy for VideoDownloader4K.
 * Hardened against SSRF (allowlist + post-DNS IP pinning + HTTPS-only + TLS verification),
 * wildcard CORS, and unthrottled abuse.
 */
require_once __DIR__ . '/_security.php';

vd4k_send_cors_headers();
header('Content-Type: application/json; charset=utf-8');

if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'OPTIONS') {
    http_response_code(204);
    exit;
}

vd4k_enforce_rate_limit('api_proxy', 30, 60);

$action = $_GET['action'] ?? '';

function vd4k_curl_get_json(array $validated, int $timeout = 20): array {
    $ch = curl_init();
    curl_setopt_array($ch, [
        CURLOPT_URL => $validated['url'],
        CURLOPT_RESOLVE => ["{$validated['host']}:{$validated['port']}:{$validated['ip']}"],
        CURLOPT_PROTOCOLS => CURLPROTO_HTTPS,
        CURLOPT_REDIR_PROTOCOLS => CURLPROTO_HTTPS,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 8,
        CURLOPT_TIMEOUT => $timeout,
        CURLOPT_USERAGENT => 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
    ]);
    $res = curl_exec($ch);
    $code = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    if (!is_string($res) || $res === '' || $code < 200 || $code >= 400) {
        return ['ok' => false, 'data' => null];
    }
    $decoded = json_decode($res, true);
    return ['ok' => is_array($decoded), 'data' => $decoded];
}

if ($action === 'progress') {
    $pollUrl = $_GET['poll_url'] ?? '';
    $validated = vd4k_validate_external_url($pollUrl, [
        'savenow.to',
        'oceansaver.in',
        'loader.to',
        'affadaffa.com',
        'api.goinfi.biz',
    ]);
    if ($validated === null) {
        http_response_code(400);
        echo json_encode(['success' => false, 'error' => 'Invalid or disallowed progress URL.']);
        exit;
    }
    $result = vd4k_curl_get_json($validated, 15);
    if (!$result['ok']) {
        http_response_code(502);
        echo json_encode(['success' => false, 'error' => 'Unable to fetch conversion progress.']);
        exit;
    }
    echo json_encode($result['data']);
    exit;
}

if ($action === 'info' || $action === 'download') {
    $targetUrl = trim((string)($_GET['url'] ?? ''));
    $parsedTarget = parse_url($targetUrl);
    if (
        !is_array($parsedTarget) ||
        !in_array(strtolower($parsedTarget['scheme'] ?? ''), ['http', 'https'], true) ||
        empty($parsedTarget['host']) ||
        isset($parsedTarget['user']) ||
        isset($parsedTarget['pass'])
    ) {
        http_response_code(400);
        echo json_encode(['success' => false, 'error' => 'Please enter a valid public video URL.']);
        exit;
    }

    $allowedVideoSourceDomains = [
        'youtube.com',
        'youtu.be',
        'tiktok.com',
        'vt.tiktok.com',
        'vm.tiktok.com',
        'instagram.com',
        'facebook.com',
        'fb.watch',
        'vimeo.com',
        'dailymotion.com',
        'twitch.tv',
        'x.com',
        'twitter.com',
        'reddit.com',
    ];
    if (!vd4k_host_matches_allowlist($parsedTarget['host'], $allowedVideoSourceDomains)) {
        http_response_code(400);
        echo json_encode(['success' => false, 'error' => 'This platform domain is not supported by the web downloader.']);
        exit;
    }

    $format = $_GET['format'] ?? '720';
    $allowedFormats = ['mp3', '360', '480', '720', '1080', '4k'];
    if (!in_array($format, $allowedFormats, true)) {
        $format = '720';
    }

    $upstreamUrl = 'https://loader.to/ajax/download.php?format=' . urlencode($format) . '&url=' . urlencode($targetUrl);
    $validatedUpstream = vd4k_validate_external_url($upstreamUrl, ['loader.to']);
    if ($validatedUpstream === null) {
        http_response_code(502);
        echo json_encode(['success' => false, 'error' => 'Upstream resolver unavailable.']);
        exit;
    }

    $result = vd4k_curl_get_json($validatedUpstream, 25);
    if (!$result['ok']) {
        http_response_code(502);
        echo json_encode(['success' => false, 'error' => 'Could not fetch video metadata from upstream provider.']);
        exit;
    }
    echo json_encode($result['data']);
    exit;
}

http_response_code(400);
echo json_encode(['success' => false, 'error' => 'Unsupported action.']);
