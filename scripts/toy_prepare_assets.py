"""生成 Toy Web 版不依赖像素读回的素材。

- 预先给 30 帧击打特效着色，避免浏览器 Canvas getImageData 跨域污染报错
- 同时打印各判定键「可见横条中心」比例，供 js/app.js 中的常量核对

运行：python scripts/toy_prepare_assets.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "Assets" / "FX" / "phigros_hitfx_raw.png"
OUT = ROOT / "toy" / "assets" / "fx"
TINTS = {
    "yellow": (255, 236, 160, 225),
    "blue": (180, 225, 255, 235),
}


def content_center_ratio(path: Path) -> float:
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    alpha = im.getchannel("A").load()
    ys = [y for y in range(h) if any(alpha[x, y] > 8 for x in range(w))]
    return ((ys[0] + ys[-1]) / 2) / h if ys else 0.5


def tint_sheet(name: str, tint: tuple[int, int, int, int]) -> None:
    im = Image.open(RAW).convert("RGBA")
    src = im.load()
    w, h = im.size
    out = Image.new("RGBA", (w, h))
    dst = out.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = src[x, y]
            dst[x, y] = (
                r * tint[0] // 255,
                g * tint[1] // 255,
                b * tint[2] // 255,
                a * tint[3] // 255,
            )
    target = OUT / f"hitfx_{name}.png"
    out.save(target, optimize=True)
    print(f"{target.name}: {w}x{h}, {target.stat().st_size} bytes")


if __name__ == "__main__":
    for kind in ("Tap", "Drag", "Flick"):
        for suffix, label in (("", kind), ("HL", kind + "H")):
            print(f"{label}: {content_center_ratio(ROOT / 'Assets' / f'{kind}{suffix}.png'):.6f}")
    for name, tint in TINTS.items():
        tint_sheet(name, tint)
