#!/usr/bin/env python3
"""Render a true 3D-projected translucent holographic tech core & orbiting stack GIF."""

from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT_PATH = Path(__file__).resolve().parent.parent / "assets" / "showcase-3d.gif"

# Canvas dimensions (render at 2x for crisp antialiasing, then downsample)
W, H = 900, 320
SCALE = 2
SW, SH = W * SCALE, H * SCALE
FRAMES = 48  # smooth 2.16s seamless 3D loop (~22 fps)
FRAME_MS = 45

FONT_MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def rot_x(p, a):
    x, y, z = p
    c, s = math.cos(a), math.sin(a)
    return (x, y * c - z * s, y * s + z * c)


def rot_y(p, a):
    x, y, z = p
    c, s = math.cos(a), math.sin(a)
    return (x * c + z * s, y, -x * s + z * c)


def rot_z(p, a):
    x, y, z = p
    c, s = math.cos(a), math.sin(a)
    return (x * c - y * s, x * s + y * c, z)


def project(p, cx, cy, fov=540.0, cam_z=6.6):
    x, y, z = p
    denom = max(cam_z - z, 0.4)
    factor = fov / denom
    return (cx + x * factor, cy + y * factor, factor, z)


def vec_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vec_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def vec_norm(a):
    l = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


def vec_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def lerp_color(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(len(c1)))


def make_icosahedron(radius=1.02):
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    raw = [
        (-1, phi, 0), (1, phi, 0), (-1, -phi, 0), (1, -phi, 0),
        (0, -1, phi), (0, 1, phi), (0, -1, -phi), (0, 1, -phi),
        (phi, 0, -1), (phi, 0, 1), (-phi, 0, -1), (-phi, 0, 1),
    ]
    verts = [tuple(c * (radius / math.sqrt(1 + phi * phi)) for c in v) for v in raw]
    faces = [
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    ]
    return verts, faces


def make_octahedron(radius=0.56):
    verts = [
        (radius, 0, 0), (-radius, 0, 0),
        (0, radius, 0), (0, -radius, 0),
        (0, 0, radius), (0, 0, -radius),
    ]
    faces = [
        (0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4),
        (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5),
    ]
    return verts, faces


def build_base_background():
    bg = Image.new("RGBA", (SW, SH), (9, 14, 28, 255))
    draw = ImageDraw.Draw(bg, "RGBA")
    for y in range(SH):
        t = y / (SH - 1)
        draw.line([(0, y), (SW, y)], fill=lerp_color((8, 13, 26, 255), (14, 22, 40, 255), t))

    glow = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    gd.ellipse([SW * 0.30, SH * 0.08, SW * 0.70, SH * 0.90], fill=(56, 189, 248, 38))
    gd.ellipse([SW * 0.46, SH * 0.14, SW * 0.86, SH * 0.94], fill=(129, 140, 248, 36))
    gd.ellipse([SW * 0.15, SH * 0.22, SW * 0.45, SH * 0.88], fill=(52, 211, 153, 26))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=54 * SCALE))
    return Image.alpha_composite(bg, glow)


def composite_poly(canvas, pts2, fill_rgba, outline_rgba=None, width=1):
    """Properly alpha-blend a translucent polygon onto an RGBA canvas."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer, "RGBA")
    ld.polygon(pts2, fill=fill_rgba)
    if outline_rgba:
        # Closed polyline for crisp antialiased edge width
        ld.line(pts2 + [pts2[0]], fill=outline_rgba, width=width, joint="curve")
    return Image.alpha_composite(canvas, layer)


def composite_circle(canvas, cx, cy, r, fill_rgba):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer, "RGBA")
    ld.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill_rgba)
    return Image.alpha_composite(canvas, layer)


def draw_hud(img, t, font_hud, font_small):
    d = ImageDraw.Draw(img, "RGBA")
    pad = 2 * SCALE
    rad = 16 * SCALE
    d.rounded_rectangle([pad, pad, SW - pad, SH - pad], radius=rad, outline=(30, 41, 59, 240), width=2 * SCALE)

    # Luminous top accent strip
    for x in range(0, SW, 4):
        u = x / SW
        if u < 0.5:
            col = lerp_color((56, 189, 248, 225), (129, 140, 248, 225), u * 2)
        else:
            col = lerp_color((129, 140, 248, 225), (52, 211, 153, 225), (u - 0.5) * 2)
        d.line([(x, 3 * SCALE), (x + 4, 3 * SCALE)], fill=col, width=3 * SCALE)

    # Travelling bright beam on top border
    seg_w = 150 * SCALE
    bx = int(((t * 1.0) % 1.0) * (SW + seg_w)) - seg_w
    d.line([(bx, 3 * SCALE), (bx + seg_w, 3 * SCALE)], fill=(224, 242, 254, 245), width=4 * SCALE)

    # Corner brackets
    b_len = 16 * SCALE
    m = 16 * SCALE
    bc = (56, 189, 248, 135)
    bw = 2 * SCALE
    for (x1, y1, x2, y2) in [
        (m, m, m + b_len, m), (m, m, m, m + b_len),
        (SW - m - b_len, m, SW - m, m), (SW - m, m, SW - m, m + b_len),
        (m, SH - m, m + b_len, SH - m), (m, SH - m - b_len, m, SH - m),
        (SW - m - b_len, SH - m, SW - m, SH - m), (SW - m, SH - m - b_len, SW - m, SH - m),
    ]:
        d.line([(x1, y1), (x2, y2)], fill=bc, width=bw)

    # Top-left HUD title
    d.text((32 * SCALE, 21 * SCALE), "3D TECH CORE  //  ORBITAL PROJECTION", font=font_hud, fill=(56, 189, 248, 230))
    d.text((32 * SCALE, 38 * SCALE), "Translucent Glass Mesh · Depth-Sorted Stack", font=font_small, fill=(148, 163, 184, 200))

    # Top-right pulsing badge
    pulse = 0.55 + 0.45 * math.sin(t * 2 * math.pi * 2)
    rx, ry = SW - 36 * SCALE, 28 * SCALE
    d.ellipse([rx - 4.5 * SCALE, ry - 4.5 * SCALE, rx + 4.5 * SCALE, ry + 4.5 * SCALE], fill=(52, 211, 153, int(115 + 140 * pulse)))
    d.text((SW - 108 * SCALE, 21 * SCALE), "3D ENGINE", font=font_hud, fill=(148, 163, 184, 215))

    # Clean bottom-left mini axis gizmo inside dark pill so grid never crosses text
    d.rounded_rectangle([26 * SCALE, SH - 54 * SCALE, 158 * SCALE, SH - 22 * SCALE], radius=8 * SCALE, fill=(9, 14, 28, 210), outline=(30, 41, 59, 190), width=1 * SCALE)
    gx, gy = 48 * SCALE, SH - 38 * SCALE
    axis_len = 13 * SCALE
    ay = t * 2 * math.pi
    ax = 0.45
    for vec, col in [((1, 0, 0), (56, 189, 248, 240)), ((0, -1, 0), (52, 211, 153, 240)), ((0, 0, 1), (129, 140, 248, 240))]:
        rv = rot_x(rot_y(vec, ay), ax)
        ex, ey = gx + rv[0] * axis_len, gy + rv[1] * axis_len
        d.line([(gx, gy), (ex, ey)], fill=col, width=2 * SCALE)
        d.ellipse([ex - 2 * SCALE, ey - 2 * SCALE, ex + 2 * SCALE, ey + 2 * SCALE], fill=col)
    d.text((71 * SCALE, SH - 44 * SCALE), "ROT(X,Y,Z)", font=font_small, fill=(148, 163, 184, 220))

    # Bottom-right subtle pill badge
    d.rounded_rectangle([SW - 252 * SCALE, SH - 50 * SCALE, SW - 26 * SCALE, SH - 22 * SCALE], radius=8 * SCALE, fill=(9, 14, 28, 210), outline=(30, 41, 59, 190), width=1 * SCALE)
    d.text((SW - 238 * SCALE, SH - 42 * SCALE), "DEEPAK SAH  ·  FULL-STACK", font=font_small, fill=(148, 163, 184, 220))


def rounded_alpha_mask():
    mask = Image.new("L", (SW, SH), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([1 * SCALE, 1 * SCALE, SW - 1 * SCALE, SH - 1 * SCALE], radius=16 * SCALE, fill=255)
    return mask


def main():
    font_hud = ImageFont.truetype(FONT_MONO_BOLD, 10.5 * SCALE)
    font_small = ImageFont.truetype(FONT_MONO_BOLD, 9.2 * SCALE)
    font_pill = ImageFont.truetype(FONT_SANS_BOLD, 10.5 * SCALE)

    ico_v, ico_f = make_icosahedron(radius=1.02)
    oct_v, oct_f = make_octahedron(radius=0.54)

    # Slightly tighter 3D tilted orbital rings so every tech pill stays cleanly inside frame
    orbits = [
        (2.12, 2.12, 0.34, -0.18, (56, 189, 248), 1, [
            ("TypeScript", (56, 189, 248)),
            ("Node.js", (52, 211, 153)),
            ("React", (125, 211, 252)),
            ("Next.js", (203, 213, 225)),
        ]),
        (2.58, 2.58, -0.32, 0.24, (129, 140, 248), -1, [
            ("Java", (251, 191, 36)),
            ("Spring Boot", (52, 211, 153)),
            ("PostgreSQL", (129, 140, 248)),
            ("Docker", (56, 189, 248)),
        ]),
    ]

    particles = []
    for i in range(38):
        ang = i * 2.39996
        rad = 1.55 + (i % 6) * 0.38
        yy = ((i % 7) - 3) * 0.30
        col = [(56, 189, 248), (129, 140, 248), (52, 211, 153)][i % 3]
        particles.append((math.cos(ang) * rad, yy, math.sin(ang) * rad, col, 1.3 + (i % 3) * 0.8))

    base_bg = build_base_background()
    round_mask = rounded_alpha_mask()
    github_dark_canvas = Image.new("RGB", (SW, SH), (13, 17, 23))

    light_dir = vec_norm((-0.45, -0.65, 0.80))
    cx, cy = SW * 0.5, SH * 0.47
    fov = 560.0 * SCALE
    cam_z = 6.8

    frames = []
    for fi in range(FRAMES):
        t = fi / FRAMES
        theta = t * 2.0 * math.pi

        frame = base_bg.copy()
        grid_draw = ImageDraw.Draw(frame, "RGBA")

        # 1. Receding 3D perspective floor grid
        floor_y = 1.66
        scroll = (t * 1.0) % 1.0
        for gx in range(-6, 7):
            p1 = project((gx * 0.78, floor_y, -5.2), cx, cy, fov=fov, cam_z=cam_z)
            p2 = project((gx * 0.78, floor_y, 2.2), cx, cy, fov=fov, cam_z=cam_z)
            alpha = max(14, 68 - abs(gx) * 8)
            grid_draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(56, 189, 248, alpha), width=1 * SCALE)
        for gz in range(10):
            z = -5.2 + (gz + scroll) * 0.74
            p1 = project((-4.7, floor_y, z), cx, cy, fov=fov, cam_z=cam_z)
            p2 = project((4.7, floor_y, z), cx, cy, fov=fov, cam_z=cam_z)
            depth_fade = max(0.0, min(1.0, (z + 5.2) / 7.4))
            grid_draw.line([(p1[0], p1[1]), (p2[0], p2[1])], fill=(56, 189, 248, int(10 + 58 * depth_fade)), width=1 * SCALE)

        # Depth-sorted scene list: (z_key, kind, payload)
        items = []

        # Orbit rings & tech pills
        for rx, rz, tx, tz, rcol, spd, nodes in orbits:
            steps = 64
            ring_pts = [rot_z(rot_x((math.cos((s / steps) * 2 * math.pi) * rx, 0.0, math.sin((s / steps) * 2 * math.pi) * rz), tx), tz) for s in range(steps + 1)]
            for s in range(steps):
                pa, pb = ring_pts[s], ring_pts[s + 1]
                za = (pa[2] + pb[2]) * 0.5
                p1 = project(pa, cx, cy, fov=fov, cam_z=cam_z)
                p2 = project(pb, cx, cy, fov=fov, cam_z=cam_z)
                front = max(0.0, min(1.0, (za + 2.6) / 5.2))
                items.append((za, "line", (p1[0], p1[1], p2[0], p2[1], (*rcol, int(38 + 135 * front)), max(1, int((1.0 + 1.1 * front) * SCALE)))))

            for idx, (label, bcol) in enumerate(nodes):
                ang = (idx / len(nodes)) * 2.0 * math.pi + spd * theta
                p = rot_z(rot_x((math.cos(ang) * rx, 0.0, math.sin(ang) * rz), tx), tz)
                px, py, _, pz = project(p, cx, cy, fov=fov, cam_z=cam_z)
                dt = max(0.0, min(1.0, (pz + 2.6) / 5.2))
                items.append((pz + 0.08, "pill", (px, py, label, bcol, dt)))

        # Ambient 3D particles
        for px0, py0, pz0, pcol, pr in particles:
            rp = rot_y((px0, py0 + 0.12 * math.sin(theta + px0 * 2.0), pz0), theta)
            sx, sy, _, sz = project(rp, cx, cy, fov=fov, cam_z=cam_z)
            dt = max(0.0, min(1.0, (sz + 3.4) / 6.8))
            items.append((sz, "dot", (sx, sy, max(1, int(pr * SCALE * (0.55 + 0.7 * dt))), (*pcol, int(45 + 165 * dt)))))

        # Glowing energy core orb
        core_r = int((38 + 7 * math.sin(theta * 2)) * SCALE)
        core_r2 = int((16 + 3 * math.sin(theta * 2)) * SCALE)
        items.append((0.0, "glow_orb", (cx, cy, core_r, (56, 189, 248, 72))))
        items.append((0.01, "glow_orb", (cx, cy, core_r2, (224, 242, 254, 195))))

        # Inner counter-rotating emerald octahedron core
        oct_rot = [rot_x(rot_y(v, -theta * 2), theta) for v in oct_v]
        for f in oct_f:
            pts3 = [oct_rot[i] for i in f]
            zc = sum(p[2] for p in pts3) / 3.0
            n = vec_norm(vec_cross(vec_sub(pts3[1], pts3[0]), vec_sub(pts3[2], pts3[0])))
            lit = abs(vec_dot(n, light_dir))
            fc = lerp_color((16, 185, 129), (167, 243, 208), lit)
            pts2 = [(p[0], p[1]) for p in (project(pt, cx, cy, fov=fov, cam_z=cam_z) for pt in pts3)]
            items.append((zc, "glass", (pts2, (*fc, int(88 + 90 * lit)), (167, 243, 208, 220), max(1, int(1.4 * SCALE)))))

        # Outer translucent holographic glass icosahedron
        ico_rot = [rot_x(rot_y(v, theta), 0.30 + theta) for v in ico_v]
        ico_proj = [project(v, cx, cy, fov=fov, cam_z=cam_z) for v in ico_rot]
        for f in ico_f:
            pts3 = [ico_rot[i] for i in f]
            pts2 = [(ico_proj[i][0], ico_proj[i][1]) for i in f]
            zc = sum(p[2] for p in pts3) / 3.0
            n = vec_norm(vec_cross(vec_sub(pts3[1], pts3[0]), vec_sub(pts3[2], pts3[0])))
            diffuse = abs(vec_dot(n, light_dir))
            fresnel = (1.0 - abs(n[2])) ** 1.5
            depth_t = max(0.0, min(1.0, (zc + 1.05) / 2.1))
            base_c = lerp_color((56, 189, 248), (129, 140, 248), depth_t)
            fc = lerp_color(base_c, (224, 242, 254), 0.35 * diffuse + 0.45 * fresnel)
            # True translucent crystal glass!
            fill_a = int(20 + 42 * diffuse + 46 * fresnel) if n[2] >= 0 else int(10 + 18 * diffuse)
            edge_a = int(95 + 145 * depth_t)
            items.append((zc, "glass", (pts2, (*fc, fill_a), (125, 211, 252, edge_a), max(1, int(1.6 * SCALE)))))

        # Glowing vertices on outer icosahedron
        for v3, v2 in zip(ico_rot, ico_proj):
            dt = max(0.0, min(1.0, (v3[2] + 1.05) / 2.1))
            items.append((v3[2] + 0.05, "dot", (v2[0], v2[1], int((2.6 + 2.0 * dt) * SCALE), (224, 242, 254, int(115 + 140 * dt)))))

        # Sort back-to-front and render properly with real alpha compositing for glass/orbs
        items.sort(key=lambda x: x[0])
        overlay_draw = ImageDraw.Draw(frame, "RGBA")
        for _, kind, payload in items:
            if kind in ("line", "dot"):
                # Flush any direct draw primitives directly
                if kind == "line":
                    x1, y1, x2, y2, col, lw = payload
                    overlay_draw.line([(x1, y1), (x2, y2)], fill=col, width=lw)
                else:
                    x, y, r, col = payload
                    overlay_draw.ellipse([x - r, y - r, x + r, y + r], fill=col)
            elif kind == "glass":
                pts2, fill_rgba, out_rgba, lw = payload
                frame = composite_poly(frame, pts2, fill_rgba, out_rgba, lw)
                overlay_draw = ImageDraw.Draw(frame, "RGBA")
            elif kind == "glow_orb":
                ox, oy, r, col = payload
                frame = composite_circle(frame, ox, oy, r, col)
                overlay_draw = ImageDraw.Draw(frame, "RGBA")
            elif kind == "pill":
                x, y, lbl, bcol, dt = payload
                sc = 0.78 + 0.30 * dt
                a_fill = int(165 + 80 * dt)
                a_txt = int(155 + 100 * dt)
                bbox = overlay_draw.textbbox((0, 0), lbl, font=font_pill)
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                pw = int((tw + 26 * SCALE) * sc)
                ph = int((th + 13 * SCALE) * sc)
                overlay_draw.rounded_rectangle(
                    [x - pw * 0.5, y - ph * 0.5, x + pw * 0.5, y + ph * 0.5],
                    radius=ph * 0.5,
                    fill=(10, 16, 30, a_fill),
                    outline=(*bcol, int(130 + 120 * dt)),
                    width=max(1, int(1.4 * SCALE)),
                )
                dr = max(2, int(3.0 * SCALE * sc))
                dx = x - pw * 0.5 + int(10 * SCALE * sc)
                overlay_draw.ellipse([dx - dr, y - dr, dx + dr, y + dr], fill=(*bcol, a_txt))
                overlay_draw.text((dx + int(7 * SCALE * sc), y - th * 0.58), lbl, font=font_pill, fill=(241, 245, 249, a_txt))

        draw_hud(frame, t, font_hud, font_small)

        out_frame = github_dark_canvas.copy()
        out_frame.paste(frame.convert("RGB"), (0, 0), round_mask)
        small = out_frame.resize((W, H), Image.Resampling.LANCZOS)
        pal = small.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
        frames.append(pal)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        OUT_PATH,
        save_all=True,
        append_images=frames[1:],
        duration=FRAME_MS,
        loop=0,
        optimize=True,
        disposal=2,
    )
    print(f"Wrote {OUT_PATH} ({len(frames)} frames, {OUT_PATH.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
