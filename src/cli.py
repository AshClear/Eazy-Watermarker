#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
命令行批量加水印（无界面）。

    python src/cli.py 照片文件夹
    python src/cli.py a.jpg b.png -o out --quality 90 --theme dark
    python src/cli.py photos --brand sony --model "α7 IV" --radius 1.0 --shadow 40 --divider
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import core

IMG_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
FMT_MAP = {
    "jpg": ("JPEG", ".jpg"),
    "jpeg": ("JPEG", ".jpg"),
    "png": ("PNG", ".png"),
    "webp": ("WEBP", ".webp"),
}
ROOT = Path(__file__).resolve().parent.parent


def collect(paths) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for f in sorted(p.iterdir()):
                if f.is_file() and f.suffix.lower() in IMG_EXT:
                    rp = f.resolve()
                    if rp not in seen:
                        seen.add(rp)
                        files.append(f)
        elif p.is_file():
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                files.append(p)
        else:
            print(f"[跳过] 找不到：{p}")
    return files


def process_one(
    src: Path,
    out_override: str | None,
    opts: core.Options,
    logo_dir: Path,
    brand_override: str | None,
    quality: int,
    fmt_name: str,
    ext: str,
) -> tuple[Path, Path, float]:
    im, meta = core.load_image_with_meta(src)
    if brand_override and brand_override in core.BRANDS:
        meta["brand"] = brand_override

    path, seal = core.find_logo(logo_dir, meta["brand"])
    logo = None
    if path:
        try:
            logo = core.load_logo(path, 600, seal=seal)
        except Exception as e:
            print(f"  [提示] 标志渲染失败 {path.name}: {e}")

    out = core.render(im, meta, opts, logo, seal)
    out_dir = Path(out_override) if out_override else src.parent / "framed"
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"{src.stem}_wm{ext}"
    core.save_image(out, dst, quality, fmt_name)
    kb = dst.stat().st_size / 1024.0
    return src, dst, kb


def main() -> int:
    ap = argparse.ArgumentParser(description="Eazy Watermarker · 白边 + 机型/镜头/参数 + 品牌标识")
    ap.add_argument("paths", nargs="+", help="图片或文件夹")
    ap.add_argument("-o", "--out", default=None, help="输出目录（默认 源目录/framed）")
    ap.add_argument(
        "--theme",
        choices=list(core.THEMES.keys()),
        default="classic",
        help="相框主题：classic / dark / warm / slate / blur（默认 classic）",
    )
    ap.add_argument(
        "--layout",
        choices=["classic", "center"],
        default="classic",
        help="排版样式：classic（左右经典）/ center（居中卡片，默认 classic）",
    )
    ap.add_argument(
        "--font",
        choices=list(core.FONTS.keys()),
        default="default",
        help="字体风格：" + " / ".join(core.FONTS.keys()) + "（默认 default）",
    )
    ap.add_argument("--blur", type=float, default=65.0, help="流光模糊强度 0~100（仅 blur 主题，默认 65）")
    ap.add_argument("--border", type=float, default=3.5, help="白边，占短边百分比（默认 3.5）")
    ap.add_argument("--scale", type=float, default=100, help="字号百分比（默认 100）")
    ap.add_argument("--seal", type=float, default=150, help="标识大小百分比（默认 150）")
    ap.add_argument("--radius", type=float, default=0.0, help="内图圆角，占短边百分比 0~2.5（默认 0）")
    ap.add_argument("--shadow", type=float, default=0.0, help="画廊柔影强度 0~100（默认 0）")
    ap.add_argument("--divider", action="store_true", help="在照片与底栏之间添加极细分割线")
    ap.add_argument(
        "-f", "--format",
        choices=["jpg", "jpeg", "png", "webp"],
        default="jpg",
        help="输出格式：jpg / png / webp（默认 jpg）",
    )
    ap.add_argument("--quality", type=int, default=92, help="JPEG/WebP 质量 60~100（默认 92）")
    ap.add_argument("--template", default="{focal} · {aperture} · {shutter} · {iso}")
    ap.add_argument("--no-date", action="store_true", help="隐藏拍摄日期")
    ap.add_argument("--no-lens", action="store_true", help="隐藏镜头信息")
    ap.add_argument("--no-meta", action="store_true", help="隐藏拍摄参数")
    ap.add_argument("--no-brand", action="store_true", help="隐藏右侧品牌标识")
    ap.add_argument("--brand", default=None, help="强制品牌代号：nikon/sony/canon/...")
    ap.add_argument("--model", default=None, help="强制机型文字")
    ap.add_argument("--lens", default=None, help="强制镜头文字")
    ap.add_argument("--logo-dir", default=str(ROOT / "logos"), help="品牌标志目录")
    ap.add_argument("-j", "--jobs", type=int, default=1, help="并发线程数（默认 1）")
    args = ap.parse_args()

    files = collect(args.paths)
    if not files:
        print("没有找到图片。")
        return 1

    fmt_name, ext = FMT_MAP[args.format.lower()]
    opts = core.Options()
    opts.theme = args.theme
    opts.layout = args.layout
    opts.font = args.font
    opts.blur = min(1.0, max(0.0, args.blur / 100.0))
    opts.border = max(0.003, args.border / 100.0)
    opts.scale = max(0.3, args.scale / 100.0)
    opts.seal_scale = max(0.3, args.seal / 100.0)
    opts.logo_scale = opts.seal_scale * 0.35
    opts.radius = min(0.025, max(0.0, args.radius / 100.0))
    opts.shadow = min(1.0, max(0.0, args.shadow / 100.0))
    opts.divider = args.divider
    opts.template = args.template
    opts.show_date = not args.no_date
    opts.show_lens = not args.no_lens
    opts.show_meta = not args.no_meta
    opts.show_brand = not args.no_brand
    opts.model_override = args.model or ""
    opts.lens_override = args.lens or ""

    brand_override = args.brand.lower() if args.brand else None
    if brand_override and brand_override not in core.BRANDS:
        print(f"[警告] 未知品牌代号：{args.brand}，将按 EXIF 自动识别")
        brand_override = None

    logo_dir = Path(args.logo_dir)
    quality = min(100, max(1, args.quality))
    jobs = max(1, min(args.jobs, len(files)))

    t0 = time.perf_counter()
    ok = 0

    if jobs == 1:
        for src in files:
            try:
                _, dst, kb = process_one(
                    src, args.out, opts, logo_dir, brand_override, quality, fmt_name, ext
                )
                print(f"[OK] {src.name} -> {dst} ({core.format_size(kb)})")
                ok += 1
            except Exception as e:
                print(f"[失败] {src.name}: {e}")
    else:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futs = {
                pool.submit(
                    process_one, src, args.out, opts, logo_dir, brand_override, quality, fmt_name, ext
                ): src
                for src in files
            }
            for fut in as_completed(futs):
                src = futs[fut]
                try:
                    _, dst, kb = fut.result()
                    print(f"[OK] {src.name} -> {dst} ({core.format_size(kb)})")
                    ok += 1
                except Exception as e:
                    print(f"[失败] {src.name}: {e}")

    dt = time.perf_counter() - t0
    print(f"\n完成 {ok}/{len(files)} 张（{dt:.2f}s）。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
