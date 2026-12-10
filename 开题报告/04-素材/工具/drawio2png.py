# -*- coding: utf-8 -*-
"""Render a draw.io (mxGraph) file to a high-resolution PNG with Pillow.

Supports the subset used by the project figures: vertices (text / rounded
rect), orthogonal edges with block arrows, html labels (<br>, <b>).
"""
import io
import os
import re
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

SCALE = 3.4
MARGIN = 24
REG = r"C:\Windows\Fonts\msyh.ttc"
BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


def parse_style(s):
    out = {}
    for part in (s or "").split(";"):
        if not part.strip():
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            out[part.strip()] = True
    return out


def hex_color(v, default="#000000"):
    if not v or v == "none":
        return None
    if v.startswith("#"):
        return v
    named = {"white": "#FFFFFF", "black": "#000000", "red": "#FF0000"}
    return named.get(v.lower(), default)


def parse_html(v):
    """Return list of (text, bold) lines."""
    v = v or ""
    v = re.sub(r"<br\s*/?>", "\n", v, flags=re.I)
    v = re.sub(r"</div>", "\n", v, flags=re.I)
    v = re.sub(r"<div[^>]*>", "", v, flags=re.I)
    lines = []
    for raw_line in v.split("\n"):
        segs = re.split(r"(<b>|</b>|<strong>|</strong>)", raw_line, flags=re.I)
        bold = False
        buf = []
        for seg in segs:
            low = seg.lower()
            if low in ("<b>", "<strong>"):
                bold = True
            elif low in ("</b>", "</strong>"):
                bold = False
            elif seg:
                txt = re.sub(r"<[^>]+>", "", seg)
                txt = txt.replace("&nbsp;", " ").replace("&amp;", "&")
                txt = txt.replace("&lt;", "<").replace("&gt;", ">")
                buf.append((txt, bold))
        if not buf:
            lines.append([("", False)])
        else:
            lines.append(buf)
    return lines


def wrap_segments(segs, font_get, max_w):
    """Greedy char wrap, preserving bold flags -> list of lines of segments."""
    text = "".join(t for t, _ in segs)
    if not text:
        return [[("", False)]]
    # measure whole line first
    def width_of(s, bold):
        f = font_get(bold)
        return f.getlength(s)

    if sum(width_of(t, b) for t, b in segs) <= max_w:
        return [segs]
    lines, cur, cur_w = [], [], 0.0
    for t, b in segs:
        for ch in t:
            w = width_of(ch, b)
            if cur_w + w > max_w and cur:
                lines.append(cur)
                cur, cur_w = [], 0.0
            cur.append((ch, b))
            cur_w += w
    if cur:
        lines.append(cur)
    # merge single chars back into runs
    merged = []
    for ln in lines:
        out, acc, flag = [], "", None
        for ch, b in ln:
            if b != flag and acc:
                out.append((acc, flag))
                acc = ""
            flag = b
            acc += ch
        if acc:
            out.append((acc, flag))
        merged.append(out)
    return merged


def render(drawio_path, png_path, bg="#FFFFFF"):
    root = ET.parse(drawio_path).getroot()
    model = root.find(".//mxGraphModel")

    cells = {}
    for c in model.iter("mxCell"):
        cells[c.get("id")] = c

    # bounds
    xs, ys, xe, ye = [], [], [], []
    for cid, c in cells.items():
        if c.get("vertex") == "1":
            g = c.find("mxGeometry")
            if g is None:
                continue
            x, y = float(g.get("x") or 0), float(g.get("y") or 0)
            w, h = float(g.get("width") or 0), float(g.get("height") or 0)
            xs.append(x)
            ys.append(y)
            xe.append(x + w)
            ye.append(y + h)
    minx, miny = min(xs) - MARGIN, min(ys) - MARGIN
    maxx, maxy = max(xe) + MARGIN, max(ye) + MARGIN
    W = int((maxx - minx) * SCALE)
    H = int((maxy - miny) * SCALE)

    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)

    def S(v):
        return v * SCALE

    def P(x, y):
        return (S(x - minx), S(y - miny))

    font_cache = {}

    def font(size, bold):
        key = (round(size, 1), bold)
        if key not in font_cache:
            font_cache[key] = ImageFont.truetype(BOLD if bold else REG, int(round(size * SCALE)))
        return font_cache[key]

    def draw_text_block(cx, cy, box_w, box_h, segs, base_size, color, align="center",
                        valign="middle"):
        lines = wrap_segments(segs, lambda b: font(base_size, b), box_w - 8 * SCALE)
        line_h = base_size * 1.32 * SCALE
        total_h = line_h * len(lines)
        y0 = cy - total_h / 2 if valign == "middle" else (
            cy - box_h / 2 + 4 * SCALE if valign == "top" else cy + box_h / 2 - total_h)
        for i, ln in enumerate(lines):
            widths = [font(base_size, b).getlength(t) for t, b in ln]
            lw = sum(widths)
            if align == "left":
                x = cx - box_w / 2 + 8 * SCALE
            elif align == "right":
                x = cx + box_w / 2 - 8 * SCALE - lw
            else:
                x = cx - lw / 2
            for (t, b), w in zip(ln, widths):
                d.text((x, y0 + i * line_h), t, font=font(base_size, b), fill=color)
                x += w

    # ---- edges first (so boxes overlay them) ---------------------------
    for cid, c in cells.items():
        if c.get("edge") != "1":
            continue
        st = parse_style(c.get("style"))
        src, tgt = cells.get(c.get("source")), cells.get(c.get("target"))
        if src is None or tgt is None:
            continue
        gs, gt = src.find("mxGeometry"), tgt.find("mxGeometry")
        sx = float(gs.get("x")) + float(gs.get("width")) / 2
        sy = float(gs.get("y")) + float(gs.get("height"))
        tx = float(gt.get("x")) + float(gt.get("width")) / 2
        ty = float(gt.get("y"))
        color = hex_color(st.get("strokeColor"), "#5A5A5A")
        lw = max(1, int(round(float(st.get("strokeWidth", 1)) * SCALE)))
        midy = (sy + ty) / 2
        pts = [P(sx, sy), P(sx, midy), P(tx, midy), P(tx, ty)]
        dashed = st.get("dashed") == "1"
        if dashed:
            # manual dashes
            for a, b in zip(pts, pts[1:]):
                x1, y1 = a
                x2, y2 = b
                L = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
                if L == 0:
                    continue
                n = int(L // (10 * SCALE)) + 1
                for k in range(n):
                    t0 = k / n
                    t1 = min(1, t0 + 0.55 / n)
                    d.line([(x1 + (x2 - x1) * t0, y1 + (y2 - y1) * t0),
                            (x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1)],
                           fill=color, width=lw)
        else:
            d.line(pts, fill=color, width=lw, joint="curve")
        # block arrow head
        if st.get("endArrow") in (None, "block", "classic"):
            ah = 9 * SCALE
            aw = 6 * SCALE
            d.polygon([(pts[-1][0], pts[-1][1]),
                       (pts[-1][0] - aw, pts[-1][1] - ah),
                       (pts[-1][0] + aw, pts[-1][1] - ah)], fill=color)

    # ---- vertices ------------------------------------------------------
    for cid, c in cells.items():
        if c.get("vertex") != "1":
            continue
        g = c.find("mxGeometry")
        if g is None:
            continue
        x, y = float(g.get("x")), float(g.get("y"))
        w, h = float(g.get("width")), float(g.get("height"))
        st = parse_style(c.get("style"))
        fill = hex_color(st.get("fillColor"))
        stroke = hex_color(st.get("strokeColor"))
        sw = float(st.get("strokeWidth", 1))
        x0, y0 = P(x, y)
        x1, y1 = P(x + w, y + h)
        box = [x0, y0, x1, y1]
        radius = (10 * SCALE) if st.get("rounded") == "1" else 0
        if fill or stroke:
            d.rounded_rectangle(box, radius=radius, fill=fill, outline=stroke,
                                width=max(1, int(round(sw * SCALE))))
        value = c.get("value") or ""
        if not value.strip():
            continue
        size = float(st.get("fontSize", 12))
        color = hex_color(st.get("fontColor") or "#000000", "#000000")
        align = st.get("align", "center")
        valign = st.get("verticalAlign", "middle")
        segs = []
        for ln_i, ln in enumerate(parse_html(value)):
            if ln_i:
                segs.append(("\n", False))
            segs.extend(ln)
        # split into visual lines handled by wrap_segments -> replace \n by new lines
        blocks = [b for b in segs]
        # draw line by line, honouring explicit newlines
        line_groups, cur = [], []
        for t, b in blocks:
            if t == "\n":
                line_groups.append(cur)
                cur = []
            else:
                cur.append((t, b))
        line_groups.append(cur)
        rendered = []
        plain_text = (fill is None and stroke is None)
        for lg in line_groups:
            if plain_text:
                rendered.append(lg)
            else:
                rendered.extend(wrap_segments(lg, lambda b: font(size, b), w * SCALE - 10 * SCALE))
        line_h = size * 1.34 * SCALE
        total_h = line_h * len(rendered)
        cx, cy = P(x + w / 2, y + h / 2)
        y0 = cy - total_h / 2
        for i, ln in enumerate(rendered):
            widths = [font(size, b).getlength(t) for t, b in ln]
            lw_ = sum(widths)
            if align == "left":
                lx = P(x, y)[0] + 8 * SCALE
            elif align == "right":
                lx = P(x + w, y)[0] - 8 * SCALE - lw_
            else:
                lx = cx - lw_ / 2
            for (t, b), wd in zip(ln, widths):
                d.text((lx, y0 + i * line_h), t, font=font(size, b), fill=color)
                lx += wd

    img.save(png_path, "PNG", optimize=True)
    return img.size


if __name__ == "__main__":
    src = r"..\工创\信息技术新工科竞赛_作品提交\01_作品文档\插图\图2-1_系统总体架构.drawio"
    dst = os.path.join("img", "fig", "arch_drawio.png")
    size = render(src, dst)
    print("rendered", dst, size, os.path.getsize(dst), "bytes")
