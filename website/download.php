<?php
// ==============================================================================
// GOINFI VIDEO DOWNLOADER - DIRECT DOWNLOAD STREAMER
// Forces direct browser download (Content-Disposition: attachment)
// Streams data chunk-by-chunk with zero server memory footprint
// ==============================================================================

@set_time_limit(0);

// Disable compression & buffering to stream instantly
if (function_exists('apache_setenv')) {
    @apache_setenv('no-gzip', 1);
}
@ini_set('zlib.output_compression', 'Off');
while (ob_get_level()) {
    ob_end_clean();
}

$url = isset($_GET['url']) ? trim($_GET['url']) : '';
$filename = isset($_GET['name']) ? trim($_GET['name']) : 'video.mp4';

if (empty($url) || !filter_var($url, FILTER_VALIDATE_URL)) {
    http_response_code(400);
    echo 'Invalid download URL.';
    exit;
}

// Clean and sanitize filename
$filename = preg_replace('/[^a-zA-Z0-9_\-\. ]/', '_', $filename);
$filename = trim($filename);
if (empty($filename)) {
    $filename = 'goinfi_download.mp4';
}
if (!preg_match('/\.(mp4|mp3|m4a|webm|jpg|png)$/i', $filename)) {
    $filename .= '.mp4';
}

// Identify appropriate Referer
$referer = 'https://www.tiktok.com/';
if (strpos($url, 'instagram') !== false) {
    $referer = 'https://www.instagram.com/';
} elseif (strpos($url, 'facebook') !== false) {
    $referer = 'https://www.facebook.com/';
}

// Headers instructing the browser to save the file directly
header('Content-Description: File Transfer');
header('Content-Type: application/octet-stream');
header('Content-Disposition: attachment; filename="' . $filename . '"');
header('Content-Transfer-Encoding: binary');
header('Expires: 0');
header('Cache-Control: must-revalidate, post-check=0, pre-check=0');
header('Pragma: public');

// Stream remote media file chunk by chunk
$ch = curl_init($url);
curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
curl_setopt($ch, CURLOPT_MAXREDIRS, 5);
curl_setopt($ch, CURLOPT_TIMEOUT, 300);
curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36');
curl_setopt($ch, CURLOPT_REFERER, $referer);
curl_setopt($ch, CURLOPT_WRITEFUNCTION, function($ch, $chunk) {
    echo $chunk;
    flush();
    return strlen($chunk);
});

curl_exec($ch);
curl_close($ch);
exit;
