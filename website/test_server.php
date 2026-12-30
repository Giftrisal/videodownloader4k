<?php
header('Content-Type: application/json; charset=utf-8');

$disabled = explode(',', ini_get('disable_functions'));
$disabled = array_map('trim', $disabled);

$can_exec = function_exists('exec') && !in_array('exec', $disabled);
$can_shell_exec = function_exists('shell_exec') && !in_array('shell_exec', $disabled);

$python = $can_shell_exec ? @shell_exec('which python3 2>&1') : 'disabled';
$python_ver = $can_shell_exec ? @shell_exec('python3 --version 2>&1') : '';
$ffmpeg = $can_shell_exec ? @shell_exec('which ffmpeg 2>&1') : 'disabled';
$uname = $can_shell_exec ? @shell_exec('uname -a 2>&1') : php_uname();

echo json_encode([
    'php_version' => PHP_VERSION,
    'can_exec' => $can_exec,
    'can_shell_exec' => $can_shell_exec,
    'python_path' => trim($python),
    'python_version' => trim($python_ver),
    'ffmpeg_path' => trim($ffmpeg),
    'os' => trim($uname),
    'disabled_functions' => array_values(array_filter($disabled))
], JSON_PRETTY_PRINT);
