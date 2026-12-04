#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
下载精选的免费无版权（SIL OFL 1.1 开源商用免费）摄影排版字体到 fonts/ 目录。

用法：
    python src/fetch_fonts.py           # 下载全部精选字体（已存在会自动跳过）
    python src/fetch_fonts.py --list    # 查看字体清单与许可说明
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "fonts"

# 全部采用 SIL Open Font License 1.1（免费、可商用、无版权风险），来源为 Google Fonts 官方仓库（jsDelivr 镜像）
BASE_CDN = "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl"
BASE_RAW = "https://raw.githubusercontent.com/google/fonts/main/ofl"

CATALOG = [
    # (本地文件名, 相对 ofl/ 路径, 所属字体键, 说明)
    ("Poppins-Regular.ttf",       "poppins/Poppins-Regular.ttf",                     "poppins",   "几何极简无衬线 Regular (SIL OFL 1.1)"),
    ("Poppins-SemiBold.ttf",      "poppins/Poppins-SemiBold.ttf",                    "poppins",   "几何极简无衬线 SemiBold (SIL OFL 1.1)"),
    ("PlayfairDisplay-VF.ttf",    "playfairdisplay/PlayfairDisplay%5Bwght%5D.ttf",   "playfair",  "杂志画报衬线 Variable (SIL OFL 1.1)"),
    ("Lora-VF.ttf",               "lora/Lora%5Bwght%5D.ttf",                         "lora",      "温润画廊衬线 Variable (SIL OFL 1.1)"),
    ("IBMPlexMono-Regular.ttf",   "ibmplexmono/IBMPlexMono-Regular.ttf",             "mono",      "胶片暗房等宽 Regular (SIL OFL 1.1)"),
    ("IBMPlexMono-SemiBold.ttf",  "ibmplexmono/IBMPlexMono-SemiBold.ttf",            "mono",      "胶片暗房等宽 SemiBold (SIL OFL 1.1)"),
    ("Oswald-VF.ttf",             "oswald/Oswald%5Bwght%5D.ttf",                     "oswald",    "电影海报窄体 Variable (SIL OFL 1.1)"),
    ("Cinzel-VF.ttf",             "cinzel/Cinzel%5Bwght%5D.ttf",                     "cinzel",    "复古铭文衬线 Variable (SIL OFL 1.1)"),
    ("Caveat-VF.ttf",             "caveat/Caveat%5Bwght%5D.ttf",                     "caveat",    "手写签名风 Variable (SIL OFL 1.1)"),
]


def download(rel_path: str, timeout: int = 25) -> bytes:
    last_err = None
    for base in (BASE_CDN, BASE_RAW):
        url = f"{base}/{rel_path}"
        req = urllib.request.Request(url, headers={"User-Agent": "EazyWatermarker/2.0"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                if len(data) > 4096 and data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf"):
                    return data
        except Exception as e:
            last_err = e
    raise RuntimeError(f"下载失败 ({rel_path}): {last_err}")


def main() -> int:
    ap = argparse.ArgumentParser(description="下载免费开源（SIL OFL 1.1）摄影排版字体")
    ap.add_argument("--list", action="store_true", help="仅列出字体清单")
    ap.add_argument("--force", action="store_true", help="覆盖已存在文件")
    args = ap.parse_args()

    if args.list:
        for fname, _rel, key, desc in CATALOG:
            exists = "✓" if (FONT_DIR / fname).exists() else " "
            print(f"[{exists}] {key:<10} {fname:<28} {desc}")
        return 0

    FONT_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    for fname, rel, key, desc in CATALOG:
        dst = FONT_DIR / fname
        if dst.exists() and not args.force:
            print(f"[已有] {fname} ({dst.stat().st_size // 1024} KB)")
            ok += 1
            continue
        try:
            data = download(rel)
            dst.write_bytes(data)
            print(f"[下载] {fname} ({len(data) // 1024} KB) - {desc}")
            ok += 1
        except Exception as e:
            print(f"[失败] {fname}: {e}")

    print(f"\n完成 {ok}/{len(CATALOG)} 个字体文件，目录：{FONT_DIR}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
