<?php
// Timestamp: 2026-12-04
// Version: 3.0.1
// Author & Credits: https://www.alawise.es/1-s
// Sample one fixed camera per request; never accept a visitor-supplied URL.
declare(strict_types=1);
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, max-age=0');
header('X-Content-Type-Options: nosniff');
// The portable tool reads only this public sample. No cookies, keys or
// request bodies are needed; wildcard CORS also supports a local file origin.
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: GET, OPTIONS');
if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'OPTIONS') {
    http_response_code(204);
    exit;
}
if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'GET') {
    http_response_code(405);
    header('Allow: GET, OPTIONS');
    echo json_encode(['error' => 'Use GET.']);
    exit;
}
$clv_cam = $_GET['src'] ?? 'auto';
if (!is_string($clv_cam) || !in_array($clv_cam, ['auto', 'cam1', 'cam2', 'cam3', 'cam4', 'cam5'], true)) {
    http_response_code(400);
    echo json_encode(['error' => 'Unknown source.']);
    exit;
}
// Bound aggregate camera traffic to one acquisition per second across this pool.
$sys_fil = @fopen(sys_get_temp_dir() . '/kamala-entropy.lock', 'c+');
if (!$sys_fil || !flock($sys_fil, LOCK_EX | LOCK_NB)) {
    http_response_code(503);
    echo json_encode(['error' => 'Sampler busy.']);
    exit;
}
$sys_ts = microtime(true);
if ($sys_ts - (float)stream_get_contents($sys_fil) < 1.0) {
    http_response_code(429);
    header('Retry-After: 1');
    echo json_encode(['error' => 'Sampler cooling down.']);
    exit;
}
ftruncate($sys_fil, 0);
rewind($sys_fil);
fwrite($sys_fil, (string)$sys_ts);
fflush($sys_fil);
// The operator fixes the stream map in PHP-FPM. A partial map limits automatic
// selection to installed cameras and never sends a missing camera to another host.
$fuentes_cam = [];
foreach (range(1, 5) as $idx_cam) {
    $url_cam = getenv('KAMALA_CAM' . $idx_cam . '_URL');
    if (is_string($url_cam) && trim($url_cam) !== '') {
        $fuentes_cam['cam' . $idx_cam] = trim($url_cam);
    }
}
if (!$fuentes_cam) {
    foreach (range(1, 5) as $idx_cam) {
        $fuentes_cam['cam' . $idx_cam] = 'https://kam.2to1.me/stream/cam' . $idx_cam;
    }
}
if ($clv_cam === 'auto') {
    $lst_cam = array_keys($fuentes_cam);
    $clv_cam = $lst_cam[random_int(0, count($lst_cam) - 1)];
}
$url_cam = $fuentes_cam[$clv_cam] ?? '';
$dat_mst = '';
$est_cam = false;
if (function_exists('curl_init') && in_array(parse_url($url_cam, PHP_URL_SCHEME), ['http', 'https'], true)) {
    $sys_cnl = curl_init($url_cam);
    curl_setopt_array($sys_cnl, [
        CURLOPT_CONNECTTIMEOUT_MS => 900,
        CURLOPT_TIMEOUT_MS => 2000,
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_SSL_VERIFYPEER => true,
        CURLOPT_SSL_VERIFYHOST => 2,
        CURLOPT_USERAGENT => 'Kamala-Entropy/3.0.1',
        CURLOPT_WRITEFUNCTION => static function ($sys_cnl, string $dat_par) use (&$dat_mst): int {
            $dat_mst .= substr($dat_par, 0, 131072 - strlen($dat_mst));
            // Stop an endless MJPEG connection once its bounded sample is full.
            return strlen($dat_mst) >= 131072 ? 0 : strlen($dat_par);
        },
    ]);
    curl_exec($sys_cnl);
    $txt_val = strtolower((string)curl_getinfo($sys_cnl, CURLINFO_CONTENT_TYPE));
    $sys_idx = strpos($dat_mst, "\xff\xd8\xff");
    $est_cam = curl_getinfo($sys_cnl, CURLINFO_HTTP_CODE) === 200
        && (str_starts_with($txt_val, 'multipart/x-mixed-replace') || str_starts_with($txt_val, 'image/jpeg'))
        && $sys_idx !== false && strlen($dat_mst) - $sys_idx >= 1024;
    $dat_mst = $est_cam ? substr($dat_mst, (int)$sys_idx) : '';
    curl_close($sys_cnl);
}
// Hashing conditions bytes; it does not establish a physical entropy rate.
$dat_azr = hash('sha512', "Kamala-v1.7\0" . random_bytes(64) . $dat_mst);
echo json_encode([
    'hex' => $dat_azr,
    'source' => $est_cam ? $clv_cam : null,
    'sample_bytes' => strlen($dat_mst),
    'sampled_at' => gmdate('c'),
    'mode' => $est_cam ? 'stream+system' : 'system-only',
]);
flock($sys_fil, LOCK_UN);
fclose($sys_fil);
