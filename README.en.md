# Eazy Watermarker

### Camera card, straight out of your EXIF

**Offline · no upload · brand detected from EXIF**

[![Version](https://img.shields.io/badge/version-1.1.0-brightgreen)](https://github.com/AshClear/Eazy-Watermarker/releases)
[![License](https://img.shields.io/badge/license-MIT-yellow)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-3776AB)](https://www.python.org)
[![EXE](https://img.shields.io/badge/exe-24.5%20MB-blue)](https://github.com/AshClear/Eazy-Watermarker/releases)

| Desktop (dark gallery) | Web (offline single-file) |
|---|---|
| ![Desktop](docs/screenshot-gui.png) | ![Web](docs/screenshot.png) |

<p align="center">
  <img src="docs/example-blur.jpg" width="420" alt="Blur backdrop & centered card showcase" />
</p>

<p align="center"><sub>Showcase: Blur backdrop · Centered card · Nikon Z6III · NIKKOR Z 24-120mm f/4 S</sub></p>

![Classic Example](docs/example.png)

> Photos never leave the machine. No brand logos are bundled (trademarks); the app falls back to text wordmarks, and a helper script can fetch them.

---

## Why

Filling in body, lens and exposure by hand, then nudging margins until they line up, is the boring part. Eazy Watermarker reads EXIF and lays out the card for you — **photo in, card out.**

| | |
|---|---|
| 🏷️ **Knows your body** | `NIKON Z6_3` → `Z6III`, `ILCE-7CM2` → `α7C II`, `EOS R6m2` → `EOS R6 Mark II` |
| 📐 **Proportional layout** | Border, type and mark scale from the short edge — identical at 1200 px and 6000 px |
| 🎨 **Five frames** | Classic white / dark / warm paper / cool slate / **blur backdrop**, with matching palette & auto-tinted wordmarks |
| 🧭 **Two layouts** | Switch between **classic split** and **centered card** in one click |
| ✍️ **Nine curated fonts** | Includes 7 free, open-source (SIL OFL 1.1) photography fonts: Poppins, Playfair Display, Lora, IBM Plex Mono, Oswald, Cinzel, Caveat |
| 🧱 **Adjustable finish** | Rounded corners, drop shadow and a hairline divider, each optional |
| 🖼️ **Optional logos** | `-seal` keeps full colour, `-wordmark` is keyed to transparent and recoloured |
| 🧩 **Never empty** | Without a logo file it draws a text wordmark — same layout |
| 🖱️ **Drag anything in** | Photos, folders and logo files can be dropped onto the window |
| 🎚️ **Knows the size** | Quality slider with a live MB estimate and output dimensions |

---

## Three ways to run

**1. Windows exe** — grab `EazyWatermarker.exe` from [Releases](https://github.com/AshClear/Eazy-Watermarker/releases).

**2. Offline web page**

```bash
python src/make_web.py     # -> build/web/index.html
```

Single file, no server, works from the filesystem. Supports dark/light UI.

**3. CLI**

```bash
python src/cli.py photos -o out
python src/cli.py a.jpg -o out --theme blur --layout center --border 8 --radius 1.4 --shadow 65 --font playfair
python src/cli.py photos --brand sony --model "α7 IV" --seal 130 -f webp -j 4
```

---

## Brand logos

Not bundled — they are trademarks. Three options:

1. **Do nothing** → text wordmark, same layout.
2. **Fetch them**

   ```bash
   python src/fetch_logos.py --list
   python src/fetch_logos.py --all                    # Wikimedia originals
   python src/fetch_logos.py --all --source jsdelivr  # works in mainland China
   ```

3. **Drop your own files** into `logos/`:

   ```
   nikon-seal.svg      full colour mark, kept as-is
   sony-wordmark.svg   wordmark, keyed + recoloured
   canon-logo.svg      alias of wordmark
   ```

Lookup order: `<brand>-seal.*` → `<brand>-wordmark.*` → `<brand>-logo.*` → `<brand>.*`

---

## Options

| Option | Default | Range | Notes |
|---|---|---|---|
| Border | 3.5% | 0.5–15% | share of the short edge |
| Type size | 100% | 50–200% | scales the whole text block |
| Mark size | 150% | 60–260% | mark height = text block × value |
| Blur | 65% | 0–100% | Gaussian backdrop blur (`blur` theme) |
| Corner radius | 0% | 0–2.5% | rounded photo corners |
| Shadow | 0 | 0–100% | drop shadow under the photo |
| Frame | classic | 5 themes | classic / dark / warm / slate / blur |
| Layout | classic | 2 modes | classic split / centered card |
| Font | default | 9 styles | includes 7 free SIL OFL 1.1 fonts |
| Quality | 92 | 60–100 | JPEG / WebP quality |

Template placeholders: `{focal}` `{aperture}` `{shutter}` `{iso}` `{make}` `{lens}`

---

## Build

```bash
pip install -r requirements.txt       # core: Pillow only
pip install -r requirements-svg.txt   # optional: SVG logo rendering
python src/gui.py
```

The core, the web build and the CLI need only Pillow. `svglib / reportlab / rlPyCairo` are used exclusively for SVG logos; without them the app falls back to text wordmarks instead of failing.

Windows package:

```bat
build.bat
```

CI builds the exe on every `v*` tag and attaches it to a release.

---

## Layout

```
src/
  core.py            EXIF, model normalisation, themes, layout, logo handling, size estimate
  gui.py             desktop UI (custom flat widgets, dark title bar, drag & drop, prefs)
  cli.py             batch CLI
  make_web.py        template + logos -> single-file HTML
  fetch_logos.py     optional logo fetcher
  web_template.html  web UI (Canvas)
```

## License

MIT, Copyright (c) 2026 AshClear. Brand names and logos belong to their owners and are not bundled.
