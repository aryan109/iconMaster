import os
import shutil
import cv2
import numpy as np

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
THEME_DIR = os.path.join(BASE_DIR, "output", "themes", "tech_impact")
MIRROR_THEME_DIR = os.path.join(BASE_DIR, "output", "themes", "Tech Impact")

TEMPLATE_PATH = os.path.join(THEME_DIR, "backgrounds_and_chassis", "02_tech_impact_modular_template.png")
USER_FRAME_PATH = os.path.join(MIRROR_THEME_DIR, "widget_backgrounds", "Tech impact background .png")

DIRS = {
    "buttons": os.path.join(THEME_DIR, "buttons"),
    "buttons_hidpi": os.path.join(THEME_DIR, "buttons", "high_dpi_2x"),
    "buttons_sq": os.path.join(THEME_DIR, "buttons", "square_deck_format"),
    "icons_trans": os.path.join(THEME_DIR, "icons_isolated", "transparent"),
    "icons_slate": os.path.join(THEME_DIR, "icons_isolated", "dark_slate"),
    "icons_hidpi": os.path.join(THEME_DIR, "icons_isolated", "high_dpi_2x"),
}

MASTER_S = 1024
STD_S = 186
HIDPI_S = 372


def ensure_dirs():
    for d in DIRS.values():
        os.makedirs(d, exist_ok=True)


def extract_blank_keycap_base(template_bgr):
    """Extract a clean square Tech Impact blank keycap bezel from the modular template."""
    cx, cy = 177, 167
    half = 73
    crop = template_bgr[cy - half:cy + half, cx - half:cx + half]
    return cv2.resize(crop, (MASTER_S, MASTER_S), interpolation=cv2.INTER_LANCZOS4)


def draw_filled_rounded_poly(mask, pts, radius=14):
    """Draw a filled polygon with softly rounded corners onto a uint8 mask."""
    arr = np.array([[int(round(x)), int(round(y))] for x, y in pts], dtype=np.int32)
    cv2.fillPoly(mask, [arr], 255, lineType=cv2.LINE_AA)
    if radius > 0:
        n = len(pts)
        for i in range(n):
            p1 = (int(round(pts[i][0])), int(round(pts[i][1])))
            p2 = (int(round(pts[(i + 1) % n][0])), int(round(pts[(i + 1) % n][1])))
            cv2.line(mask, p1, p2, 255, radius * 2, lineType=cv2.LINE_AA)
            cv2.circle(mask, p1, radius, 255, -1, lineType=cv2.LINE_AA)


def draw_pill_bar(mask, p1, p2, half_w):
    """Draw a thick rounded pill bar between p1 and p2."""
    pt1 = (int(round(p1[0])), int(round(p1[1])))
    pt2 = (int(round(p2[0])), int(round(p2[1])))
    cv2.line(mask, pt1, pt2, 255, int(round(half_w * 2)), lineType=cv2.LINE_AA)
    cv2.circle(mask, pt1, int(round(half_w)), 255, -1, lineType=cv2.LINE_AA)
    cv2.circle(mask, pt2, int(round(half_w)), 255, -1, lineType=cv2.LINE_AA)


def draw_diamond_star(canvas_bgr, canvas_alpha, cx, cy, arm_x, arm_y, core_r, color_bgr, intensity=1.0):
    """Render a crisp 4-point Tech Impact diamond lens flare."""
    h, w = canvas_bgr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = np.abs(xx - cx)
    dy = np.abs(yy - cy)

    # Sharp horizontal & vertical flare spikes
    spike_h = np.exp(-((dx / max(1.0, arm_x)) ** 1.35 + (dy / max(1.0, core_r * 0.22)) ** 2.0))
    spike_v = np.exp(-((dy / max(1.0, arm_y)) ** 1.35 + (dx / max(1.0, core_r * 0.22)) ** 2.0))
    # Subtle diagonal rays
    d1 = np.abs((xx - cx) + (yy - cy)) * 0.7071
    d2 = np.abs((xx - cx) - (yy - cy)) * 0.7071
    diag = np.exp(-((d1 / max(1.0, core_r * 0.35)) ** 2.0 + (d2 / max(1.0, arm_x * 0.42)) ** 1.6))
    diag += np.exp(-((d2 / max(1.0, core_r * 0.35)) ** 2.0 + (d1 / max(1.0, arm_x * 0.42)) ** 1.6))
    # Hot circular core
    core = np.exp(-((dx * dx + dy * dy) / max(1.0, (core_r * 0.75) ** 2.0)))
    halo = np.exp(-((dx * dx + dy * dy) / max(1.0, (core_r * 2.4) ** 2.0)))

    flare = np.clip(spike_h + spike_v + diag * 0.38 + core * 1.15 + halo * 0.45, 0.0, 1.5) * intensity
    white = np.array([255.0, 255.0, 255.0], dtype=np.float32)
    col = np.array(color_bgr, dtype=np.float32)

    hot_t = np.clip(core + (spike_h + spike_v) * 0.55, 0.0, 1.0)[:, :, None]
    rgb = col * (1.0 - hot_t * 0.72) + white * (hot_t * 0.72)

    canvas_bgr += rgb * np.clip(flare, 0.0, 1.0)[:, :, None]
    canvas_alpha = np.maximum(canvas_alpha, np.clip(flare * 0.92, 0.0, 1.0))
    return canvas_bgr, canvas_alpha


def shade_metallic_part(mask_u8, palette="blue"):
    """
    Turn a solid uint8 silhouette mask into a rich 3D-beveled metallic Tech Impact layer:
    deep saturated gradient fill + glossy directional bevel + luminous neon rim + bloom.
    Returns (rgb_premult_float32, alpha_float32, bloom_rgb_float32, bloom_alpha_float32).
    """
    h, w = mask_u8.shape
    m = mask_u8.astype(np.float32) / 255.0
    if m.max() < 0.01:
        z3 = np.zeros((h, w, 3), dtype=np.float32)
        z1 = np.zeros((h, w), dtype=np.float32)
        return z3, z1, z3, z1

    # Compute distance transform for 3D bevel depth and rim extraction
    dist = cv2.distanceTransform((mask_u8 > 127).astype(np.uint8), cv2.DIST_L2, 5).astype(np.float32)
    max_d = max(1.0, float(dist.max()))
    norm_d = np.clip(dist / min(max_d, 38.0), 0.0, 1.0)

    # Bounding box normalized coordinates for directional metallic sheen
    ys, xs = np.where(mask_u8 > 127)
    x0, x1 = float(xs.min()), float(xs.max())
    y0, y1 = float(ys.min()), float(ys.max())
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = np.clip((xx - x0) / max(1.0, x1 - x0), 0.0, 1.0)
    v = np.clip((yy - y0) / max(1.0, y1 - y0), 0.0, 1.0)

    # 3D bevel normal approximation from distance field gradient
    gx = cv2.Sobel(dist, cv2.CV_32F, 1, 0, ksize=5)
    gy = cv2.Sobel(dist, cv2.CV_32F, 0, 1, ksize=5)
    gnorm = np.sqrt(gx * gx + gy * gy + 1e-4)
    # Light direction from top-left (-0.65, -0.75)
    bevel_lit = np.clip(((-gx * 0.65 - gy * 0.75) / gnorm) * 0.5 + 0.5, 0.0, 1.0)

    # Edge rim highlight (outer 10..12 px of the silhouette)
    rim_band = np.clip(1.0 - dist / 13.0, 0.0, 1.0) * m
    inner_spec = np.exp(-(((u * 0.65 + v * 0.75) - 0.35) / 0.24) ** 2) * norm_d * 0.45

    if palette == "blue":
        # Electric Cyan-Blue -> Deep Sapphire -> Cosmic Violet bottom
        c_top = np.array([255.0, 215.0, 35.0], dtype=np.float32)     # Electric Cyan
        c_mid = np.array([255.0, 105.0, 18.0], dtype=np.float32)     # Vibrant Sapphire Blue
        c_bot = np.array([215.0, 42.0, 140.0], dtype=np.float32)     # Cosmic Royal Violet
        rim_col = np.array([255.0, 240.0, 160.0], dtype=np.float32)  # Bright Ice-Cyan Rim
        glow_col = np.array([255.0, 160.0, 20.0], dtype=np.float32)  # Plasma Blue Glow
    else:
        # Solar Light Gold -> Molten Gold -> Fiery Amber-Orange
        c_top = np.array([150.0, 240.0, 255.0], dtype=np.float32)    # Bright Solar Gold
        c_mid = np.array([35.0, 185.0, 255.0], dtype=np.float32)     # Rich Molten Gold
        c_bot = np.array([15.0, 95.0, 255.0], dtype=np.float32)      # Fiery Ember Orange
        rim_col = np.array([205.0, 245.0, 255.0], dtype=np.float32)  # White-Hot Gold Rim
        glow_col = np.array([25.0, 145.0, 255.0], dtype=np.float32)  # Fiery Amber Glow

    t_vert = np.clip(0.75 * v + 0.25 * u, 0.0, 1.0)
    low = (t_vert < 0.55)[:, :, None]
    t1 = np.clip(t_vert / 0.55, 0.0, 1.0)[:, :, None]
    t2 = np.clip((t_vert - 0.55) / 0.45, 0.0, 1.0)[:, :, None]
    fill_col = np.where(low, c_top * (1.0 - t1) + c_mid * t1, c_mid * (1.0 - t2) + c_bot * t2)

    # Darken deep interior slightly for rich metallic contrast & bevel depth
    depth_shade = 0.62 + 0.38 * bevel_lit + inner_spec
    body_rgb = fill_col * depth_shade[:, :, None]

    # Blend luminous crisp bevel rim onto outer border
    body_rgb = body_rgb * (1.0 - rim_band[:, :, None] * 0.72) + rim_col * (rim_band[:, :, None] * 0.72)
    body_rgb = np.clip(body_rgb, 0.0, 255.0)

    # Multi-scale plasma outer bloom
    tight = cv2.GaussianBlur(m, (0, 0), sigmaX=12.0)
    wide = cv2.GaussianBlur(m, (0, 0), sigmaX=34.0)
    bloom_strength = np.clip(tight * 0.75 + wide * 0.48, 0.0, 1.0)
    bloom_rgb = glow_col[None, None, :] * bloom_strength[:, :, None]

    return body_rgb * m[:, :, None], m, bloom_rgb, bloom_strength * 0.72


def draw_center_energy_swoosh(canvas_bgr, canvas_alpha, y_center=556):
    """Draw a sleek electric-blue to molten-gold energy divider with a central 4-point diamond star."""
    h, w = canvas_bgr.shape[:2]
    overlay = np.zeros((h, w, 3), dtype=np.float32)
    ov_a = np.zeros((h, w), dtype=np.float32)

    x1, x2 = 110, w - 110
    for x in range(x1, x2 + 1):
        t = (x - x1) / float(x2 - x1)
        env = np.sin(np.pi * t) ** 0.75
        thick = max(2, int(round(9 * env)))
        if t < 0.5:
            u = t * 2.0
            col = np.array([255.0 * (1 - u) + 235.0 * u, 185.0 * (1 - u) + 210.0 * u, 30.0 * (1 - u) + 255.0 * u], dtype=np.float32)
        else:
            u = (t - 0.5) * 2.0
            col = np.array([235.0 * (1 - u) + 25.0 * u, 210.0 * (1 - u) + 150.0 * u, 255.0], dtype=np.float32)
        y_off = int(round(y_center + 6.0 * np.sin(np.pi * t)))
        overlay[y_off - thick:y_off + thick + 1, x] = col * env
        ov_a[y_off - thick:y_off + thick + 1, x] = env

    glow_rgb = cv2.GaussianBlur(overlay, (0, 0), sigmaX=12.0, sigmaY=7.0)
    glow_a = cv2.GaussianBlur(ov_a, (0, 0), sigmaX=14.0, sigmaY=8.0)

    canvas_bgr += overlay * 0.75 + glow_rgb * 0.70
    canvas_alpha = np.maximum(canvas_alpha, np.clip(ov_a * 0.90 + glow_a * 0.65, 0.0, 1.0))

    # Signature 4-point Tech Impact diamond star dead center
    canvas_bgr, canvas_alpha = draw_diamond_star(
        canvas_bgr, canvas_alpha, w * 0.5, y_center + 5, arm_x=64, arm_y=52, core_r=18,
        color_bgr=(120, 225, 255), intensity=1.15
    )
    return canvas_bgr, canvas_alpha


def add_cosmic_sparks(canvas_bgr, canvas_alpha, core_mask, seed=42):
    """Add tiny glowing blue and gold plasma sparks around the icon silhouette."""
    rng = np.random.RandomState(seed)
    h, w = canvas_bgr.shape[:2]
    dil_far = cv2.dilate((core_mask > 0.2).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (115, 115)))
    dil_near = cv2.dilate((core_mask > 0.2).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (22, 22)))
    ring = (dil_far > 0) & (dil_near == 0)

    sparks = np.zeros((h, w, 3), dtype=np.float32)
    sp_a = np.zeros((h, w), dtype=np.float32)
    ys, xs = np.where(ring)
    if len(xs) == 0:
        return canvas_bgr, canvas_alpha

    for _ in range(36):
        idx = rng.randint(0, len(xs))
        sx, sy = int(xs[idx]), int(ys[idx])
        if sx < 65 or sx > w - 65 or sy < 65 or sy > h - 65:
            continue
        is_gold = sx > w * 0.48 or rng.rand() < 0.45
        col = (60.0, 195.0, 255.0) if is_gold else (255.0, 210.0, 70.0)
        rad = int(rng.choice([4, 5, 7]))
        inten = float(rng.uniform(0.55, 1.0))
        cv2.circle(sparks, (sx, sy), rad, (col[0] * inten, col[1] * inten, col[2] * inten), -1, lineType=cv2.LINE_AA)
        cv2.circle(sp_a, (sx, sy), rad, inten, -1, lineType=cv2.LINE_AA)

    sp_glow = cv2.GaussianBlur(sparks, (0, 0), sigmaX=7.0)
    sp_a_glow = cv2.GaussianBlur(sp_a, (0, 0), sigmaX=7.0)
    canvas_bgr += sparks * 0.9 + sp_glow * 0.85
    canvas_alpha = np.maximum(canvas_alpha, np.clip(sp_a + sp_a_glow * 0.75, 0.0, 1.0))
    return canvas_bgr, canvas_alpha


def finalize_rgba_sprite(parts_list, flares_list, seed=42):
    """
    Combine metallic shaded parts, energy swoosh, 4-point flares, and sparks into
    a crisp 32-bit BGRA transparent sprite.
    parts_list: list of (mask_u8, palette_str)
    flares_list: list of (cx, cy, arm_x, arm_y, core_r, color_bgr, intensity)
    """
    comp_rgb = np.zeros((MASTER_S, MASTER_S, 3), dtype=np.float32)
    comp_a = np.zeros((MASTER_S, MASTER_S), dtype=np.float32)
    bloom_rgb_sum = np.zeros((MASTER_S, MASTER_S, 3), dtype=np.float32)
    bloom_a_sum = np.zeros((MASTER_S, MASTER_S), dtype=np.float32)
    union_mask = np.zeros((MASTER_S, MASTER_S), dtype=np.float32)

    shaded = []
    for m_u8, pal in parts_list:
        body_rgb, m_f, b_rgb, b_a = shade_metallic_part(m_u8, pal)
        shaded.append((body_rgb, m_f))
        bloom_rgb_sum += b_rgb
        bloom_a_sum = np.maximum(bloom_a_sum, b_a)
        union_mask = np.maximum(union_mask, m_f)

    # Layer 1: Soft dual-tone cosmic aura behind the icons
    comp_rgb += bloom_rgb_sum * 0.95
    comp_a = np.maximum(comp_a, bloom_a_sum * 0.88)

    # Layer 2: Center energy swoosh divider + central star
    comp_rgb, comp_a = draw_center_energy_swoosh(comp_rgb, comp_a, y_center=556)

    # Layer 3: Solid 3D-beveled metallic icon bodies on top of aura
    for body_rgb, m_f in shaded:
        comp_rgb = comp_rgb * (1.0 - m_f[:, :, None]) + body_rgb
        comp_a = np.maximum(comp_a, m_f)

    # Layer 4: Cosmic sparks around silhouette
    comp_rgb, comp_a = add_cosmic_sparks(comp_rgb, comp_a, union_mask, seed=seed)

    # Layer 5: Crisp 4-point specular lens flares at hero corners
    for cx, cy, ax, ay, cr, col, inten in flares_list:
        comp_rgb, comp_a = draw_diamond_star(comp_rgb, comp_a, cx, cy, ax, ay, cr, col, inten)

    # Un-premultiply safely where alpha > 0 so transparent edges keep vivid color (no dark halo)
    comp_a = np.clip(comp_a, 0.0, 1.0)
    safe_a = np.where(comp_a > 0.04, comp_a, 1.0)[:, :, None]
    unpremult = np.where(comp_a[:, :, None] > 0.04, np.clip(comp_rgb / safe_a, 0.0, 255.0), np.clip(comp_rgb, 0.0, 255.0))

    bgra = np.zeros((MASTER_S, MASTER_S, 4), dtype=np.uint8)
    bgra[:, :, :3] = np.clip(unpremult, 0, 255).astype(np.uint8)
    bgra[:, :, 3] = np.clip(comp_a * 255.0, 0, 255).astype(np.uint8)
    return bgra


def build_icon_1_mute_tracks_rgba():
    """
    BTN-14: System Multimedia Dial 1 (Press: Mute | Rotate: Previous / Next Track).
    Bold 3D-beveled blue Speaker + fiery molten gold X on top,
    electric blue Previous (|<) and molten gold Next (>|) on bottom.
    """
    # Part 1 (Blue): Bold Speaker Cone upper-left
    m_spk = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)
    spk_pts = [
        (140, 240), (275, 240), (435, 118),
        (435, 456), (275, 334), (140, 334),
    ]
    draw_filled_rounded_poly(m_spk, spk_pts, radius=18)

    # Part 2 (Gold): Bold Mute 'X' upper-right
    m_x = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)
    xc, yc, xr = 708, 287, 118
    draw_pill_bar(m_x, (xc - xr, yc - xr), (xc + xr, yc + xr), half_w=34)
    draw_pill_bar(m_x, (xc - xr, yc + xr), (xc + xr, yc - xr), half_w=34)

    # Part 3 (Blue): Bold Previous Track (|<) lower-left
    m_prev = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)
    ry = 758
    draw_pill_bar(m_prev, (176, ry - 110), (176, ry + 110), half_w=28)
    prev_tri = [(236, ry), (416, ry - 112), (416, ry + 112)]
    draw_filled_rounded_poly(m_prev, prev_tri, radius=16)

    # Part 4 (Gold): Bold Next Track (>|) lower-right
    m_next = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)
    draw_pill_bar(m_next, (848, ry - 110), (848, ry + 110), half_w=28)
    next_tri = [(788, ry), (608, ry - 112), (608, ry + 112)]
    draw_filled_rounded_poly(m_next, next_tri, radius=16)

    parts = [
        (m_spk, "blue"),
        (m_x, "gold"),
        (m_prev, "blue"),
        (m_next, "gold"),
    ]
    flares = [
        (428, 126, 95, 80, 22, (255, 225, 110), 1.05),   # Blue flare on top speaker edge
        (824, 172, 115, 95, 26, (90, 215, 255), 1.15),   # Molten gold flare on top-right of X
        (848, 650, 75, 65, 18, (80, 205, 255), 0.90),    # Gold glint on Next bar
    ]
    return finalize_rgba_sprite(parts, flares, seed=42)


def build_icon_2_playpause_volume_rgba():
    """
    BTN-15: System Multimedia Dial 2 (Press: Play/Pause | Rotate: Volume Down / Up).
    Bold 3D-beveled blue Play triangle + fiery molten gold Pause bars on top,
    electric blue (-) + metallic blue speaker with golden waves + molten gold (+) on bottom.
    """
    # Part 1 (Blue): Bold Play Triangle upper-left
    m_play = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)
    play_tri = [(164, 126), (164, 448), (448, 287)]
    draw_filled_rounded_poly(m_play, play_tri, radius=22)

    # Part 2 (Gold): Two Bold Pause Bars upper-right
    m_pause = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)
    draw_pill_bar(m_pause, (614, 152), (614, 422), half_w=42)
    draw_pill_bar(m_pause, (792, 152), (792, 422), half_w=42)

    # Part 3 (Blue): Volume Down (-) + Center Speaker lower-left/center
    m_vol_blue = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)
    ry = 758
    draw_pill_bar(m_vol_blue, (132, ry), (288, ry), half_w=28)
    spk_sm = [
        (368, ry - 42), (446, ry - 42), (540, ry - 112),
        (540, ry + 112), (446, ry + 42), (368, ry + 42),
    ]
    draw_filled_rounded_poly(m_vol_blue, spk_sm, radius=14)

    # Part 4 (Gold): Sound Waves + Volume Up (+) lower-right
    m_vol_gold = np.zeros((MASTER_S, MASTER_S), dtype=np.uint8)
    # Curved sound wave arc beside speaker
    cv2.ellipse(m_vol_gold, (552, ry), (56, 78), 0, -48, 48, 255, 32, lineType=cv2.LINE_AA)
    # Bold Plus (+)
    px, pr = 796, 86
    draw_pill_bar(m_vol_gold, (px - pr, ry), (px + pr, ry), half_w=28)
    draw_pill_bar(m_vol_gold, (px, ry - pr), (px, ry + pr), half_w=28)

    parts = [
        (m_play, "blue"),
        (m_pause, "gold"),
        (m_vol_blue, "blue"),
        (m_vol_gold, "gold"),
    ]
    flares = [
        (170, 134, 95, 80, 22, (255, 225, 110), 1.05),   # Blue flare on Play corner
        (792, 148, 115, 95, 26, (90, 215, 255), 1.15),   # Gold flare on Pause bar top
        (878, 758, 75, 65, 18, (80, 205, 255), 0.90),    # Gold glint on Plus tip
    ]
    return finalize_rgba_sprite(parts, flares, seed=99)


def alpha_composite_over_bgr(base_bgr, fg_bgra):
    """Standard Porter-Duff alpha composite of BGRA over BGR."""
    base = base_bgr.astype(np.float32)
    fg = fg_bgra[:, :, :3].astype(np.float32)
    a = (fg_bgra[:, :, 3].astype(np.float32) / 255.0)[:, :, None]
    out = base * (1.0 - a) + fg * a
    return np.clip(out, 0, 255).astype(np.uint8)


def save_icon_outputs(base_master, filename, glyph_bgra_master):
    """Export 186x186 & 372x372 transparent RGBA, dark slate, and keycap versions."""
    keycap_master = alpha_composite_over_bgr(base_master, cv2.resize(glyph_bgra_master, (MASTER_S, MASTER_S), interpolation=cv2.INTER_AREA))
    # Slightly inset glyph on keycap so it clears the square keycap's neon bezel
    inset = int(round(MASTER_S * 0.11))
    inner_sz = MASTER_S - 2 * inset
    glyph_inset = cv2.resize(glyph_bgra_master, (inner_sz, inner_sz), interpolation=cv2.INTER_AREA)
    keycap_master = base_master.copy()
    keycap_master[inset:inset + inner_sz, inset:inset + inner_sz] = alpha_composite_over_bgr(
        keycap_master[inset:inset + inner_sz, inset:inset + inner_sz], glyph_inset
    )

    keycap_186 = cv2.resize(keycap_master, (STD_S, STD_S), interpolation=cv2.INTER_AREA)
    keycap_372 = cv2.resize(keycap_master, (HIDPI_S, HIDPI_S), interpolation=cv2.INTER_AREA)

    glyph_186 = cv2.resize(glyph_bgra_master, (STD_S, STD_S), interpolation=cv2.INTER_AREA)
    glyph_372 = cv2.resize(glyph_bgra_master, (HIDPI_S, HIDPI_S), interpolation=cv2.INTER_AREA)

    slate_bg = np.full((STD_S, STD_S, 3), (18, 12, 10), dtype=np.uint8)
    slate_186 = alpha_composite_over_bgr(slate_bg, glyph_186)

    cv2.imwrite(os.path.join(DIRS["buttons"], f"{filename}.png"), keycap_186)
    cv2.imwrite(os.path.join(DIRS["buttons_hidpi"], f"{filename}_2x.png"), keycap_372)
    cv2.imwrite(os.path.join(DIRS["buttons_sq"], f"{filename}_sq186.png"), keycap_186)
    cv2.imwrite(os.path.join(DIRS["buttons_sq"], f"{filename}_sq372.png"), keycap_372)

    cv2.imwrite(os.path.join(DIRS["icons_trans"], f"icon_{filename}.png"), glyph_186)
    cv2.imwrite(os.path.join(DIRS["icons_hidpi"], f"icon_{filename}_2x.png"), glyph_372)
    cv2.imwrite(os.path.join(DIRS["icons_slate"], f"slate_{filename}.png"), slate_186)
    print(f"Generated vibrant Tech Impact RGBA + keycap set for {filename}")


def render_frame_mockup_preview(icon1_bgra, icon2_bgra):
    """Composite both transparent icons inside the user's Tech Impact frame for visual verification."""
    if not os.path.exists(USER_FRAME_PATH):
        return
    frame = cv2.imread(USER_FRAME_PATH)
    if frame is None:
        return
    frame_458 = cv2.resize(frame, (458, 196), interpolation=cv2.INTER_AREA)
    # Place Icon 1 in middle dial bay (cx=229, cy=114) and Icon 2 in right dial bay (cx=378, cy=114)
    icon_sz = 96
    for cx, bgra in [(229, icon1_bgra), (378, icon2_bgra)]:
        ic = cv2.resize(bgra, (icon_sz, icon_sz), interpolation=cv2.INTER_AREA)
        x1 = cx - icon_sz // 2
        y1 = 114 - icon_sz // 2
        frame_458[y1:y1 + icon_sz, x1:x1 + icon_sz] = alpha_composite_over_bgr(
            frame_458[y1:y1 + icon_sz, x1:x1 + icon_sz], ic
        )
    out_prev = os.path.join(THEME_DIR, "widget_backgrounds", "simulated_previews", "preview_multimedia_icons_in_frame.png")
    os.makedirs(os.path.dirname(out_prev), exist_ok=True)
    cv2.imwrite(out_prev, frame_458)
    print(f"Saved live frame mockup preview: {out_prev}")


def mirror_to_tech_impact_folder():
    """Mirror updated buttons, icons_isolated, and simulated preview into output/themes/Tech Impact."""
    for sub in ["buttons", "icons_isolated", "widget_backgrounds"]:
        src = os.path.join(THEME_DIR, sub)
        dst = os.path.join(MIRROR_THEME_DIR, sub)
        if os.path.exists(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
    print(f"Mirrored updated assets to: {MIRROR_THEME_DIR}")


def main():
    ensure_dirs()
    template = cv2.imread(TEMPLATE_PATH)
    if template is None:
        raise FileNotFoundError(f"Missing Tech Impact modular template: {TEMPLATE_PATH}")

    base_master = extract_blank_keycap_base(template)

    icon1_bgra = build_icon_1_mute_tracks_rgba()
    icon2_bgra = build_icon_2_playpause_volume_rgba()

    save_icon_outputs(base_master, "14_btn_media_mute_tracks", icon1_bgra)
    save_icon_outputs(base_master, "15_btn_media_playpause_volume", icon2_bgra)
    render_frame_mockup_preview(icon1_bgra, icon2_bgra)

    mirror_to_tech_impact_folder()
    print("Tech Impact vibrant metallic multimedia dial icons complete.")


if __name__ == "__main__":
    main()
