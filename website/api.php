<?php
// ==============================================================================
// GOINFI VIDEO DOWNLOADER - BACKEND API ENGINE
// 100% In-Site Direct Video & Audio Extraction (Zero External Ad Redirects)
// ==============================================================================

header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: GET, POST, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type');

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit;
}

$action = isset($_GET['action']) ? trim($_GET['action']) : '';

// ------------------------------------------------------------------------------
// ACTION 1: INITIALIZE YOUTUBE DIRECT IN-SITE CONVERSION
// ------------------------------------------------------------------------------
if ($action === 'init') {
    $targetUrl = isset($_GET['url']) ? trim($_GET['url']) : '';
    $format = isset($_GET['format']) ? trim($_GET['format']) : '720';

    if (empty($targetUrl)) {
        echo json_encode(['success' => false, 'message' => 'Missing video URL']);
        exit;
    }

    $apiUrl = 'https://loader.to/ajax/download.php?format=' . urlencode($format) . '&url=' . urlencode($targetUrl);
    $ch = curl_init($apiUrl);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 12);
    curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
    curl_setopt($ch, CURLOPT_HTTPHEADER, [
        'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer: https://loader.to/'
    ]);
    $res = curl_exec($ch);
    curl_close($ch);

    $json = json_decode($res, true);
    if ($json && !empty($json['id'])) {
        echo json_encode([
            'success' => true,
            'id' => $json['id'],
            'progress_url' => isset($json['progress_url']) ? $json['progress_url'] : '',
            'title' => isset($json['title']) ? $json['title'] : 'YouTube Video',
            'thumbnail' => isset($json['info']['image']) ? $json['info']['image'] : ''
        ]);
    } else {
        echo json_encode(['success' => false, 'message' => 'Conversion service is temporarily busy.']);
    }
    exit;
}

// ------------------------------------------------------------------------------
// ACTION 2: POLL PROGRESS & GET DIRECT DOWNLOAD URL
// ------------------------------------------------------------------------------
if ($action === 'progress') {
    $progressId = isset($_GET['id']) ? trim($_GET['id']) : '';
    $pollUrl = isset($_GET['poll_url']) ? trim($_GET['poll_url']) : '';

    if (empty($pollUrl) && !empty($progressId)) {
        $pollUrl = 'https://lto2.affadaffa.com/api/progress?id=' . urlencode($progressId);
    }

    if (empty($pollUrl)) {
        echo json_encode(['success' => false, 'message' => 'Missing progress identifier']);
        exit;
    }

    $ch = curl_init($pollUrl);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 8);
    curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
    curl_setopt($ch, CURLOPT_HTTPHEADER, [
        'User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Referer: https://loader.to/'
    ]);
    $res = curl_exec($ch);
    curl_close($ch);

    $json = json_decode($res, true);
    if ($json) {
        $progress = isset($json['progress']) ? intval($json['progress']) : 0;
        $downloadUrl = !empty($json['download_url']) ? $json['download_url'] : '';

        // Savenow sends progress up to 1000 (100.0%)
        $percent = min(100, round($progress / 10));

        echo json_encode([
            'success' => true,
            'progress' => $percent,
            'completed' => !empty($downloadUrl),
            'download_url' => $downloadUrl
        ]);
    } else {
        echo json_encode(['success' => false, 'message' => 'Progress check failed']);
    }
    exit;
}

// ------------------------------------------------------------------------------
// ACTION 3: METADATA & STREAM EXTRACTOR (TIKTOK / YOUTUBE INFO)
// ------------------------------------------------------------------------------
$url = isset($_GET['url']) ? trim($_GET['url']) : '';
if (empty($url) && isset($_POST['url'])) {
    $url = trim($_POST['url']);
}

if (empty($url)) {
    echo json_encode(['success' => false, 'message' => 'Please enter a valid video link']);
    exit;
}

// TikTok Extraction (Direct No-Watermark MP4 & MP3)
if (strpos($url, 'tiktok.com') !== false) {
    $apiUrl = 'https://tikwm.com/api/?url=' . urlencode($url) . '&hd=1';
    $ch = curl_init($apiUrl);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 10);
    curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
    curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36');
    $response = curl_exec($ch);
    curl_close($ch);

    if ($response) {
        $json = json_decode($response, true);
        if (isset($json['data'])) {
            $data = $json['data'];
            $cleanTitle = !empty($data['title']) ? preg_replace('/[^a-zA-Z0-9_\-]/', '_', substr($data['title'], 0, 40)) : 'tiktok_video';
            $bestVideo = !empty($data['hdplay']) ? $data['hdplay'] : $data['play'];
            $isHd = !empty($data['hdplay']);

            echo json_encode([
                'success' => true,
                'platform' => 'TikTok (Direct Download)',
                'title' => !empty($data['title']) ? $data['title'] : 'TikTok Video Without Watermark',
                'author' => isset($data['author']['nickname']) ? $data['author']['nickname'] : '@tiktok_creator',
                'thumbnail' => isset($data['cover']) ? $data['cover'] : '',
                'duration' => isset($data['duration']) ? $data['duration'] . 's' : '',
                'isHd' => $isHd,
                'videoUrl' => $bestVideo,
                'audioUrl' => isset($data['music']) ? $data['music'] : '',
                'fileName' => $cleanTitle
            ]);
            exit;
        }
    }
}

// YouTube Info via oEmbed
if (preg_match('/(?:youtu\.be\/|youtube\.com\/(?:embed\/|v\/|watch\?v=|shorts\/|live\/))([a-zA-Z0-9_-]{11})/', $url, $matches)) {
    $videoId = $matches[1];
    $oembedUrl = 'https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=' . $videoId . '&format=json';

    $ch = curl_init($oembedUrl);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 6);
    curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
    $response = curl_exec($ch);
    curl_close($ch);

    $meta = $response ? json_decode($response, true) : null;
    $title = isset($meta['title']) ? $meta['title'] : 'YouTube Video (' . $videoId . ')';
    $author = isset($meta['author_name']) ? $meta['author_name'] : 'YouTube Creator';
    $thumb = 'https://i.ytimg.com/vi/' . $videoId . '/hqdefault.jpg';

    echo json_encode([
        'success' => true,
        'platform' => 'YouTube 4K & Shorts',
        'title' => $title,
        'author' => $author,
        'thumbnail' => $thumb,
        'videoId' => $videoId
    ]);
    exit;
}

echo json_encode([
    'success' => false,
    'message' => 'Please provide a valid YouTube or TikTok video link.'
]);
