"""Generate 12 visual engineering spec-sheet PNGs and benchmark OCR-chunking vs ColPali-style patch MaxSim."""
import os
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SPEC_PAGES = [
    {"id": "PAGE-01", "part": "VX-4420-D", "title": "VX-4420-D Interferometer Calibration Sheet",
     "rows": [("Wavelength", "633 nm He-Ne"), ("Thermal Drift", "+/- 0.08 um / 8h"), ("Span", "30.0 m vacuum"), ("Fault Code", "ERR-OPT-490")],
     "chart_label": "Drift (nm) vs Temp", "chart_vals": [18, 22, 31, 44, 62, 78], "accent": (56, 189, 248)},
    {"id": "PAGE-02", "part": "VX-4420-B", "title": "VX-4420-B Interferometer Calibration Sheet",
     "rows": [("Wavelength", "532 nm DPSS"), ("Thermal Drift", "+/- 0.80 um / 8h"), ("Span", "18.5 m granite"), ("Fault Code", "ERR-OPT-409")],
     "chart_label": "Drift (nm) vs Temp", "chart_vals": [90, 140, 260, 410, 620, 790], "accent": (244, 114, 182)},
    {"id": "PAGE-03", "part": "VX-4420-K", "title": "VX-4420-K Sub-Nanometer Piezo Loop Sheet",
     "rows": [("Wavelength", "532 nm Locked"), ("Thermal Drift", "+/- 0.03 um / 8h"), ("Span", "10.0 m active"), ("Fault Code", "ERR-OPT-588")],
     "chart_label": "Noise Floor (pm)", "chart_vals": [8, 9, 11, 14, 19, 28], "accent": (52, 211, 153)},
    {"id": "PAGE-04", "part": "PZ-8810-L", "title": "PZ-8810-L Nanopositioner Hysteresis Curve",
     "rows": [("Travel Range", "500 um closed"), ("Resolution", "1.5 nm optical"), ("Payload", "9.0 kg max"), ("Procedure", "CAL-77D")],
     "chart_label": "Hysteresis (nm)", "chart_vals": [12, 28, 45, 58, 41, 19], "accent": (251, 191, 36)},
    {"id": "PAGE-05", "part": "PZ-8810-Z2", "title": "PZ-8810-Z2 High-Bandwidth Flexure Stage",
     "rows": [("Travel Range", "80 um flexure"), ("Resolution", "0.2 nm cap"), ("Resonance", "340 Hz unloaded"), ("Procedure", "CAL-80Z")],
     "chart_label": "Gain (dB) vs Hz", "chart_vals": [98, 96, 92, 85, 70, 48], "accent": (167, 139, 250)},
    {"id": "PAGE-06", "part": "CR-310-K", "title": "CR-310-K 4.2K Helium Mirror Mount",
     "rows": [("Setpoint", "4.2 K closed-He"), ("Stability", "+/- 0.8 mK"), ("Flexure", "Be-Cu kinematic"), ("Gasket", "SEAL-904")],
     "chart_label": "Cooldown (K)", "chart_vals": [295, 190, 95, 38, 11, 4], "accent": (56, 189, 248)},
    {"id": "PAGE-07", "part": "CR-310-Q", "title": "CR-310-Q Superfluid 2.1K Bath Mount",
     "rows": [("Setpoint", "2.1 K superfluid"), ("Stability", "+/- 0.3 mK"), ("Flexure", "Ti Grade-5"), ("Gasket", "SEAL-919")],
     "chart_label": "Bath Pressure", "chart_vals": [100, 82, 60, 41, 22, 12], "accent": (34, 211, 238)},
    {"id": "PAGE-08", "part": "WF-905-HR", "title": "WF-905-HR 128x128 Wavefront Sensor",
     "rows": [("Band", "450-850 nm"), ("Microlens", "128x128 array"), ("Accuracy", "lambda/80 RMS"), ("Alarm", "ERR-WF-249")],
     "chart_label": "Zernike RMS", "chart_vals": [65, 42, 30, 21, 15, 11], "accent": (244, 114, 182)},
    {"id": "PAGE-09", "part": "WF-905-DUV", "title": "WF-905-DUV 193nm Lithography Sensor",
     "rows": [("Band", "157-266 nm"), ("Frame Rate", "1800 Hz burst"), ("Accuracy", "lambda/60 RMS"), ("Alarm", "ERR-WF-228")],
     "chart_label": "Transmission %", "chart_vals": [99, 98, 97, 95, 94, 93], "accent": (251, 191, 36)},
    {"id": "PAGE-10", "part": "OB-1250-D", "title": "OB-1250-D ISO-3 Active Isolation Bench",
     "rows": [("Dimensions", "1.8 x 4.2 m"), ("Natural Freq", "0.6 Hz vert"), ("Load Rating", "3400 kg static"), ("Supply", "80 psi N2")],
     "chart_label": "Transmissibility", "chart_vals": [95, 62, 28, 12, 6, 4], "accent": (52, 211, 153)},
    {"id": "PAGE-11", "part": "OB-1300-Z", "title": "OB-1300-Z ISO-2 Ultra-Heavy Bench",
     "rows": [("Dimensions", "2.4 x 4.8 m"), ("Natural Freq", "0.45 Hz vert"), ("Load Rating", "5100 kg static"), ("Supply", "90 psi N2")],
     "chart_label": "Transmissibility", "chart_vals": [88, 45, 18, 8, 4, 2], "accent": (167, 139, 250)},
    {"id": "PAGE-12", "part": "SOP-CLN-112", "title": "SOP-CLN-112 ISO-2 CO2 Snow Jet Protocol",
     "rows": [("Cleanroom", "ISO-2 Bay"), ("Particle Cap", "0.1um <= 100/m3"), ("Medium", "CO2 snow jet"), ("Audit", "Every 7 days")],
     "chart_label": "Particle Count", "chart_vals": [92, 74, 58, 41, 29, 18], "accent": (56, 189, 248)},
]

VISUAL_QUERIES = [
    ("VQ01", "spec sheet table for VX-4420-D showing +/- 0.08 um drift and ERR-OPT-490", "PAGE-01"),
    ("VQ02", "interferometer calibration sheet with 0.80 um thermal drift and ERR-OPT-409", "PAGE-02"),
    ("VQ03", "sub-nanometer piezo loop VX-4420-K with 0.03 um drift", "PAGE-03"),
    ("VQ04", "PZ-8810-L hysteresis chart with 500 um travel and CAL-77D", "PAGE-04"),
    ("VQ05", "340 Hz flexure stage PZ-8810-Z2 gain chart and CAL-80Z", "PAGE-05"),
    ("VQ06", "4.2 K helium mirror mount CR-310-K cooldown curve and SEAL-904", "PAGE-06"),
    ("VQ07", "superfluid 2.1 K bath mount CR-310-Q with Ti Grade-5 and SEAL-919", "PAGE-07"),
    ("VQ08", "128x128 microlens wavefront sensor WF-905-HR lambda/80 chart", "PAGE-08"),
    ("VQ09", "193 nm DUV transmission chart for WF-905-DUV at 1800 Hz", "PAGE-09"),
    ("VQ10", "ISO-3 optical bench OB-1250-D rated 3400 kg at 80 psi N2", "PAGE-10"),
    ("VQ11", "ISO-2 ultra-heavy bench OB-1300-Z 5100 kg at 0.45 Hz", "PAGE-11"),
    ("VQ12", "ISO-2 CO2 snow jet cleanroom protocol SOP-CLN-112 every 7 days", "PAGE-12"),
]


def _font(size: int, bold: bool = False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for p in [f"/usr/share/fonts/truetype/dejavu/{name}", f"/usr/share/fonts/truetype/liberation/LiberationSans-{'Bold' if bold else 'Regular'}.ttf"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def render_spec_pages(out_dir: Path) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for sp in SPEC_PAGES:
        img = Image.new("RGB", (960, 600), (15, 23, 42))
        d = ImageDraw.Draw(img)
        acc = sp["accent"]
        # Header band
        d.rectangle((0, 0, 960, 84), fill=(11, 17, 32))
        d.rectangle((0, 82, 960, 86), fill=acc)
        d.text((28, 22), "VESPERA PRECISION OPTICS  |  SPECIFICATION SHEET", font=_font(16, True), fill=acc)
        d.text((28, 46), sp["title"], font=_font(24, True), fill=(248, 250, 252))
        # Badge
        d.rounded_rectangle((760, 20, 932, 64), 10, fill=(30, 41, 59), outline=acc, width=2)
        d.text((846, 42), sp["part"], font=_font(20, True), fill=(248, 250, 252), anchor="mm")

        # Left multi-column table
        d.rounded_rectangle((28, 112, 495, 560), 12, fill=(20, 30, 52), outline=(51, 65, 85), width=2)
        d.text((48, 130), "ENGINEERING PARAMETERS", font=_font(16, True), fill=acc)
        y = 176
        for k, v in sp["rows"]:
            d.rounded_rectangle((46, y, 475, y + 76), 8, fill=(30, 41, 59))
            d.text((64, y + 14), k, font=_font(16, False), fill=(148, 163, 184))
            d.text((64, y + 40), v, font=_font(22, True), fill=(248, 250, 252))
            y += 92

        # Right bar chart panel
        d.rounded_rectangle((520, 112, 932, 560), 12, fill=(20, 30, 52), outline=(51, 65, 85), width=2)
        d.text((542, 130), sp["chart_label"].upper(), font=_font(16, True), fill=acc)
        vals = sp["chart_vals"]
        mx = max(vals) or 1
        bx0 = 555
        by_base = 505
        for idx, val in enumerate(vals):
            bh = int(280 * (val / mx))
            x1 = bx0 + idx * 58
            x2 = x1 + 38
            d.rounded_rectangle((x1, by_base - bh, x2, by_base), 5, fill=acc)
            d.text(((x1 + x2) // 2, by_base - bh - 16), str(val), font=_font(14, True), fill=(226, 232, 240), anchor="mm")
            d.text(((x1 + x2) // 2, by_base + 18), f"T{idx+1}", font=_font(14, False), fill=(148, 163, 184), anchor="mm")

        p = out_dir / f"{sp['id']}.png"
        img.save(p)
        paths.append(p)
    return paths


def page_to_naive_ocr_text(sp: dict) -> str:
    """Simulate a typical flat OCR extraction that scrambles two-column key-value pairs and drops chart visuals."""
    keys = " ".join(k for k, _ in sp["rows"])
    vals = " ".join(v for _, v in sp["rows"])
    # Naive column-order OCR loses row alignment and omits chart numbers
    return f"VESPERA PRECISION OPTICS SPECIFICATION SHEET {keys} {vals}"


def page_to_patch_texts(sp: dict) -> list[str]:
    """ColPali-style spatial patch representation: preserves header badge, each table row, and chart region separately."""
    patches = [
        f"header badge {sp['part']} {sp['title']}",
        f"chart {sp['chart_label']} values {' '.join(str(v) for v in sp['chart_vals'])}",
    ]
    for k, v in sp["rows"]:
        patches.append(f"table row {sp['part']} {k}: {v}")
    return patches
