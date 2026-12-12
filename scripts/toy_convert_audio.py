"""把官方 32-bit float WAV 转成浏览器通用的 16-bit PCM WAV。

只在需要重建 Web 素材时运行；生成的 WAV 放在 toy/assets/audio/。
"""
from __future__ import annotations

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "Assets" / "Audio"
DST = ROOT / "toy" / "assets" / "audio"


def chunks(data: bytes):
    pos = 12
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        yield cid, data[pos + 8:pos + 8 + size]
        pos += 8 + size + (size & 1)


def convert(path: Path) -> None:
    raw = path.read_bytes()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"not a WAV: {path}")
    fmt = pcm = None
    for cid, body in chunks(raw):
        if cid == b"fmt ":
            fmt = struct.unpack_from("<HHIIHH", body, 0)
        elif cid == b"data":
            pcm = body
    if fmt is None or pcm is None:
        raise ValueError(f"missing fmt/data: {path}")
    tag, channels, rate, _, _, width = fmt
    if tag != 3 or width != 32:
        raise ValueError(f"expected 32-bit float WAV, got tag={tag} width={width}")

    count = len(pcm) // 4
    samples = struct.unpack_from(f"<{count}f", pcm, 0)
    out = bytearray()
    for value in samples:
        clamped = max(-1.0, min(1.0, value))
        out += struct.pack("<h", int(round(clamped * 32767)))

    data_size = len(out)
    header = b"RIFF" + struct.pack("<I", 36 + data_size) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, 1, channels, rate,
                                    rate * channels * 2, channels * 2, 16)
    header += b"data" + struct.pack("<I", data_size)
    DST.mkdir(parents=True, exist_ok=True)
    target = DST / path.name
    target.write_bytes(header + bytes(out))
    print(f"{path.name}: {count} samples -> {target} ({len(header) + data_size} bytes)")


if __name__ == "__main__":
    for src in sorted(SRC.glob("*.wav")):
        convert(src)
