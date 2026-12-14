<?php
declare(strict_types=1);

namespace OCA\Korbiva\Service;

use InvalidArgumentException;

final class NativeStoreLogo {
    public const LEGACY_MAX_BYTES = 8192;
    private const MAX_BYTES = 45 * 1024;
    private const MAX_EDGE = 192;

    public static function decode(mixed $encoded): string {
        if (!is_string($encoded) || strlen($encoded) > intdiv(self::MAX_BYTES + 2, 3) * 4) {
            throw new InvalidArgumentException();
        }
        $png = base64_decode($encoded, true);
        if ($png === false || strlen($png) < 45 || strlen($png) > self::MAX_BYTES
            || !str_starts_with($png, "\x89PNG\r\n\x1a\n") || base64_encode($png) !== $encoded) {
            throw new InvalidArgumentException();
        }

        $offset = 8;
        $stride = 0;
        $rows = 0;
        $compressed = '';
        while ($offset + 12 <= strlen($png)) {
            $length = unpack('N', substr($png, $offset, 4))[1];
            if ($length > strlen($png) - $offset - 12) {
                break;
            }
            $type = substr($png, $offset + 4, 4);
            $data = substr($png, $offset + 8, $length);
            $crc = substr($png, $offset + 8 + $length, 4);
            if (hash('crc32b', $type . $data, true) !== $crc || ($stride === 0 && $type !== 'IHDR')) {
                break;
            }
            $offset += 12 + $length;
            if ($type === 'IHDR') {
                if ($stride !== 0 || $length !== 13) {
                    break;
                }
                $header = unpack('Nwidth/Nheight/Cdepth/Ccolor/Ccompression/Cfilter/Cinterlace', $data);
                $rows = $header['height'];
                if ($rows < 1 || $rows > self::MAX_EDGE || $header['width'] !== $rows || $header['depth'] !== 8
                    || !in_array($header['color'], [2, 6], true) || $header['compression'] !== 0
                    || $header['filter'] !== 0 || $header['interlace'] !== 0) {
                    break;
                }
                $stride = 1 + $rows * ($header['color'] === 6 ? 4 : 3);
            } elseif ($type === 'IDAT') {
                $compressed .= $data;
            } elseif ($type === 'IEND') {
                if ($length === 0 && $offset === strlen($png) && self::validPixels($compressed, $stride, $rows)) {
                    return $png;
                }
                break;
            } elseif ((ord($type[0]) & 32) === 0) {
                break;
            }
        }
        throw new InvalidArgumentException();
    }

    private static function validPixels(string $compressed, int $stride, int $rows): bool {
        $size = $stride * $rows;
        if ($compressed === '') {
            return false;
        }
        $pixels = @zlib_decode($compressed, $size);
        if ($pixels === false || strlen($pixels) !== $size) {
            return false;
        }
        for ($offset = 0; $offset < $size; $offset += $stride) {
            if (ord($pixels[$offset]) > 4) {
                return false;
            }
        }
        return true;
    }

    public static function website(mixed $value): ?string {
        if ($value === null) {
            return null;
        }
        if (!is_string($value) || strlen($value) > 512 || preg_match('/[\x00-\x20\x7f]/', $value) === 1) {
            throw new InvalidArgumentException();
        }
        $url = parse_url($value);
        $host = $url['host'] ?? '';
        if (($url['scheme'] ?? '') !== 'https' || !str_contains($host, '.')
            || preg_match('/\A[a-z0-9.-]+\z/i', $host) !== 1 || preg_match('/\A[0-9.]+\z/', $host) === 1
            || isset($url['user']) || isset($url['pass'])
            || isset($url['fragment']) || ($url['port'] ?? 443) !== 443) {
            throw new InvalidArgumentException();
        }
        return $value;
    }
}
