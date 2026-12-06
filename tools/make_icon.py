"""Draws the app icon (crescent moon on a night-blue square) as a PNG, standard library only."""
import math
import struct
import sys
import zlib

SIZE = 512


def pixel(x, y):
    # Rounded night-blue square with a soft radial glow.
    r = 96
    cx = min(max(x, r), SIZE - 1 - r)
    cy = min(max(y, r), SIZE - 1 - r)
    if math.hypot(x - cx, y - cy) > r:
        return (0, 0, 0, 0)
    glow = max(0.0, 1 - math.hypot(x - 330, y - 170) / 420)
    base = (int(11 + 30 * glow), int(16 + 34 * glow), int(48 + 60 * glow))
    # Crescent: full disc minus an offset disc.
    in_moon = math.hypot(x - 256, y - 256) < 150 and math.hypot(x - 316, y - 210) > 138
    if in_moon:
        return (255, 233, 168, 255)
    # A few stars.
    for sx, sy, sr in ((120, 120, 7), (400, 400, 6), (150, 390, 5), (410, 110, 4)):
        if math.hypot(x - sx, y - sy) < sr:
            return (255, 255, 255, 230)
    return base + (255,)


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


rows = b"".join(b"\x00" + b"".join(bytes(pixel(x, y)) for x in range(SIZE)) for y in range(SIZE))
png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))
with open(sys.argv[1], "wb") as f:
    f.write(png)
