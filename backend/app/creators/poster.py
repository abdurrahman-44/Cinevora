"""Read and normalize bounded, non-interlaced RGB/RGBA PNG artwork."""

import struct
import zlib

MAX_POSTER_BYTES = 2 * 1024 * 1024
SIGNATURE = b"\x89PNG\r\n\x1a\n"


def chunk(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))


def normalize_png(data: bytes) -> bytes:
    if len(data) > MAX_POSTER_BYTES or not data.startswith(SIGNATURE):
        raise ValueError("Use a PNG image under 2 MiB")
    offset = len(SIGNATURE)
    header = b""
    pieces = []
    finished = False
    while offset + 12 <= len(data):
        length, tag = struct.unpack_from(">I4s", data, offset)
        start = offset + 8
        end = start + length
        if end + 4 > len(data):
            raise ValueError("PNG chunk is truncated")
        payload = data[start:end]
        if struct.unpack_from(">I", data, end)[0] != zlib.crc32(tag + payload):
            raise ValueError("PNG checksum failed")
        if offset == len(SIGNATURE):
            if tag != b"IHDR" or length != 13:
                raise ValueError("PNG header is invalid")
            header = payload
        elif tag == b"IDAT":
            pieces.append(payload)
        elif tag == b"IEND":
            finished = length == 0 and end + 4 == len(data)
            break
        elif tag in {b"acTL", b"fcTL", b"fdAT"} or tag[0:1].isupper():
            raise ValueError("Unsupported PNG chunk")
        offset = end + 4
    if not header or not pieces or not finished:
        raise ValueError("PNG is missing required image data")
    width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", header)
    if (not 1 <= width <= 1600 or not 1 <= height <= 2400 or depth != 8
            or color not in {2, 6} or compression or filtering or interlace):
        raise ValueError("Use a non-interlaced RGB or RGBA PNG, up to 1600 × 2400")
    row_bytes = width * (3 if color == 2 else 4) + 1
    expected = row_bytes * height
    reader = zlib.decompressobj()
    encoded = b"".join(pieces)
    try:
        pixels = reader.decompress(encoded, expected + 1)
    except zlib.error as error:
        raise ValueError("PNG image data is invalid") from error
    if (not reader.eof or reader.unused_data or len(pixels) != expected
            or any(value > 4 for value in pixels[::row_bytes])):
        raise ValueError("PNG scanlines do not match their declared size")
    return SIGNATURE + chunk(b"IHDR", header) + chunk(b"IDAT", encoded) + chunk(b"IEND", b"")
