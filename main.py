#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat — make.fun entry gate program.

Validates the shipped entry.png (a single funny image, no text) and copies
it byte-for-byte to $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).

Stdlib only. Run from any working directory: entry.png is located beside
this file, not relative to the current directory.
"""

import hashlib
import os
import shutil
import struct
import sys
import zlib
from pathlib import Path

MAX_DIM = 1024
MAX_BYTES = 1024 * 1024  # 1 MiB
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class GateError(Exception):
    """Raised when the shipped image fails a gate requirement."""


def parse_png_header(data: bytes) -> tuple[int, int]:
    """Return (width, height) from the IHDR chunk, validating structure."""
    if len(data) < 8 or data[:8] != PNG_SIGNATURE:
        raise GateError("entry.png is not a PNG file (bad signature)")
    if len(data) < 33:
        raise GateError("entry.png is truncated (no complete IHDR chunk)")
    ihdr_len = struct.unpack(">I", data[8:12])[0]
    ihdr_type = data[12:16]
    if ihdr_type != b"IHDR" or ihdr_len != 13:
        raise GateError("entry.png first chunk is not a 13-byte IHDR")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def walk_chunks(data: bytes) -> list[bytes]:
    """Walk every PNG chunk, verifying lengths and CRCs; return chunk types.

    Catches a truncated or corrupted image before it is shipped to the gate,
    instead of relying on the signature and IHDR alone.
    """
    types: list[bytes] = []
    offset = 8
    while offset < len(data):
        if offset + 12 > len(data):
            raise GateError("entry.png ends inside a chunk header")
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        ctype = data[offset + 4 : offset + 8]
        end = offset + 12 + length
        if end > len(data):
            raise GateError(
                f"entry.png chunk {ctype!r} overruns the file "
                f"({length} data bytes claimed)"
            )
        payload = data[offset + 8 : offset + 8 + length]
        stored_crc = struct.unpack(">I", data[offset + 8 + length : end])[0]
        actual_crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        if stored_crc != actual_crc:
            raise GateError(f"entry.png chunk {ctype!r} fails its CRC check")
        types.append(ctype)
        offset = end
        if ctype == b"IEND":
            break
    if not types or types[0] != b"IHDR":
        raise GateError("entry.png does not start with an IHDR chunk")
    if b"IDAT" not in types:
        raise GateError("entry.png has no IDAT image data")
    if types[-1] != b"IEND":
        raise GateError("entry.png has no IEND terminator (truncated?)")
    if offset != len(data):
        raise GateError("entry.png has trailing bytes after IEND")
    return types


def validate(path: Path) -> bytes:
    """Validate size, dimensions and chunk integrity; return file bytes."""
    if not path.is_file():
        raise GateError(f"shipped image not found: {path}")
    data = path.read_bytes()
    if not data:
        raise GateError("entry.png is empty")
    if len(data) > MAX_BYTES:
        raise GateError(
            f"entry.png is {len(data)} bytes, over the 1 MiB ({MAX_BYTES}) limit"
        )
    width, height = parse_png_header(data)
    chunks = walk_chunks(data)
    if width <= 0 or height <= 0:
        raise GateError(f"entry.png has invalid dimensions {width}x{height}")
    if width > MAX_DIM or height > MAX_DIM:
        raise GateError(
            f"entry.png is {width}x{height}, over the {MAX_DIM}x{MAX_DIM} limit"
        )
    print(
        f"entry.png OK: {width}x{height}, {len(data)} bytes, "
        f"{len(chunks)} chunks CRC-verified"
    )
    return data


def main() -> int:
    here = Path(__file__).resolve().parent
    source = here / "entry.png"
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output")
    dest = out_dir / "entry.png"
    try:
        data = validate(source)
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        copied = dest.read_bytes()
        if hashlib.sha256(copied).hexdigest() != hashlib.sha256(data).hexdigest():
            raise GateError("copied file does not match the shipped entry.png")
    except GateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {dest} ({len(data)} bytes, sha256 verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
