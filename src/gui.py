#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Eazy Watermarker —— 桌面版（tkinter 暗房工作台）

纯本地离线运行：
  · 读 EXIF 自动识别品牌 / 机型 / 镜头 / 参数 / 日期
  · 支持经典白框 / 暗夜黑框 / 暖调相纸 / 冷灰画廊主题，支持圆角与柔影
  · 支持 Windows 原生文件/文件夹拖拽、品牌标志管理、批量多线程导出
"""

from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

import core

APP_NAME = "Eazy Watermarker"
IMG_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
PREVIEW_MAX = 1100
CONFIG_PATH = Path.home() / ".eazy_watermarker.json"

UI_PALETTES = {
    "dark": {
        "bg": "#141518",
        "panel": "#1B1D22",
        "card": "#22252C",
        "card_alt": "#292D36",
        "stage": "#0E0F12",
        "stage_border": "#23262E",
        "border": "#2E323B",
        "ink": "#ECEEF2",
        "muted": "#9CA2AE",
        "dim": "#6B717E",
        "accent": "#F0F2F5",
        "accent_ink": "#141518",
        "accent_hover": "#FFFFFF",
        "highlight": "#3B82F6",
        "highlight_bg": "#242D3F",
        "track": "#323642",
        "btn": "#262932",
        "btn_hover": "#313540",
        "danger": "#E05252",
        "ok": "#34D399",
    },
    "light": {
        "bg": "#F3F3F0",
        "panel": "#FFFFFF",
        "card": "#F7F7F4",
        "card_alt": "#EEEEEC",
        "stage": "#E6E6E2",
        "stage_border": "#D8D8D2",
        "border": "#DFDFDA",
        "ink": "#18191C",
        "muted": "#5C606A",
        "dim": "#8C919C",
        "accent": "#18191C",
        "accent_ink": "#FFFFFF",
        "accent_hover": "#2E3036",
        "highlight": "#2563EB",
        "highlight_bg": "#EBF2FE",
        "track": "#D8D8D4",
        "btn": "#EFEFEB",
        "btn_hover": "#E4E4DF",
        "danger": "#DC2626",
        "ok": "#059669",
    },
}

FONT_UI = "Microsoft YaHei UI" if sys.platform == "win32" else "sans-serif"


def app_dir() -> Path:
    """exe 或脚本所在目录（打包后 logo 放在 exe 旁边）。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def ensure_logos(dst: Path):
    """打包版首次运行时，把内置标志释放到 exe 旁边的 logos/。"""
    if not getattr(sys, "frozen", False):
        return
    bundled = Path(getattr(sys, "_MEIPASS", "")) / "logos"
    if not bundled.is_dir():
        return
    import shutil
    dst.mkdir(parents=True, exist_ok=True)
    for f in bundled.iterdir():
        if f.is_file() and not (dst / f.name).exists():
            shutil.copy2(f, dst / f.name)


def run_selftest() -> int:
    """命令行自检：验证 EXIF / logo（含 SVG 栅格化）/ 排版 是否正常。"""
    logo_dir = app_dir() / "logos"
    print("app_dir:", app_dir())
    print("logo_dir:", logo_dir, "exists:", logo_dir.is_dir())

    path, seal = core.find_logo(logo_dir, "nikon")
    print("logo:", path, "seal:", seal, flush=True)
    lg = core.load_logo(path, 400, seal=seal) if path else None
    print("logo size:", lg.size if lg else None, flush=True)

    im = Image.new("RGB", (1200, 800), (60, 90, 120))
    d = ImageDraw.Draw(im)
    d.rectangle((60, 60, 1140, 740), outline=(220, 220, 220), width=4)
    meta = core.read_meta(im)
    meta.update(
        brand="nikon",
        raw_model="NIKON Z6_3",
        lens="NIKKOR Z 24-120mm f/4 S",
        focal="24mm",
        aperture="f/8",
        shutter="1/640s",
        iso="ISO100",
        date="2026-11-24 14:27",
    )
    out = core.render(im, meta, core.Options(), lg, seal)
    dst = app_dir() / "_selftest.jpg"
    core.save_jpeg(out, dst, 90)
    print("rendered:", out.size, "->", dst, dst.stat().st_size // 1024, "KB")
    print("SELFTEST OK")
    return 0


# ------------------------------------------------------------------ 自定义轻量控件

class FlatSlider(tk.Frame):
    """平直现代滑块：支持精确小数步进、点击定位、拖拽、滚轮与双击复位。"""

    def __init__(self, parent, label: str, var: tk.DoubleVar, lo: float, hi: float,
                 step: float = 1.0, fmt: str = "{:.0f}%", default: float | None = None,
                 on_change=None, palette: dict | None = None):
        super().__init__(parent)
        self.var = var
        self.lo = float(lo)
        self.hi = float(hi)
        self.step = float(step)
        self.fmt = fmt
        self.default = float(var.get() if default is None else default)
        self.on_change = on_change
        self.pal = palette or UI_PALETTES["dark"]
        self.enabled = True

        self.lbl = tk.Label(self, text=label, width=5, anchor="w", font=(FONT_UI, 9))
        self.lbl.pack(side="left")

        self.val_lbl = tk.Label(self, width=6, anchor="e", font=(FONT_UI, 9))
        self.val_lbl.pack(side="right")

        self.cv = tk.Canvas(self, width=1, height=22, highlightthickness=0, cursor="hand2")
        self.cv.pack(side="left", fill="x", expand=True, padx=(4, 6))

        self.cv.bind("<Configure>", lambda _e: self._redraw())
        self.cv.bind("<Button-1>", self._drag)
        self.cv.bind("<B1-Motion>", self._drag)
        self.cv.bind("<Double-Button-1>", self._reset)
        self.cv.bind("<MouseWheel>", self._wheel)
        self.var.trace_add("write", lambda *_: self._sync_text())
        self.apply_palette(self.pal)

    def apply_palette(self, pal: dict):
        self.pal = pal
        bg = pal["card"]
        self.configure(bg=bg)
        self.lbl.configure(bg=bg, fg=pal["muted"])
        self.val_lbl.configure(bg=bg, fg=pal["ink"])
        self.cv.configure(bg=bg)
        self._sync_text()

    def set_enabled(self, flag: bool):
        self.enabled = flag
        self.cv.configure(cursor="hand2" if flag else "arrow")
        self._redraw()

    def _sync_text(self):
        v = self.var.get()
        self.val_lbl.configure(text=self.fmt.format(v))
        self._redraw()

    def _redraw(self):
        self.cv.delete("all")
        w = self.cv.winfo_width()
        h = self.cv.winfo_height()
        if w < 20:
            return
        pad = 7
        cy = h // 2
        span = max(1, w - pad * 2)
        ratio = (self.var.get() - self.lo) / max(1e-9, self.hi - self.lo)
        ratio = min(1.0, max(0.0, ratio))
        tx = pad + span * ratio

        track_col = self.pal["track"]
        fill_col = self.pal["accent"] if self.enabled else self.pal["dim"]
        knob_col = self.pal["accent"] if self.enabled else self.pal["dim"]

        self.cv.create_line(pad, cy, w - pad, cy, width=4, capstyle="round", fill=track_col)
        if tx > pad:
            self.cv.create_line(pad, cy, tx, cy, width=4, capstyle="round", fill=fill_col)
        r = 6
        self.cv.create_oval(tx - r, cy - r, tx + r, cy + r, fill=knob_col, outline=self.pal["card"], width=1.5)

    def _set_from_x(self, x: float):
        if not self.enabled:
            return
        w = max(20, self.cv.winfo_width())
        pad = 7
        ratio = min(1.0, max(0.0, (x - pad) / max(1, w - pad * 2)))
        raw = self.lo + ratio * (self.hi - self.lo)
        val = round(raw / self.step) * self.step
        val = round(min(self.hi, max(self.lo, val)), 4)
        if abs(val - self.var.get()) > 1e-6:
            self.var.set(val)
            if self.on_change:
                self.on_change()

    def _drag(self, event):
        self._set_from_x(event.x)

    def _reset(self, _event):
        if not self.enabled:
            return
        self.var.set(self.default)
        if self.on_change:
            self.on_change()

    def _wheel(self, event):
        if not self.enabled:
            return "break"
        delta = 1 if event.delta > 0 else -1
        val = round((self.var.get() + delta * self.step) / self.step) * self.step
        val = round(min(self.hi, max(self.lo, val)), 4)
        self.var.set(val)
        if self.on_change:
            self.on_change()
        return "break"


class SegmentedBar(tk.Frame):
    """分段选项栏（用于相框主题 / 导出格式切换）。"""

    def __init__(self, parent, items: list[tuple[str, str]], var: tk.StringVar,
                 on_change=None, palette: dict | None = None):
        super().__init__(parent)
        self.var = var
        self.on_change = on_change
        self.pal = palette or UI_PALETTES["dark"]
        self.buttons: dict[str, tk.Label] = {}

        for key, label in items:
            btn = tk.Label(self, text=label, font=(FONT_UI, 9), pady=5, cursor="hand2")
            btn.pack(side="left", fill="x", expand=True, padx=1, pady=1)
            btn.bind("<Button-1>", lambda _e, k=key: self._pick(k))
            self.buttons[key] = btn

        self.var.trace_add("write", lambda *_: self.refresh())
        self.apply_palette(self.pal)

    def _pick(self, key: str):
        if self.var.get() != key:
            self.var.set(key)
        if self.on_change:
            self.on_change()

    def apply_palette(self, pal: dict):
        self.pal = pal
        self.configure(bg=pal["track"], padx=1, pady=1)
        self.refresh()

    def refresh(self):
        cur = self.var.get()
        for k, btn in self.buttons.items():
            if k == cur:
                btn.configure(bg=self.pal["accent"], fg=self.pal["accent_ink"], font=(FONT_UI, 9, "bold"))
            else:
                btn.configure(bg=self.pal["card"], fg=self.pal["muted"], font=(FONT_UI, 9))


class PillToggle(tk.Label):
    """胶囊开关按钮。"""

    def __init__(self, parent, text: str, var: tk.BooleanVar, on_change=None,
                 palette: dict | None = None):
        super().__init__(parent, text=text, font=(FONT_UI, 9), padx=9, pady=4, cursor="hand2")
        self.var = var
        self.on_change = on_change
        self.pal = palette or UI_PALETTES["dark"]
        self.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", lambda *_: self.refresh())
        self.apply_palette(self.pal)

    def _toggle(self, _e=None):
        self.var.set(not self.var.get())
        if self.on_change:
            self.on_change()

    def apply_palette(self, pal: dict):
        self.pal = pal
        self.refresh()

    def refresh(self):
        if self.var.get():
            self.configure(
                bg=self.pal["highlight_bg"],
                fg=self.pal["ink"],
                highlightbackground=self.pal["highlight"],
                highlightthickness=1,
            )
        else:
            self.configure(
                bg=self.pal["btn"],
                fg=self.pal["dim"],
                highlightbackground=self.pal["border"],
                highlightthickness=1,
            )


# ------------------------------------------------------------------ 主应用

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self._dpi()

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(1360, sw - 70), min(880, sh - 100)
        self.geometry(f"{w}x{h}+{(sw - w)//2}+{max(0, (sh - h)//2 - 30)}")
        self.minsize(1040, 660)

        self.logo_dir = app_dir() / "logos"
        self.logo_dir.mkdir(parents=True, exist_ok=True)

        self.files: list[Path] = []
        self.file_summaries: dict[Path, str] = {}
        self.cur = -1
        self.meta: dict = {}
        self.src_path: Path | None = None
        self.full_img: Image.Image | None = None
        self.preview_base: Image.Image | None = None
        self._preview_job = None
        self._est_job = None
        self._tkimg = None
        self._wndproc_ref = None
        self._orig_wndproc = None
        self.auto_brand = True
        self.auto_model = True
        self.auto_lens = True
        self._exporting = False

        self.ui_mode = "dark"
        self.pal = UI_PALETTES[self.ui_mode]
        self._themed_groups: list[tuple[tk.Widget, str]] = []
        self._sliders: list[FlatSlider] = []
        self._segs: list[SegmentedBar] = []
        self._pills: list[PillToggle] = []
        self._action_btns: list[tuple[tk.Button, str]] = []

        self._init_vars()
        self._load_prefs()
        self.pal = UI_PALETTES[self.ui_mode]

        self._build_ui()
        self._on_fmt_change()
        self._sync_blur_slider_state()
        self._apply_theme()
        self._bind_shortcuts()
        self._refresh_logo_list()
        self.after(60, self._setup_windows_hooks)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------- 初始化与偏好
    def _init_vars(self):
        self.brand_var = tk.StringVar(value="自动")
        self.model_var = tk.StringVar()
        self.lens_var = tk.StringVar()
        self.tpl_var = tk.StringVar(value="{focal} · {aperture} · {shutter} · {iso}")

        self.show_lens = tk.BooleanVar(value=True)
        self.show_meta = tk.BooleanVar(value=True)
        self.show_date = tk.BooleanVar(value=True)
        self.show_brand = tk.BooleanVar(value=True)
        self.divider_var = tk.BooleanVar(value=False)

        self.frame_theme_var = tk.StringVar(value="classic")
        self.layout_var = tk.StringVar(value="classic")
        self.font_var = tk.StringVar(value=core.FONTS["default"]["label"])
        self.blur_var = tk.DoubleVar(value=65.0)
        self.border_var = tk.DoubleVar(value=3.5)
        self.scale_var = tk.DoubleVar(value=100.0)
        self.seal_var = tk.DoubleVar(value=150.0)
        self.radius_var = tk.DoubleVar(value=0.0)
        self.shadow_var = tk.DoubleVar(value=0.0)

        self.fmt_var = tk.StringVar(value="JPEG")
        self.q_var = tk.DoubleVar(value=92.0)
        self.outdir_var = tk.StringVar(value="")

    def _load_prefs(self):
        if not CONFIG_PATH.is_file():
            return
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if data.get("ui_mode") in UI_PALETTES:
                self.ui_mode = data["ui_mode"]
            if data.get("frame_theme") in core.THEMES:
                self.frame_theme_var.set(data["frame_theme"])
            if data.get("layout") in ("classic", "center"):
                self.layout_var.set(data["layout"])
            if data.get("font") in core.FONTS:
                self.font_var.set(core.FONTS[data["font"]]["label"])
            for k, var, lo, hi in (
                ("blur", self.blur_var, 0.0, 100.0),
                ("border", self.border_var, 0.5, 15.0),
                ("scale", self.scale_var, 50.0, 200.0),
                ("seal", self.seal_var, 60.0, 260.0),
                ("radius", self.radius_var, 0.0, 2.5),
                ("shadow", self.shadow_var, 0.0, 100.0),
                ("quality", self.q_var, 60.0, 100.0),
            ):
                if k in data:
                    var.set(min(hi, max(lo, float(data[k]))))
            for k, var in (
                ("show_lens", self.show_lens),
                ("show_meta", self.show_meta),
                ("show_date", self.show_date),
                ("show_brand", self.show_brand),
                ("divider", self.divider_var),
            ):
                if k in data:
                    var.set(bool(data[k]))
            if isinstance(data.get("template"), str) and data["template"]:
                self.tpl_var.set(data["template"])
            if data.get("fmt") in ("JPEG", "PNG", "WebP"):
                self.fmt_var.set(data["fmt"])
            if isinstance(data.get("outdir"), str):
                self.outdir_var.set(data["outdir"])
        except Exception:
            pass

    def _save_prefs(self):
        data = {
            "ui_mode": self.ui_mode,
            "frame_theme": self.frame_theme_var.get(),
            "layout": self.layout_var.get(),
            "font": self._font_key(),
            "blur": round(self.blur_var.get(), 1),
            "border": round(self.border_var.get(), 2),
            "scale": round(self.scale_var.get(), 1),
            "seal": round(self.seal_var.get(), 1),
            "radius": round(self.radius_var.get(), 2),
            "shadow": round(self.shadow_var.get(), 1),
            "quality": round(self.q_var.get(), 0),
            "show_lens": self.show_lens.get(),
            "show_meta": self.show_meta.get(),
            "show_date": self.show_date.get(),
            "show_brand": self.show_brand.get(),
            "divider": self.divider_var.get(),
            "template": self.tpl_var.get(),
            "fmt": self.fmt_var.get(),
            "outdir": self.outdir_var.get(),
        }
        try:
            CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _on_close(self):
        self._save_prefs()
        self.destroy()

    def _dpi(self):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        try:
            dpi = self.winfo_fpixels("1i")
            self.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass

    # ------------------------------------------------------------- Windows 原生支持（暗色标题栏 + 拖拽）
    def _setup_windows_hooks(self):
        if sys.platform != "win32":
            return
        self._apply_dwm_titlebar()
        self._install_drop_hook()

    def _hwnd(self) -> int:
        try:
            return int(self.wm_frame(), 16)
        except Exception:
            return self.winfo_id()

    def _apply_dwm_titlebar(self):
        if sys.platform != "win32":
            return
        try:
            hwnd = self._hwnd()
            val = ctypes.c_int(1 if self.ui_mode == "dark" else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(val), ctypes.sizeof(val)
            )
        except Exception:
            pass

    def _install_drop_hook(self):
        if sys.platform != "win32" or self._wndproc_ref is not None:
            return
        try:
            from ctypes import wintypes

            hwnd = self._hwnd()
            shell32 = ctypes.windll.shell32
            user32 = ctypes.windll.user32

            shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
            shell32.DragQueryFileW.argtypes = [
                ctypes.c_void_p, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT
            ]
            shell32.DragFinish.argtypes = [ctypes.c_void_p]

            WNDPROC = ctypes.WINFUNCTYPE(
                ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
            )
            user32.CallWindowProcW.argtypes = [
                ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
            ]
            user32.CallWindowProcW.restype = ctypes.c_ssize_t
            user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
            user32.SetWindowLongPtrW.restype = ctypes.c_void_p

            GWLP_WNDPROC = -4
            WM_DROPFILES = 0x0233

            def wndproc(h, msg, wp, lp):
                if msg == WM_DROPFILES:
                    hdrop = ctypes.c_void_p(wp)
                    dropped: list[Path] = []
                    try:
                        cnt = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                        for idx in range(cnt):
                            n = shell32.DragQueryFileW(hdrop, idx, None, 0)
                            buf = ctypes.create_unicode_buffer(n + 1)
                            shell32.DragQueryFileW(hdrop, idx, buf, n + 1)
                            if buf.value:
                                dropped.append(Path(buf.value))
                    finally:
                        shell32.DragFinish(hdrop)
                    if dropped:
                        self.after(0, lambda ps=dropped: self._handle_dropped(ps))
                    return 0
                return user32.CallWindowProcW(self._orig_wndproc, h, msg, wp, lp)

            self._wndproc_ref = WNDPROC(wndproc)
            shell32.DragAcceptFiles(hwnd, True)
            self._orig_wndproc = user32.SetWindowLongPtrW(hwnd, GWLP_WNDPROC, self._wndproc_ref)
        except Exception:
            self._wndproc_ref = None

    def _handle_dropped(self, paths: list[Path]):
        svgs = [p for p in paths if p.is_file() and p.suffix.lower() == ".svg"]
        if svgs and len(paths) == len(svgs):
            self.import_logo(svgs[0])
            return
        collected: list[Path] = []
        for p in paths:
            if p.is_dir():
                collected.extend(
                    f for f in sorted(p.iterdir())
                    if f.is_file() and f.suffix.lower() in IMG_EXT
                )
            elif p.is_file() and p.suffix.lower() in IMG_EXT:
                collected.append(p)
        if collected:
            self._append(collected)
        elif svgs:
            self.import_logo(svgs[0])
        else:
            self.info_lbl.configure(text="未在拖入内容中发现支持的图片或 SVG 标志")

    # ------------------------------------------------------------- 界面构建
    def _mk_btn(self, parent, text: str, command, kind: str = "ghost", **pack_kw) -> tk.Button:
        b = tk.Button(
            parent, text=text, command=command, relief="flat", bd=0,
            font=(FONT_UI, 9, "bold" if kind == "primary" else "normal"),
            cursor="hand2", padx=10, pady=5,
        )
        self._action_btns.append((b, kind))
        if pack_kw:
            b.pack(**pack_kw)
        return b

    def _build_ui(self):
        self.style = ttk.Style(self)
        try:
            self.style.theme_use("clam")
        except Exception:
            pass

        # 顶栏
        self.header = tk.Frame(self, height=48)
        self.header.pack(fill="x", side="top")
        self.header.pack_propagate(False)

        h_left = tk.Frame(self.header)
        h_left.pack(side="left", padx=16)
        self._themed_groups.append((h_left, "panel"))
        self.title_lbl = tk.Label(h_left, text=APP_NAME, font=(FONT_UI, 11, "bold"))
        self.title_lbl.pack(side="left")
        self.subtitle_lbl = tk.Label(
            h_left, text="离线暗房排版 · EXIF 自动识别", font=(FONT_UI, 9)
        )
        self.subtitle_lbl.pack(side="left", padx=(10, 0))

        h_right = tk.Frame(self.header)
        h_right.pack(side="right", padx=14)
        self._themed_groups.append((h_right, "panel"))

        self.theme_toggle_btn = self._mk_btn(
            h_right, "☀ 浅色界面", self.toggle_ui_mode, kind="ghost", side="right", padx=(6, 0)
        )
        self._mk_btn(
            h_right, "重置版式", self.reset_layout, kind="ghost", side="right", padx=(6, 0)
        )

        self.hdr_sep = tk.Frame(self, height=1)
        self.hdr_sep.pack(fill="x", side="top")

        # 主三栏
        self.main_wrap = tk.Frame(self)
        self.main_wrap.pack(fill="both", expand=True)

        self._build_left(self.main_wrap)
        self.sep_l = tk.Frame(self.main_wrap, width=1)
        self.sep_l.pack(side="left", fill="y")

        self._build_center(self.main_wrap)
        self.sep_r = tk.Frame(self.main_wrap, width=1)
        self.sep_r.pack(side="left", fill="y")

        self._build_right(self.main_wrap)

    def _build_left(self, parent):
        self.left_panel = tk.Frame(parent, width=256)
        self.left_panel.pack(side="left", fill="y")
        self.left_panel.pack_propagate(False)

        top = tk.Frame(self.left_panel)
        top.pack(fill="x", padx=12, pady=(12, 8))
        self._themed_groups.append((top, "panel"))
        self.queue_title = tk.Label(top, text="照片队列", font=(FONT_UI, 10, "bold"))
        self.queue_title.pack(side="left")
        self.queue_count = tk.Label(top, text="0 张", font=(FONT_UI, 9))
        self.queue_count.pack(side="right")

        # 可滚动队列容器
        list_wrap = tk.Frame(self.left_panel)
        list_wrap.pack(fill="both", expand=True, padx=8)
        self._themed_groups.append((list_wrap, "panel"))

        self.q_canvas = tk.Canvas(list_wrap, highlightthickness=0, bd=0)
        q_sb = ttk.Scrollbar(list_wrap, orient="vertical", command=self.q_canvas.yview)
        self.q_inner = tk.Frame(self.q_canvas)
        self.q_win = self.q_canvas.create_window((0, 0), window=self.q_inner, anchor="nw")
        self.q_canvas.configure(yscrollcommand=q_sb.set)
        self.q_canvas.pack(side="left", fill="both", expand=True)
        q_sb.pack(side="right", fill="y")

        self.q_inner.bind(
            "<Configure>", lambda _e: self.q_canvas.configure(scrollregion=self.q_canvas.bbox("all"))
        )
        self.q_canvas.bind(
            "<Configure>", lambda e: self.q_canvas.itemconfigure(self.q_win, width=e.width)
        )
        self.q_canvas.bind("<MouseWheel>", lambda e: self.q_canvas.yview_scroll(-int(e.delta / 120), "units"))

        # 队列空提示
        self.q_empty_lbl = tk.Label(
            self.q_inner, text="暂无照片\n支持直接拖入照片或文件夹",
            font=(FONT_UI, 9), justify="center", pady=28,
        )
        self.q_empty_lbl.pack(fill="x", padx=8)

        # 导航 + 添加栏
        nav = tk.Frame(self.left_panel)
        nav.pack(fill="x", padx=10, pady=(6, 4))
        self._themed_groups.append((nav, "panel"))
        self._mk_btn(nav, "◀ 上一张", self.prev_photo, kind="ghost", side="left", expand=True, fill="x", padx=(0, 3))
        self._mk_btn(nav, "下一张 ▶", self.next_photo, kind="ghost", side="left", expand=True, fill="x", padx=(3, 0))

        bar = tk.Frame(self.left_panel)
        bar.pack(fill="x", padx=10, pady=(4, 12))
        self._themed_groups.append((bar, "panel"))
        self._mk_btn(bar, "+ 照片", self.add_files, kind="primary", side="left", expand=True, fill="x", padx=(0, 3))
        self._mk_btn(bar, "文件夹", self.add_folder, kind="ghost", side="left", padx=(0, 3))
        self._mk_btn(bar, "清空", self.clear_files, kind="ghost", side="left")

    def _build_center(self, parent):
        self.center_panel = tk.Frame(parent)
        self.center_panel.pack(side="left", fill="both", expand=True)

        self.canvas = tk.Canvas(self.center_panel, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True, padx=16, pady=(14, 8))
        self.canvas.bind("<Configure>", lambda _e: self.schedule_preview())
        self.canvas.bind("<Button-1>", self._on_stage_click)

        # 底部状态条与进度条
        bot = tk.Frame(self.center_panel)
        bot.pack(fill="x", padx=16, pady=(0, 12))
        self._themed_groups.append((bot, "bg"))

        self.info_lbl = tk.Label(
            bot, text="拖入照片 / 文件夹到窗口，或点击左下「+ 照片」", anchor="w", font=(FONT_UI, 9)
        )
        self.info_lbl.pack(side="left", fill="x", expand=True)

        self.progress = ttk.Progressbar(bot, mode="determinate", length=140)
        self.progress.pack(side="right", padx=(10, 0))
        self.progress.pack_forget()

    def _build_right(self, parent):
        self.right_panel = tk.Frame(parent, width=368)
        self.right_panel.pack(side="right", fill="y")
        self.right_panel.pack_propagate(False)

        # 底部常驻导出区（无需滚动即可一键导出）
        self.export_sep = tk.Frame(self.right_panel, height=1)
        self.export_sep.pack(side="bottom", fill="x")
        self.export_dock = tk.Frame(self.right_panel, padx=12, pady=10)
        self.export_dock.pack(side="bottom", fill="x")
        self._themed_groups.append((self.export_dock, "panel"))
        self._build_export_dock(self.export_dock)

        # 上方可滚动检视区
        scroll_wrap = tk.Frame(self.right_panel)
        scroll_wrap.pack(side="top", fill="both", expand=True)
        self._themed_groups.append((scroll_wrap, "panel"))

        self.r_canvas = tk.Canvas(scroll_wrap, highlightthickness=0, bd=0)
        r_sb = ttk.Scrollbar(scroll_wrap, orient="vertical", command=self.r_canvas.yview)
        self.r_inner = tk.Frame(self.r_canvas)
        self.r_win = self.r_canvas.create_window((0, 0), window=self.r_inner, anchor="nw")
        self.r_canvas.configure(yscrollcommand=r_sb.set)
        self.r_canvas.pack(side="left", fill="both", expand=True)
        r_sb.pack(side="right", fill="y")

        self.r_inner.bind(
            "<Configure>", lambda _e: self.r_canvas.configure(scrollregion=self.r_canvas.bbox("all"))
        )
        self.r_canvas.bind(
            "<Configure>", lambda e: self.r_canvas.itemconfigure(self.r_win, width=e.width)
        )
        self.bind_all("<MouseWheel>", self._on_mouse_wheel)

        self._build_inspector_cards(self.r_inner)

    def _on_stage_click(self, _event):
        if self.preview_base is None:
            self.add_files()

    def _on_mouse_wheel(self, event):
        # 鼠标在滑块上时由滑块自己处理，不滚面板
        w = self.winfo_containing(event.x_root, event.y_root)
        cur = w
        while cur is not None:
            if isinstance(cur, FlatSlider):
                return
            if cur is self.r_canvas or cur is self.r_inner:
                self.r_canvas.yview_scroll(-int(event.delta / 120), "units")
                return
            if cur is self.q_canvas or cur is self.q_inner:
                self.q_canvas.yview_scroll(-int(event.delta / 120), "units")
                return
            cur = getattr(cur, "master", None)

    def _card(self, parent, title: str) -> tk.Frame:
        wrap = tk.Frame(parent)
        wrap.pack(fill="x", padx=12, pady=(10, 0))
        self._themed_groups.append((wrap, "panel"))

        hdr = tk.Label(wrap, text=title, font=(FONT_UI, 9, "bold"), anchor="w")
        hdr.pack(fill="x", pady=(0, 5))
        self._themed_groups.append((hdr, "panel_dim"))

        card = tk.Frame(wrap, padx=10, pady=10, highlightthickness=1)
        card.pack(fill="x")
        self._themed_groups.append((card, "card"))
        return card

    def _build_inspector_cards(self, parent):
        # 1. 相框主题与质感
        c1 = self._card(parent, "相框样式")
        theme_short = {
            "classic": "经典白",
            "dark": "暗夜黑",
            "warm": "暖相纸",
            "slate": "冷灰",
            "blur": "流光模糊",
        }
        seg_theme = SegmentedBar(
            c1,
            [(k, theme_short.get(k, v["label"])) for k, v in core.THEMES.items()],
            self.frame_theme_var,
            on_change=self._on_theme_change,
            palette=self.pal,
        )
        seg_theme.pack(fill="x", pady=(0, 6))
        self._segs.append(seg_theme)

        seg_layout = SegmentedBar(
            c1,
            [("classic", "左右经典"), ("center", "居中卡片")],
            self.layout_var,
            on_change=self.schedule_preview,
            palette=self.pal,
        )
        seg_layout.pack(fill="x", pady=(0, 8))
        self._segs.append(seg_layout)

        self.blur_slider = FlatSlider(
            c1, "模糊度", self.blur_var, 0.0, 100.0, step=5.0, fmt="{:.0f}%",
            default=65.0, on_change=self.schedule_preview, palette=self.pal,
        )
        self.blur_slider.pack(fill="x", pady=2)

        s_rad = FlatSlider(
            c1, "内圆角", self.radius_var, 0.0, 2.5, step=0.1, fmt="{:.1f}%",
            default=0.0, on_change=self.schedule_preview, palette=self.pal,
        )
        s_rad.pack(fill="x", pady=2)
        s_shd = FlatSlider(
            c1, "画廊影", self.shadow_var, 0.0, 100.0, step=5.0, fmt="{:.0f}%",
            default=0.0, on_change=self.schedule_preview, palette=self.pal,
        )
        s_shd.pack(fill="x", pady=2)
        self._sliders.extend([self.blur_slider, s_rad, s_shd])

        # 2. 识别与信息
        c2 = self._card(parent, "机身与参数")
        self.brand_values = ["自动"] + [
            core.BRANDS[k]["name"] for k in core.BRANDS
            if k != "unknown" and core.BRANDS[k]["name"]
        ]

        row = tk.Frame(c2)
        row.pack(fill="x", pady=3)
        self._themed_groups.append((row, "card"))
        lbl = tk.Label(row, text="品牌", width=5, anchor="w", font=(FONT_UI, 9))
        lbl.pack(side="left")
        self._themed_groups.append((lbl, "card_muted"))
        self.brand_cb = ttk.Combobox(
            row, textvariable=self.brand_var, state="readonly", values=self.brand_values
        )
        self.brand_cb.pack(side="left", fill="x", expand=True)
        self.brand_cb.bind("<<ComboboxSelected>>", lambda _e: self.on_brand_change())

        row = tk.Frame(c2)
        row.pack(fill="x", pady=3)
        self._themed_groups.append((row, "card"))
        lbl = tk.Label(row, text="机型", width=5, anchor="w", font=(FONT_UI, 9))
        lbl.pack(side="left")
        self._themed_groups.append((lbl, "card_muted"))
        self.model_cb = ttk.Combobox(row, textvariable=self.model_var)
        self.model_cb.pack(side="left", fill="x", expand=True)
        self.model_var.trace_add("write", lambda *_: self._model_typed())
        self._mk_btn(row, "自动", self.reset_auto_model, kind="ghost", side="left", padx=(5, 0))

        row = tk.Frame(c2)
        row.pack(fill="x", pady=3)
        self._themed_groups.append((row, "card"))
        lbl = tk.Label(row, text="镜头", width=5, anchor="w", font=(FONT_UI, 9))
        lbl.pack(side="left")
        self._themed_groups.append((lbl, "card_muted"))
        self.lens_entry = ttk.Entry(row, textvariable=self.lens_var)
        self.lens_entry.pack(side="left", fill="x", expand=True)
        self.lens_var.trace_add("write", lambda *_: self._lens_typed())
        self._mk_btn(row, "自动", self.reset_auto_lens, kind="ghost", side="left", padx=(5, 0))

        row = tk.Frame(c2)
        row.pack(fill="x", pady=3)
        self._themed_groups.append((row, "card"))
        lbl = tk.Label(row, text="模板", width=5, anchor="w", font=(FONT_UI, 9))
        lbl.pack(side="left")
        self._themed_groups.append((lbl, "card_muted"))
        self.tpl_entry = ttk.Entry(row, textvariable=self.tpl_var)
        self.tpl_entry.pack(side="left", fill="x", expand=True)
        self.tpl_var.trace_add("write", lambda *_: self.schedule_preview())

        pills_row = tk.Frame(c2)
        pills_row.pack(fill="x", pady=(6, 0))
        self._themed_groups.append((pills_row, "card"))
        for text, var in (
            ("镜头", self.show_lens),
            ("参数", self.show_meta),
            ("日期", self.show_date),
            ("标识", self.show_brand),
            ("分割线", self.divider_var),
        ):
            p = PillToggle(pills_row, text, var, on_change=self.schedule_preview, palette=self.pal)
            p.pack(side="left", padx=(0, 5), pady=2)
            self._pills.append(p)

        # 3. 版式比例与字体
        c3 = self._card(parent, "版式与字体")
        frow = tk.Frame(c3)
        frow.pack(fill="x", pady=(0, 6))
        self._themed_groups.append((frow, "card"))
        flbl = tk.Label(frow, text="字体", width=5, anchor="w", font=(FONT_UI, 9))
        flbl.pack(side="left")
        self._themed_groups.append((flbl, "card_muted"))
        self.font_cb = ttk.Combobox(
            frow,
            textvariable=self.font_var,
            state="readonly",
            values=[v["label"] for v in core.FONTS.values()],
        )
        self.font_cb.pack(side="left", fill="x", expand=True)
        self.font_cb.bind("<<ComboboxSelected>>", lambda _e: self.schedule_preview())

        for label, var, lo, hi, step, fmt, dft in (
            ("边距", self.border_var, 0.5, 15.0, 0.1, "{:.1f}%", 3.5),
            ("字号", self.scale_var, 50.0, 200.0, 1.0, "{:.0f}%", 100.0),
            ("标识", self.seal_var, 60.0, 260.0, 1.0, "{:.0f}%", 150.0),
        ):
            sl = FlatSlider(
                c3, label, var, lo, hi, step=step, fmt=fmt, default=dft,
                on_change=self._on_layout_change, palette=self.pal,
            )
            sl.pack(fill="x", pady=2)
            self._sliders.append(sl)

        # 4. 品牌标志
        c4 = self._card(parent, "品牌标志")
        self.logo_status_lbl = tk.Label(c4, text="当前：文字字标（默认）", anchor="w", font=(FONT_UI, 9))
        self.logo_status_lbl.pack(fill="x", pady=(0, 6))
        self._themed_groups.append((self.logo_status_lbl, "card_muted"))

        lf = tk.Frame(c4)
        lf.pack(fill="x")
        self._themed_groups.append((lf, "card"))
        self.logo_lst = tk.Listbox(lf, height=4, activestyle="none", bd=0, highlightthickness=1)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.logo_lst.yview)
        self.logo_lst.configure(yscrollcommand=sb.set)
        self.logo_lst.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        row = tk.Frame(c4)
        row.pack(fill="x", pady=(8, 0))
        self._themed_groups.append((row, "card"))
        self._mk_btn(row, "导入标志…", self.import_logo, kind="ghost", side="left")
        self._mk_btn(row, "删除", self.remove_logo, kind="ghost", side="left", padx=(5, 0))
        self._mk_btn(row, "打开目录", self.open_logo_dir, kind="ghost", side="right")

        # 底部留白
        spacer = tk.Frame(parent, height=12)
        spacer.pack(fill="x")
        self._themed_groups.append((spacer, "panel"))

    def _build_export_dock(self, parent):
        card = tk.Frame(parent, padx=10, pady=9, highlightthickness=1)
        card.pack(fill="x")
        self._themed_groups.append((card, "card"))

        seg_fmt = SegmentedBar(
            card, [("JPEG", "JPEG"), ("PNG", "PNG"), ("WebP", "WebP")],
            self.fmt_var, on_change=self._on_fmt_change, palette=self.pal,
        )
        seg_fmt.pack(fill="x", pady=(0, 6))
        self._segs.append(seg_fmt)

        self.q_slider = FlatSlider(
            card, "质量", self.q_var, 60.0, 100.0, step=1.0, fmt="{:.0f}",
            default=92.0, on_change=self.schedule_estimate, palette=self.pal,
        )
        self.q_slider.pack(fill="x", pady=2)
        self._sliders.append(self.q_slider)

        self.est_lbl = tk.Label(card, text="预计大小：—", anchor="w", font=(FONT_UI, 9))
        self.est_lbl.pack(fill="x", pady=(3, 5))
        self._themed_groups.append((self.est_lbl, "card_muted"))

        out_row = tk.Frame(card)
        out_row.pack(fill="x", pady=(0, 7))
        self._themed_groups.append((out_row, "card"))
        self.out_disp = tk.Label(out_row, text="输出：默认（原图目录/framed）", anchor="w", font=(FONT_UI, 8))
        self.out_disp.pack(side="left", fill="x", expand=True)
        self._themed_groups.append((self.out_disp, "card_dim"))
        self.outdir_var.trace_add("write", lambda *_: self._refresh_outdir_lbl())
        self._mk_btn(out_row, "目录…", self.pick_outdir, kind="ghost", side="right")

        act = tk.Frame(card)
        act.pack(fill="x")
        self._themed_groups.append((act, "card"))
        self.btn_export_one = self._mk_btn(
            act, "导出当前", self.export_current, kind="primary", side="left", expand=True, fill="x", padx=(0, 4)
        )
        self.btn_export_all = self._mk_btn(
            act, "导出全部", self.export_all, kind="ghost", side="left", expand=True, fill="x", padx=(4, 0)
        )
        self._refresh_outdir_lbl()

    # ------------------------------------------------------------- 主题应用
    def toggle_ui_mode(self):
        self.ui_mode = "light" if self.ui_mode == "dark" else "dark"
        self.pal = UI_PALETTES[self.ui_mode]
        self._apply_theme()
        self._apply_dwm_titlebar()
        self._render_queue_items()
        self.draw_preview()

    def _apply_theme(self):
        p = self.pal
        self.configure(bg=p["bg"])
        self.main_wrap.configure(bg=p["bg"])
        self.header.configure(bg=p["panel"])
        self.title_lbl.configure(bg=p["panel"], fg=p["ink"])
        self.subtitle_lbl.configure(bg=p["panel"], fg=p["dim"])
        self.hdr_sep.configure(bg=p["border"])
        self.sep_l.configure(bg=p["border"])
        self.sep_r.configure(bg=p["border"])

        self.left_panel.configure(bg=p["panel"])
        self.queue_title.configure(bg=p["panel"], fg=p["ink"])
        self.queue_count.configure(bg=p["panel"], fg=p["dim"])
        self.q_canvas.configure(bg=p["panel"])
        self.q_inner.configure(bg=p["panel"])
        self.q_empty_lbl.configure(bg=p["panel"], fg=p["dim"])

        self.center_panel.configure(bg=p["bg"])
        self.canvas.configure(bg=p["stage"], highlightbackground=p["stage_border"], highlightthickness=1)
        self.info_lbl.configure(bg=p["bg"], fg=p["muted"])

        self.right_panel.configure(bg=p["panel"])
        self.export_sep.configure(bg=p["border"])
        self.r_canvas.configure(bg=p["panel"])
        self.r_inner.configure(bg=p["panel"])

        self.logo_lst.configure(
            bg=p["panel"], fg=p["ink"], selectbackground=p["highlight_bg"],
            selectforeground=p["ink"], highlightbackground=p["border"],
        )

        self.theme_toggle_btn.configure(
            text="☀ 浅色界面" if self.ui_mode == "dark" else "🌙 暗色界面"
        )

        for w, role in self._themed_groups:
            if role == "panel":
                w.configure(bg=p["panel"])
            elif role == "panel_dim":
                w.configure(bg=p["panel"], fg=p["dim"])
            elif role == "bg":
                w.configure(bg=p["bg"])
            elif role == "card":
                w.configure(bg=p["card"], highlightbackground=p["border"])
            elif role == "card_muted":
                w.configure(bg=p["card"], fg=p["muted"])
            elif role == "card_dim":
                w.configure(bg=p["card"], fg=p["dim"])

        for sl in self._sliders:
            sl.apply_palette(p)
        for seg in self._segs:
            seg.apply_palette(p)
        for pill in self._pills:
            pill.apply_palette(p)

        for b, kind in self._action_btns:
            if kind == "primary":
                b.configure(
                    bg=p["accent"], fg=p["accent_ink"],
                    activebackground=p["accent_hover"], activeforeground=p["accent_ink"],
                )
            else:
                b.configure(
                    bg=p["btn"], fg=p["ink"],
                    activebackground=p["btn_hover"], activeforeground=p["ink"],
                )

        # ttk 控件样式 & 下拉弹窗色板
        self.option_add("*TCombobox*Listbox*Background", p["panel"])
        self.option_add("*TCombobox*Listbox*Foreground", p["ink"])
        self.option_add("*TCombobox*Listbox*selectBackground", p["highlight_bg"])
        self.option_add("*TCombobox*Listbox*selectForeground", p["ink"])
        self.style.configure(
            "TCombobox",
            fieldbackground=p["panel"],
            background=p["btn"],
            foreground=p["ink"],
            bordercolor=p["border"],
            lightcolor=p["border"],
            darkcolor=p["border"],
            arrowcolor=p["muted"],
            padding=4,
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", p["panel"]), ("focus", p["panel"])],
            foreground=[("readonly", p["ink"])],
            bordercolor=[("focus", p["highlight"])],
            selectbackground=[("readonly", p["panel"])],
            selectforeground=[("readonly", p["ink"])],
        )
        self.style.configure(
            "TEntry",
            fieldbackground=p["panel"],
            foreground=p["ink"],
            bordercolor=p["border"],
            lightcolor=p["border"],
            darkcolor=p["border"],
            insertcolor=p["ink"],
            padding=4,
        )
        self.style.map(
            "TEntry",
            bordercolor=[("focus", p["highlight"])],
        )
        self.style.configure(
            "Vertical.TScrollbar",
            background=p["card_alt"],
            troughcolor=p["panel"],
            bordercolor=p["panel"],
            arrowcolor=p["dim"],
        )
        self.style.configure(
            "Horizontal.TProgressbar",
            troughcolor=p["track"],
            background=p["highlight"],
            bordercolor=p["border"],
        )

    def _bind_shortcuts(self):
        def _not_editing(fn):
            def wrapper(event):
                if isinstance(self.focus_get(), (tk.Entry, ttk.Entry, ttk.Combobox)):
                    return
                fn()
                return "break"
            return wrapper

        self.bind("<Left>", _not_editing(self.prev_photo))
        self.bind("<Up>", _not_editing(self.prev_photo))
        self.bind("<Right>", _not_editing(self.next_photo))
        self.bind("<Down>", _not_editing(self.next_photo))
        self.bind("<Delete>", _not_editing(self.remove_current))
        self.bind("<Control-o>", lambda _e: self.add_files())
        self.bind("<Control-s>", lambda _e: self.export_current())
        self.bind("<Control-S>", lambda _e: self.export_all())
        self.bind("<Control-r>", _not_editing(self.reset_layout))
        self.bind("<Control-d>", _not_editing(self.toggle_ui_mode))

    # ------------------------------------------------------------- 队列与文件
    def add_files(self):
        paths = filedialog.askopenfilenames(
            title="选择照片",
            filetypes=[("图片", "*.jpg *.jpeg *.png *.tif *.tiff *.webp *.bmp"), ("所有文件", "*.*")],
        )
        self._append([Path(p) for p in paths])

    def add_folder(self):
        d = filedialog.askdirectory(title="选择照片文件夹")
        if not d:
            return
        files = sorted(p for p in Path(d).iterdir() if p.is_file() and p.suffix.lower() in IMG_EXT)
        self._append(files)

    def _append(self, paths: list[Path]):
        added = 0
        for p in paths:
            if p not in self.files:
                self.files.append(p)
                added += 1
        self._render_queue_items()
        if self.files and self.cur < 0:
            self.load_index(0)
        elif added:
            self.info_lbl.configure(text=f"已添加 {added} 张照片，共 {len(self.files)} 张")

    def clear_files(self):
        self.files.clear()
        self.file_summaries.clear()
        self.cur = -1
        self.src_path = None
        self.meta = {}
        self.full_img = None
        self.preview_base = None
        self._render_queue_items()
        self.draw_preview()
        self.info_lbl.configure(text="拖入照片 / 文件夹到窗口，或点击左下「+ 照片」")
        self.est_lbl.configure(text="预计大小：—")
        self._update_logo_status()

    def remove_current(self):
        if not (0 <= self.cur < len(self.files)):
            return
        self.remove_at(self.cur)

    def remove_at(self, idx: int):
        if not (0 <= idx < len(self.files)):
            return
        p = self.files.pop(idx)
        self.file_summaries.pop(p, None)
        if not self.files:
            self.clear_files()
            return
        nxt = min(idx, len(self.files) - 1)
        self.load_index(nxt)

    def prev_photo(self):
        if self.files and self.cur > 0:
            self.load_index(self.cur - 1)

    def next_photo(self):
        if self.files and self.cur < len(self.files) - 1:
            self.load_index(self.cur + 1)

    def _render_queue_items(self):
        for w in self.q_inner.winfo_children():
            if w is not self.q_empty_lbl:
                w.destroy()

        self.queue_count.configure(text=f"{len(self.files)} 张")
        if not self.files:
            self.q_empty_lbl.pack(fill="x", padx=8)
            return
        self.q_empty_lbl.pack_forget()

        p = self.pal
        for i, fp in enumerate(self.files):
            active = (i == self.cur)
            bg = p["highlight_bg"] if active else p["panel"]
            fg = p["ink"] if active else p["muted"]
            sub_fg = p["muted"] if active else p["dim"]

            row = tk.Frame(self.q_inner, bg=bg, cursor="hand2", padx=8, pady=6)
            row.pack(fill="x", padx=4, pady=1)

            bar = tk.Frame(row, width=3, bg=p["highlight"] if active else bg)
            bar.pack(side="left", fill="y", padx=(0, 8))

            info = tk.Frame(row, bg=bg)
            info.pack(side="left", fill="both", expand=True)

            name_lbl = tk.Label(
                info, text=fp.name, bg=bg, fg=fg,
                font=(FONT_UI, 9, "bold" if active else "normal"), anchor="w",
            )
            name_lbl.pack(fill="x")

            sub_txt = self.file_summaries.get(fp)
            if not sub_txt:
                try:
                    sub_txt = core.format_size(fp.stat().st_size / 1024.0)
                except Exception:
                    sub_txt = ""
            sub_lbl = tk.Label(info, text=sub_txt, bg=bg, fg=sub_fg, font=(FONT_UI, 8), anchor="w")
            sub_lbl.pack(fill="x")

            del_lbl = tk.Label(row, text="×", bg=bg, fg=p["dim"], font=(FONT_UI, 10), padx=4, cursor="hand2")
            del_lbl.pack(side="right")

            for w in (row, bar, info, name_lbl, sub_lbl):
                w.bind("<Button-1>", lambda _e, idx=i: self.load_index(idx))
            del_lbl.bind("<Button-1>", lambda _e, idx=i: self.remove_at(idx))

    def load_index(self, i: int):
        if not (0 <= i < len(self.files)):
            return
        self.cur = i
        self.src_path = self.files[i]
        try:
            self.full_img, self.meta = core.load_image_with_meta(self.src_path)
        except Exception as e:
            self.info_lbl.configure(text=f"读取失败：{self.src_path.name} ({e})")
            return

        self.meta["detected_brand"] = self.meta.get("brand", "unknown")

        if self.auto_brand:
            self._sync_brand_ui()
        else:
            self._apply_brand_override()

        # 写入列表副标题摘要
        bname = core.BRANDS.get(self.meta.get("brand", "unknown"), {}).get("name", "")
        model_s = self.model_display()
        cam_s = f"{bname} {model_s}".strip() if model_s else bname
        exp_parts = [x for x in (self.meta.get("focal"), self.meta.get("aperture"), self.meta.get("shutter")) if x]
        summary = " · ".join(x for x in (cam_s, " ".join(exp_parts[:2])) if x)
        if not summary:
            summary = f"{self.full_img.width}×{self.full_img.height}"
        self.file_summaries[self.src_path] = summary
        self._render_queue_items()

        if self.auto_model:
            self.model_var.set(self.model_display())
        self.model_cb.configure(values=self.model_values())
        if self.auto_lens:
            self.lens_var.set(self.meta.get("lens", ""))

        self.preview_base = self.full_img.copy()
        self.preview_base.thumbnail((PREVIEW_MAX, PREVIEW_MAX), Image.LANCZOS)
        self._update_logo_status()
        self.schedule_estimate()
        self.draw_preview()

    # ------------------------------------------------------------- 品牌与参数
    def _sync_brand_ui(self):
        self.brand_var.set("自动")

    def _apply_brand_override(self):
        name = self.brand_var.get()
        if name in ("自动", ""):
            self.auto_brand = True
            self.meta["brand"] = self.meta.get("detected_brand", "unknown")
        else:
            self.auto_brand = False
            for k, v in core.BRANDS.items():
                if v["name"] == name:
                    self.meta["brand"] = k
                    break
        self.model_cb.configure(values=self.model_values())

    def on_brand_change(self):
        if not self.meta:
            self.auto_brand = self.brand_var.get() in ("自动", "")
            return
        self._apply_brand_override()
        if self.auto_model:
            self.model_var.set(self.model_display())
        self._update_logo_status()
        self.schedule_preview()

    def model_values(self):
        b = self.meta.get("brand", "unknown")
        return core.COMMON_MODELS.get(b, [])

    def model_display(self):
        b = self.meta.get("brand", "unknown")
        return core.norm_model(b, self.meta.get("raw_model", "")) or self.meta.get("raw_model", "")

    def _model_typed(self):
        if self.meta and self.model_var.get() != self.model_display():
            self.auto_model = False
        self.schedule_preview()

    def _lens_typed(self):
        if self.meta and self.lens_var.get() != self.meta.get("lens", ""):
            self.auto_lens = False
        self.schedule_preview()

    def reset_auto_model(self):
        self.auto_model = True
        if self.meta:
            self.model_var.set(self.model_display())
        self.schedule_preview()

    def reset_auto_lens(self):
        self.auto_lens = True
        if self.meta:
            self.lens_var.set(self.meta.get("lens", ""))
        self.schedule_preview()

    def _sync_blur_slider_state(self):
        self.blur_slider.set_enabled(self.frame_theme_var.get() == "blur")

    def _on_theme_change(self):
        th = self.frame_theme_var.get()
        self._sync_blur_slider_state()
        # 切到流光模糊时，若仍为平直初始值则自动给出一套悬浮流光推荐参数
        if th == "blur" and self.radius_var.get() < 0.05 and self.shadow_var.get() < 1.0:
            if self.border_var.get() <= 4.0:
                self.border_var.set(8.0)
            self.radius_var.set(1.4)
            self.shadow_var.set(65.0)
            self.layout_var.set("center")
        self.schedule_preview()
        self.schedule_estimate()

    def _font_key(self) -> str:
        cur = self.font_var.get()
        for k, v in core.FONTS.items():
            if v["label"] == cur:
                return k
        return "default"

    def reset_layout(self):
        self.frame_theme_var.set("classic")
        self.layout_var.set("classic")
        self.font_var.set(core.FONTS["default"]["label"])
        self.blur_var.set(65.0)
        self.border_var.set(3.5)
        self.scale_var.set(100.0)
        self.seal_var.set(150.0)
        self.radius_var.set(0.0)
        self.shadow_var.set(0.0)
        self.divider_var.set(False)
        self._sync_blur_slider_state()
        self.schedule_preview()
        self.schedule_estimate()

    def _on_layout_change(self):
        self.schedule_preview()
        self.schedule_estimate()

    def _on_fmt_change(self):
        self.q_slider.set_enabled(self.fmt_var.get() != "PNG")
        self.schedule_estimate()

    def _refresh_outdir_lbl(self):
        d = self.outdir_var.get().strip()
        if not d:
            self.out_disp.configure(text="输出：默认（原图目录/framed）")
        else:
            short = d if len(d) <= 28 else "…" + d[-26:]
            self.out_disp.configure(text=f"输出：{short}")

    # ------------------------------------------------------------- 选项与预览
    def options(self) -> core.Options:
        o = core.Options()
        o.theme = self.frame_theme_var.get()
        o.layout = self.layout_var.get()
        o.font = self._font_key()
        o.blur = self.blur_var.get() / 100.0
        o.border = max(0.003, self.border_var.get() / 100.0)
        o.scale = self.scale_var.get() / 100.0
        o.seal_scale = self.seal_var.get() / 100.0
        o.logo_scale = o.seal_scale * 0.35
        o.radius = self.radius_var.get() / 100.0
        o.shadow = self.shadow_var.get() / 100.0
        o.divider = self.divider_var.get()
        o.template = self.tpl_var.get()
        o.show_lens = self.show_lens.get()
        o.show_meta = self.show_meta.get()
        o.show_date = self.show_date.get()
        o.show_brand = self.show_brand.get()
        if not self.auto_model:
            o.model_override = self.model_var.get()
        if not self.auto_lens:
            o.lens_override = self.lens_var.get()
        return o

    def current_logo(self):
        brand = self.meta.get("brand", "unknown")
        path, seal = core.find_logo(self.logo_dir, brand)
        if not path:
            return None, False
        try:
            return core.load_logo(path, 480, seal=seal), seal
        except Exception:
            return None, False

    def schedule_preview(self):
        if self._preview_job:
            self.after_cancel(self._preview_job)
        self._preview_job = self.after(60, self.draw_preview)

    def draw_preview(self):
        self._preview_job = None
        cw = max(self.canvas.winfo_width(), 200)
        ch = max(self.canvas.winfo_height(), 200)
        self.canvas.delete("all")

        if self.preview_base is None:
            p = self.pal
            self.canvas.configure(cursor="hand2")
            # 空态工作台卡片
            bw, bh = min(400, cw - 40), min(196, ch - 40)
            x0, y0 = (cw - bw) // 2, (ch - bh) // 2
            self.canvas.create_rectangle(
                x0, y0, x0 + bw, y0 + bh,
                fill=p["panel"], outline=p["border"], dash=(6, 4), width=1.5,
            )
            self.canvas.create_text(
                cw // 2, cy := y0 + bh // 2 - 16,
                text="点击或拖入照片 / 文件夹到这里", fill=p["ink"], font=(FONT_UI, 11, "bold"),
            )
            self.canvas.create_text(
                cw // 2, cy + 28,
                text="支持 JPEG · PNG · TIFF · WebP · 拖入 SVG 可绑定品牌标志",
                fill=p["dim"], font=(FONT_UI, 9),
            )
            return
        self.canvas.configure(cursor="arrow")

        try:
            lg, seal = self.current_logo()
            out = core.render(self.preview_base, self.meta, self.options(), lg, seal)
        except Exception as e:
            self.info_lbl.configure(text=f"预览失败：{e}")
            return

        pad = 24
        vw = max(120, cw - pad * 2)
        vh = max(120, ch - pad * 2)
        view = out.copy()
        view.thumbnail((vw, vh), Image.LANCZOS)

        # 舞台上给整张卡片加一层淡淡的实体投影
        cx, cy = cw // 2, ch // 2
        vx, vy = cx - view.width // 2, cy - view.height // 2
        shadow_col = "#07080A" if self.ui_mode == "dark" else "#CACAC4"
        self.canvas.create_rectangle(
            vx + 4, vy + 6, vx + view.width + 4, vy + view.height + 6,
            fill=shadow_col, outline="",
        )

        self._tkimg = ImageTk.PhotoImage(view)
        self.canvas.create_image(cx, cy, image=self._tkimg, anchor="center")

        m = self.meta
        W, H = self.full_img.size
        short = min(W, H)
        margin = max(6, round(short * (self.border_var.get() / 100.0)))
        est_w = W + margin * 2
        ratio = out.height / max(1, out.width)
        est_h = round(est_w * ratio)

        parts = [
            f"{self.cur + 1}/{len(self.files)} {self.src_path.name}",
            f"{m.get('make', '')} {m.get('raw_model', '')}".strip(),
            m.get("lens", ""),
            f"原图 {W}×{H} → 输出约 {est_w}×{est_h}",
        ]
        self.info_lbl.configure(text="   ·   ".join(x for x in parts if x))

    def schedule_estimate(self):
        if self._est_job:
            self.after_cancel(self._est_job)
        self._est_job = self.after(160, self.update_estimate)

    def update_estimate(self):
        self._est_job = None
        if self.full_img is None:
            return
        try:
            q = int(self.q_var.get())
            fmt = self.fmt_var.get()
            border = max(0.003, self.border_var.get() / 100.0)
            kb = core.estimate_kb(self.full_img, q, border=border, fmt=fmt)
            orig_kb = self.src_path.stat().st_size / 1024.0
            self.est_lbl.configure(
                text=f"预计大小：约 {core.format_size(kb)}（原图 {core.format_size(orig_kb)}）"
            )
        except Exception:
            self.est_lbl.configure(text="预计大小：—")

    # ------------------------------------------------------------- 导出
    def pick_outdir(self):
        d = filedialog.askdirectory(title="选择输出目录")
        if d:
            self.outdir_var.set(d)

    def _out_dir_for(self, p: Path) -> Path:
        d = self.outdir_var.get().strip()
        return Path(d) if d else (p.parent / "framed")

    def _ext_for(self, fmt: str) -> str:
        return {"JPEG": ".jpg", "PNG": ".png", "WebP": ".webp"}.get(fmt, ".jpg")

    def _export_one(self, p: Path, out_dir: Path, q: int, fmt: str, opts: core.Options,
                    logo_dir: Path, meta: dict | None = None) -> Path:
        im, read_m = core.load_image_with_meta(p)
        meta = meta if meta is not None else read_m
        path, seal = core.find_logo(logo_dir, meta.get("brand", "unknown"))
        lg = None
        if path:
            try:
                lg = core.load_logo(path, 600, seal=seal)
            except Exception:
                lg = None
        out = core.render(im, meta, opts, lg, seal)
        out_dir.mkdir(parents=True, exist_ok=True)
        dst = out_dir / f"{p.stem}_wm{self._ext_for(fmt)}"
        core.save_image(out, dst, q, fmt)
        return dst

    def export_current(self):
        if not self.files or self.cur < 0:
            return
        q = int(self.q_var.get())
        fmt = self.fmt_var.get()
        p = self.files[self.cur]
        try:
            dst = self._export_one(
                p, self._out_dir_for(p), q, fmt, self.options(), self.logo_dir, dict(self.meta)
            )
            self.info_lbl.configure(text=f"已导出：{dst}")
        except Exception as e:
            messagebox.showerror(APP_NAME, f"导出失败：{e}")

    def export_all(self):
        if not self.files or self._exporting:
            return
        self._exporting = True
        self.btn_export_one.configure(state="disabled")
        self.btn_export_all.configure(state="disabled")
        q = int(self.q_var.get())
        fmt = self.fmt_var.get()
        files = list(self.files)
        opts = self.options()
        logo_dir = self.logo_dir
        out_override = self.outdir_var.get().strip()
        brand_override = "" if self.auto_brand else self.brand_var.get()

        self.progress.configure(maximum=len(files), value=0)
        self.progress.pack(side="right", padx=(10, 0))
        self.info_lbl.configure(text=f"正在批量导出 0/{len(files)}…")

        def work():
            ok = 0
            errs = []
            last_dir = None
            for i, p in enumerate(files, 1):
                try:
                    im, meta = core.load_image_with_meta(p)
                    if brand_override not in ("自动", ""):
                        for k, v in core.BRANDS.items():
                            if v["name"] == brand_override:
                                meta["brand"] = k
                                break
                    path, seal = core.find_logo(logo_dir, meta.get("brand", "unknown"))
                    lg = None
                    if path:
                        try:
                            lg = core.load_logo(path, 600, seal=seal)
                        except Exception:
                            lg = None
                    out = core.render(im, meta, opts, lg, seal)
                    out_dir = Path(out_override) if out_override else (p.parent / "framed")
                    out_dir.mkdir(parents=True, exist_ok=True)
                    dst = out_dir / f"{p.stem}_wm{self._ext_for(fmt)}"
                    core.save_image(out, dst, q, fmt)
                    last_dir = out_dir
                    ok += 1
                except Exception as e:
                    errs.append(f"{p.name}: {e}")
                self.after(
                    0,
                    lambda idx=i, name=p.name: (
                        self.progress.configure(value=idx),
                        self.info_lbl.configure(text=f"正在导出 {idx}/{len(files)}：{name}"),
                    ),
                )

            def finish():
                self._exporting = False
                self.btn_export_one.configure(state="normal")
                self.btn_export_all.configure(state="normal")
                self.progress.pack_forget()
                msg = f"批量完成 {ok}/{len(files)} 张"
                self.info_lbl.configure(text=msg + (f" · 目录：{last_dir}" if last_dir else ""))
                if errs:
                    messagebox.showwarning(APP_NAME, msg + "\n\n失败：\n" + "\n".join(errs[:8]))
                elif last_dir and messagebox.askyesno(APP_NAME, f"{msg}\n\n是否打开输出目录？"):
                    self._open_path(last_dir)

            self.after(0, finish)

        threading.Thread(target=work, daemon=True).start()

    def _open_path(self, path: Path):
        try:
            if sys.platform == "win32":
                os.startfile(str(path))
        except Exception:
            pass

    # ------------------------------------------------------------- 标志管理
    def _update_logo_status(self):
        brand = self.meta.get("brand", "unknown")
        if brand == "unknown":
            self.logo_status_lbl.configure(text="当前未识别品牌，将使用文字字标")
            return
        path, seal = core.find_logo(self.logo_dir, brand)
        if path:
            kind = "完整色标" if seal else "单色字标"
            self.logo_status_lbl.configure(text=f"当前匹配：{path.name}（{kind}）")
        else:
            bname = core.BRANDS.get(brand, {}).get("name") or brand
            self.logo_status_lbl.configure(text=f"{bname} 暂无图片标志，自动用文字字标")

    def _refresh_logo_list(self):
        self.logo_lst.delete(0, "end")
        if not self.logo_dir.exists():
            return
        for p in sorted(self.logo_dir.iterdir()):
            if p.suffix.lower() in {".svg", ".png", ".jpg", ".jpeg", ".webp"}:
                self.logo_lst.insert("end", p.name)
        self._update_logo_status()

    def open_logo_dir(self):
        self.logo_dir.mkdir(parents=True, exist_ok=True)
        self._open_path(self.logo_dir)

    def import_logo(self, prefill_path: Path | None = None):
        if prefill_path is not None:
            src = Path(prefill_path)
        else:
            p = filedialog.askopenfilename(
                title="选择品牌标志（建议 SVG 或透明 PNG）",
                filetypes=[("标志文件", "*.svg *.png *.jpg *.jpeg *.webp"), ("所有文件", "*.*")],
            )
            if not p:
                return
            src = Path(p)
        brands = [k for k in core.BRANDS if k != "unknown"]
        pal = self.pal

        dlg = tk.Toplevel(self)
        dlg.title("绑定品牌标志")
        dlg.configure(bg=pal["panel"])
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()

        tk.Label(
            dlg, text=f"文件：{src.name}", bg=pal["panel"], fg=pal["ink"],
            font=(FONT_UI, 10, "bold"), anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 8))

        tk.Label(
            dlg, text="绑定品牌", bg=pal["panel"], fg=pal["muted"], font=(FONT_UI, 9), anchor="w"
        ).pack(fill="x", padx=16)

        cur_brand = self.meta.get("brand", "nikon")
        cb = ttk.Combobox(
            dlg, state="readonly",
            values=[f"{core.BRANDS[k]['name'] or k} ({k})" for k in brands], width=30,
        )
        cb.pack(padx=16, pady=(4, 10))
        cb.current(brands.index(cur_brand) if cur_brand in brands else 0)

        mode_var = tk.StringVar(value="seal" if "seal" in src.stem.lower() else "wordmark")
        seg = SegmentedBar(
            dlg,
            [("wordmark", "单色字标（自动反色）"), ("seal", "完整色标（保留原色）")],
            mode_var, palette=pal,
        )
        seg.pack(fill="x", padx=16, pady=(0, 14))

        def okay():
            key = brands[cb.current()]
            suffix = src.suffix.lower()
            kind = mode_var.get()
            for old in self.logo_dir.glob(f"{key}-*.*"):
                old.unlink()
            for old in self.logo_dir.glob(f"{key}.*"):
                old.unlink()
            dst = self.logo_dir / f"{key}-{kind}{suffix}"
            dst.write_bytes(src.read_bytes())
            self._refresh_logo_list()
            dlg.destroy()
            self.schedule_preview()

        btns = tk.Frame(dlg, bg=pal["panel"])
        btns.pack(fill="x", padx=16, pady=(0, 14))
        tk.Button(
            btns, text="取消", command=dlg.destroy, relief="flat", bd=0,
            bg=pal["btn"], fg=pal["ink"], padx=14, pady=6, cursor="hand2",
        ).pack(side="right")
        tk.Button(
            btns, text="保存绑定", command=okay, relief="flat", bd=0,
            bg=pal["accent"], fg=pal["accent_ink"], font=(FONT_UI, 9, "bold"),
            padx=14, pady=6, cursor="hand2",
        ).pack(side="right", padx=(0, 8))

    def remove_logo(self):
        sel = self.logo_lst.curselection()
        if not sel:
            return
        name = self.logo_lst.get(sel[0])
        (self.logo_dir / name).unlink(missing_ok=True)
        self._refresh_logo_list()
        self.schedule_preview()


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(run_selftest())
    ensure_logos(app_dir() / "logos")
    App().mainloop()
