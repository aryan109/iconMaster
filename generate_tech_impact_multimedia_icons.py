import os
import shutil
import cv2
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
THEME_DIR = os.path.join(BASE_DIR, "output", "themes", "tech_impact")
MIRROR_THEME_DIR = os.path.join(BASE_DIR, "output", "themes", "Tech Impact")

TEMPLATE_PATH = os.path.join(THEME_DIR, "backgrounds_and_chassis", "02_tech_impact_modular_template.png")

DIRS = {
    "buttons": os.path.join(THEME_DIR, "buttons"),
    "buttons_hidpi": os.path.join(THEME_DIR, "buttons", "high_dpi_2x"),
    "buttons_sq": os.path.join(THEME_DIR, "buttons", "square_deck_format"),
    "icons_trans": os.path.join(THEME_DIR, "icons_isolated", "transparent"),
    "icons_slate": os.path.join(THEME_DIR, "icons_isolated", "dark_slate"),
    "icons_hidpi": os.path.join(THEME_DIR, "icons_isolated", "high_dpi_2x"),
}

# Master render canvas size (4x of 186 = 744 px for razor-sharp anti-aliased strokes)
MASTER_S = 744
STD_S = 186
HIDPI_S = 372


def ensure_dirs():
    for d in DIRS.values():
        os.makedirs(d, exist_ok=True)


def extract_blank_keycap_base(template_bgr):
    """Extract a clean square Tech Impact blank keycap bezel from the modular template."""
    # Row 1 Col 1 blank keycap box is [105, 101, 250, 233] -> center (177, 167)
    cx, cy = 177, 167
    half = 73  # 146x146 square crop capturing full glowing bezel without clipping
    crop = template_bgr[cy - half:cy + half, cx - half:cx + half]
    base_master = cv2.resize(crop, (MASTER_S, MASTER_S), interpolation=cv2.INTER_LANCZOS4)
    return base_master


def apply_tech_impact_neon_style(mask_float):
    """
    Convert a grayscale [0..1] vector glyph mask into a Tech Impact dual-tone
    electric-cyan (left) -> luminous white-gold (center) -> fiery amber (right)
    glowing RGBA sprite with tight outer bloom.
    """
    h, w = mask_float.shape
    u = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]

    # Spatial color map matching Tech Impact Save / Tab / Num Enter keycaps:
    # Left electric sky-blue -> neutral luminous ice-white -> fiery golden amber (zero greenish tint)
    grad_t = np.clip(0.85 * u + 0.20 * v - 0.10, 0.0, 1.0)

    blue_bgr = np.array([255.0, 170.0, 40.0], dtype=np.float32)
    ice_bgr = np.array([255.0, 232.0, 215.0], dtype=np.float32)
    amber_bgr = np.array([30.0, 165.0, 255.0], dtype=np.float32)

    low = (grad_t < 0.42)[:, :, None]
    t1 = np.clip(grad_t / 0.42, 0.0, 1.0)[:, :, None]
    t2 = np.clip((grad_t - 0.42) / 0.58, 0.0, 1.0)[:, :, None]
    neon_col = np.where(low, blue_bgr * (1.0 - t1) + ice_bgr * t1, ice_bgr * (1.0 - t2) + amber_bgr * t2)

    # White-hot inner core via morphological erosion
    mask_u8 = np.clip(mask_float * 255.0, 0, 255).astype(np.uint8)
    erode_k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    core_m = cv2.erode(mask_u8, erode_k, iterations=1).astype(np.float32) / 255.0
    core_m = cv2.GaussianBlur(core_m, (0, 0), sigmaX=1.8)

    # Tight and wide neon bloom
    tight_glow = cv2.GaussianBlur(mask_float, (0, 0), sigmaX=7.0)
    wide_glow = cv2.GaussianBlur(mask_float, (0, 0), sigmaX=20.0)

    # RGB color channels (BGR order)
    white_core = np.array([255.0, 250.0, 238.0], dtype=np.float32)
    body_bgr = neon_col * (1.0 - core_m[:, :, None] * 0.72) + white_core * (core_m[:, :, None] * 0.72)

    glow_bgr = neon_col * (tight_glow[:, :, None] * 0.82 + wide_glow[:, :, None] * 0.48)
    combined_bgr = np.clip(body_bgr * mask_float[:, :, None] + glow_bgr * (1.0 - mask_float[:, :, None] * 0.55), 0, 255)

    # Clean alpha channel preserving soft bloom without muddy fringes
    alpha = np.clip(mask_float * 1.0 + tight_glow * 0.65 + wide_glow * 0.30, 0.0, 1.0)

    # Premultiplied-safe unmatted RGB for transparent export
    safe_a = np.maximum(alpha, 1e-4)[:, :, None]
    unmatted_bgr = np.clip(combined_bgr / np.where(alpha[:, :, None] > 0.02, np.minimum(safe_a, 1.0), 1.0), 0, 255)
    # Blend smoothly back to neon_col in faint bloom halo so transparent PNG has clean glow color
    final_bgr = np.where(mask_float[:, :, None] > 0.2, body_bgr, neon_col)
    final_bgr = np.clip(final_bgr * (1.0 - core_m[:, :, None] * 0.6) + white_core * (core_m[:, :, None] * 0.6), 0, 255)

    bgra = np.zeros((h, w, 4), dtype=np.uint8)
    bgra[:, :, :3] = final_bgr.astype(np.uint8)
    bgra[:, :, 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return bgra, combined_bgr, alpha


def composite_glyph_on_keycap(base_bgr, glyph_bgra):
    """Composite glowing neon glyph cleanly onto dark Tech Impact keycap."""
    base = base_bgr.astype(np.float32)
    fg = glyph_bgra[:, :, :3].astype(np.float32)
    a = (glyph_bgra[:, :, 3].astype(np.float32) / 255.0)[:, :, None]

    # Additive/screen boost for outer glow + crisp opaque blend for core strokes
    core_a = np.clip((a - 0.45) / 0.55, 0.0, 1.0)
    glow_a = a * (1.0 - core_a)

    out = base * (1.0 - core_a * 0.92) + fg * core_a + fg * glow_a * 0.85
    return np.clip(out, 0, 255).astype(np.uint8)


def draw_rounded_poly_outline(canvas, pts, thickness):
    """Draw a closed anti-aliased polygon outline with rounded joins."""
    n = len(pts)
    for i in range(n):
        p1 = tuple(int(round(v)) for v in pts[i])
        p2 = tuple(int(round(v)) for v in pts[(i + 1) % n])
        cv2.line(canvas, p1, p2, 255, thickness, lineType=cv2.LINE_AA)
        cv2.circle(canvas, p1, thickness // 2, 255, -1, lineType=cv2.LINE_AA)


def draw_speaker_outline(canvas, cx, cy, scale=1.0, thickness=18):
    """Draw a clean, bold speaker cone outline centered around (cx, cy)."""
    w_box = 38 * scale
    h_box = 42 * scale
    w_cone = 62 * scale
    h_cone = 92 * scale

    pts = [
        (cx - w_box - w_cone * 0.35, cy - h_box * 0.5),
        (cx - w_cone * 0.35, cy - h_box * 0.5),
        (cx + w_cone * 0.55, cy - h_cone * 0.5),
        (cx + w_cone * 0.55, cy + h_cone * 0.5),
        (cx - w_cone * 0.35, cy + h_box * 0.5),
        (cx - w_box - w_cone * 0.35, cy + h_box * 0.5),
    ]
    draw_rounded_poly_outline(canvas, pts, thickness)


def draw_icon_1_mute_tracks_mask():
    """
    Icon 1: System Multimedia Dial (Press: Mute | Rotate: Previous / Next Track).
    Upper-center: Bold Speaker + X (Mute).
    Lower-center: Bold Previous (|<) and Next (>|) track skip glyphs.
    """
    m = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)

    # 1. Bold Speaker + X (Mute) in upper-center (cy = 278)
    spk_cx, spk_cy = 326, 278
    draw_speaker_outline(m, spk_cx, spk_cy, scale=1.22, thickness=20)

    # Crisp bold X to the right of speaker
    x_cx, x_cy = 468, 278
    xr = 40
    cv2.line(m, (x_cx - xr, x_cy - xr), (x_cx + xr, x_cy + xr), 255, 22, lineType=cv2.LINE_AA)
    cv2.line(m, (x_cx - xr, x_cy + xr), (x_cx + xr, x_cy - xr), 255, 22, lineType=cv2.LINE_AA)
    for px, py in [(x_cx - xr, x_cy - xr), (x_cx + xr, x_cy + xr), (x_cx - xr, x_cy + xr), (x_cx + xr, x_cy - xr)]:
        cv2.circle(m, (px, py), 10, 255, -1, lineType=cv2.LINE_AA)

    # Subtle slim horizontal divider line separating press vs rotate section
    cv2.line(m, (210, 412), (534, 412), 130, 6, lineType=cv2.LINE_AA)

    # 2. Previous Track (|<) on lower-left and Next Track (>|) on lower-right (cy = 508)
    row_y = 508
    th_sm = 18
    tri_h = 46
    tri_w = 56

    # Previous Track: bar on left + left-pointing triangle
    prev_bar_x = 224
    cv2.line(m, (prev_bar_x, row_y - tri_h), (prev_bar_x, row_y + tri_h), 255, th_sm, lineType=cv2.LINE_AA)
    cv2.circle(m, (prev_bar_x, row_y - tri_h), th_sm // 2, 255, -1, lineType=cv2.LINE_AA)
    cv2.circle(m, (prev_bar_x, row_y + tri_h), th_sm // 2, 255, -1, lineType=cv2.LINE_AA)
    prev_pts = [
        (prev_bar_x + 22, row_y),
        (prev_bar_x + 22 + tri_w, row_y - tri_h),
        (prev_bar_x + 22 + tri_w, row_y + tri_h),
    ]
    draw_rounded_poly_outline(m, prev_pts, th_sm)

    # Small center dot accent between Prev and Next
    cv2.circle(m, (MASTER_S // 2, row_y), 11, 255, -1, lineType=cv2.LINE_AA)

    # Next Track: right-pointing triangle + bar on right
    next_bar_x = 520
    cv2.line(m, (next_bar_x, row_y - tri_h), (next_bar_x, row_y + tri_h), 255, th_sm, lineType=cv2.LINE_AA)
    cv2.circle(m, (next_bar_x, row_y - tri_h), th_sm // 2, 255, -1, lineType=cv2.LINE_AA)
    cv2.circle(m, (next_bar_x, row_y + tri_h), th_sm // 2, 255, -1, lineType=cv2.LINE_AA)
    next_pts = [
        (next_bar_x - 22, row_y),
        (next_bar_x - 22 - tri_w, row_y - tri_h),
        (next_bar_x - 22 - tri_w, row_y + tri_h),
    ]
    draw_rounded_poly_outline(m, next_pts, th_sm)

    return m.astype(np.float32) / 255.0


def draw_icon_2_playpause_volume_mask():
    """
    Icon 2: System Multimedia Dial (Press: Play/Pause | Rotate: Volume Down / Volume Up).
    Upper-center: Bold Play triangle + Pause bars.
    Lower-center: Bold Volume Down (-), Speaker cone, and Volume Up (+) glyphs.
    """
    m = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)

    # 1. Bold Play + Pause in upper-center (cy = 278)
    top_y = 278
    th = 20
    play_pts = [
        (232, top_y - 66),
        (232, top_y + 66),
        (348, top_y),
    ]
    draw_rounded_poly_outline(m, play_pts, th)

    # Two bold vertical Pause bars to the right
    bar_h = 64
    for bx in [426, 488]:
        cv2.line(m, (bx, top_y - bar_h), (bx, top_y + bar_h), 255, 24, lineType=cv2.LINE_AA)
        cv2.circle(m, (bx, top_y - bar_h), 12, 255, -1, lineType=cv2.LINE_AA)
        cv2.circle(m, (bx, top_y + bar_h), 12, 255, -1, lineType=cv2.LINE_AA)

    # Subtle slim horizontal divider line separating press vs rotate section
    cv2.line(m, (210, 412), (534, 412), 130, 6, lineType=cv2.LINE_AA)

    # 2. Volume Down (-) | Speaker | Volume Up (+) in lower-center (cy = 508)
    row_y = 508
    th_sm = 18

    # Minus (-) on left
    mx1, mx2 = 204, 274
    cv2.line(m, (mx1, row_y), (mx2, row_y), 255, 20, lineType=cv2.LINE_AA)
    cv2.circle(m, (mx1, row_y), 10, 255, -1, lineType=cv2.LINE_AA)
    cv2.circle(m, (mx2, row_y), 10, 255, -1, lineType=cv2.LINE_AA)

    # Compact bold Speaker + single sound wave in center
    draw_speaker_outline(m, 366, row_y, scale=0.88, thickness=16)
    cv2.ellipse(m, (404, row_y), (22, 30), 0, -45, 45, 255, 14, lineType=cv2.LINE_AA)

    # Plus (+) on right
    px, pr = 506, 35
    cv2.line(m, (px - pr, row_y), (px + pr, row_y), 255, 20, lineType=cv2.LINE_AA)
    cv2.line(m, (px, row_y - pr), (px, row_y + pr), 255, 20, lineType=cv2.LINE_AA)
    for cx_p, cy_p in [(px - pr, row_y), (px + pr, row_y), (px, row_y - pr), (px, row_y + pr)]:
        cv2.circle(m, (cx_p, cy_p), 10, 255, -1, lineType=cv2.LINE_AA)

    return m.astype(np.float32) / 255.0


def build_dark_slate_preview(glyph_bgra, size=STD_S):
    """Render transparent glyph centered over dark slate preview card."""
    slate = np.full((MASTER_S, MASTER_S, 3), (28, 22, 18), dtype=np.uint8)
    comp = composite_glyph_on_keycap(slate, glyph_bgra)
    return cv2.resize(comp, (size, size), interpolation=cv2.INTER_AREA)


def save_icon_outputs(base_master, filename, mask_float):
    """Render and export all standard, 2x Hi-DPI, square deck, transparent, and slate outputs."""
    glyph_bgra, _, _ = apply_tech_impact_neon_style(mask_float)
    keycap_master = composite_glyph_on_keycap(base_master, glyph_bgra)

    keycap_186 = cv2.resize(keycap_master, (STD_S, STD_S), interpolation=cv2.INTER_AREA)
    keycap_372 = cv2.resize(keycap_master, (HIDPI_S, HIDPI_S), interpolation=cv2.INTER_AREA)

    glyph_186 = cv2.resize(glyph_bgra, (STD_S, STD_S), interpolation=cv2.INTER_AREA)
    glyph_372 = cv2.resize(glyph_bgra, (HIDPI_S, HIDPI_S), interpolation=cv2.INTER_AREA)
    slate_186 = build_dark_slate_preview(glyph_bgra, STD_S)

    # Save keycaps
    cv2.imwrite(os.path.join(DIRS["buttons"], f"{filename}.png"), keycap_186)
    cv2.imwrite(os.path.join(DIRS["buttons_hidpi"], f"{filename}_2x.png"), keycap_372)
    cv2.imwrite(os.path.join(DIRS["buttons_sq"], f"{filename}_sq186.png"), keycap_186)
    cv2.imwrite(os.path.join(DIRS["buttons_sq"], f"{filename}_sq372.png"), keycap_372)

    # Save isolated glyphs
    cv2.imwrite(os.path.join(DIRS["icons_trans"], f"icon_{filename}.png"), glyph_186)
    cv2.imwrite(os.path.join(DIRS["icons_hidpi"], f"icon_{filename}_2x.png"), glyph_372)
    cv2.imwrite(os.path.join(DIRS["icons_slate"], f"slate_{filename}.png"), slate_186)
    print(f"Generated {filename}: 186x186 keycap, 372x372 2x Hi-DPI, transparent RGBA, and dark slate.")


def mirror_to_tech_impact_folder():
    """Mirror updated buttons and icons_isolated folders to output/themes/Tech Impact."""
    for sub in ["buttons", "icons_isolated"]:
        src = os.path.join(THEME_DIR, sub)
        dst = os.path.join(MIRROR_THEME_DIR, sub)
        shutil.copytree(src, dst, dirs_exist_ok=True)
    print(f"Mirrored buttons and icons_isolated to: {MIRROR_THEME_DIR}")


def main():
    ensure_dirs()
    template = cv2.imread(TEMPLATE_PATH)
    if template is None:
        raise FileNotFoundError(f"Missing Tech Impact modular template: {TEMPLATE_PATH}")

    base_master = extract_blank_keycap_base(template)

    save_icon_outputs(base_master, "14_btn_media_mute_tracks", draw_icon_1_mute_tracks_mask())
    save_icon_outputs(base_master, "15_btn_media_playpause_volume", draw_icon_2_playpause_volume_mask())

    mirror_to_tech_impact_folder()
    print("Tech Impact Multimedia Dial icons generation complete.")


if __name__ == "__main__":
    main()
