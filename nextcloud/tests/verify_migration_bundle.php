<?php
declare(strict_types=1);

use OCA\KorbivaTransfer\Service\TransferBundle;

require_once __DIR__ . '/../korbiva_transfer/lib/Service/TransferBundle.php';

if (PHP_SAPI !== 'cli') {
    exit(1);
}
try {
    $path = $argv[1] ?? '';
    if ($argc !== 2 || !is_file($path) || is_link($path) || (fileperms($path) & 077) !== 0) {
        throw new UnexpectedValueException('private-transfer-file-required');
    }
    $raw = @file_get_contents($path, false, null, 0, TransferBundle::MAX_BYTES + 1);
    if (!is_string($raw)) {
        throw new UnexpectedValueException('transfer-unreadable-or-too-large');
    }
    $bundle = TransferBundle::read($raw);
    echo json_encode([
        'verified' => true,
        'source_version' => $bundle['source_version'],
        'counts' => $bundle['counts'],
        'cloud_writes' => 0,
    ], JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT) . PHP_EOL;
} catch (UnexpectedValueException $error) {
    echo json_encode(['verified' => false, 'reason' => $error->getMessage(), 'cloud_writes' => 0]) . PHP_EOL;
    exit(2);
} catch (Throwable) {
    echo '{"verified":false,"reason":"transfer-could-not-be-read","cloud_writes":0}' . PHP_EOL;
    exit(2);
}
