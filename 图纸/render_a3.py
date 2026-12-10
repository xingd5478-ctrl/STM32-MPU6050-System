# -*- coding: utf-8 -*-
"""Render DXF to true A3 PDF/PNG with matplotlib (full control of size, fonts, lineweights)."""
import os
import glob
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Circle
import ezdxf

plt.rcParams["font.family"] = ["SimHei", "Microsoft YaHei"]
plt.rcParams["axes.unicode_minus"] = False

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")

MM2IN = 1 / 25.4
LW = {"FRAME": 0.70, "POWER": 0.50, "SIGNAL": 0.25, "TEXT": 0.18, "TABLE": 0.25}


def render(dxf_path, pdf_path, png_path):
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()
    fig = plt.figure(figsize=(420 * MM2IN, 297 * MM2IN), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 420)
    ax.set_ylim(0, 297)
    ax.set_aspect("equal")
    ax.axis("off")

    for e in msp:
        layer = e.dxf.layer
        lw = LW.get(layer, 0.25) * 2.835  # mm -> pt
        if e.dxftype() == "LWPOLYLINE":
            pts = [(p[0], p[1]) for p in e.get_points("xy")]
            if e.closed:
                pts.append(pts[0])
            ax.add_line(Line2D([p[0] for p in pts], [p[1] for p in pts],
                               lw=lw, color="black", solid_capstyle="round"))
        elif e.dxftype() == "LINE":
            s, t = e.dxf.start, e.dxf.end
            ax.add_line(Line2D([s.x, t.x], [s.y, t.y], lw=lw, color="black"))
        elif e.dxftype() == "CIRCLE":
            c = e.dxf.center
            ax.add_patch(Circle((c.x, c.y), e.dxf.radius, fill=False, lw=lw, color="black"))
        elif e.dxftype() == "TEXT":
            pos = e.dxf.insert
            txt = e.dxf.text
            align = e.get_align_enum() if hasattr(e, "get_align_enum") else None
            ha = "left"
            try:
                from ezdxf.enums import TextEntityAlignment
                a = e.get_placement()[0] if e.get_placement() else TextEntityAlignment.LEFT
                if a in (TextEntityAlignment.RIGHT, TextEntityAlignment.MIDDLE_RIGHT):
                    ha = "right"
                elif a in (TextEntityAlignment.CENTER, TextEntityAlignment.MIDDLE_CENTER):
                    ha = "center"
            except Exception:
                pass
            ax.text(pos.x, pos.y, txt, fontsize=e.dxf.height * 2.835,
                    ha=ha, va="baseline", family="SimHei", color="black")

    fig.savefig(pdf_path)
    fig.savefig(png_path, dpi=200)
    plt.close(fig)
    print("rendered", pdf_path)


for dxf in sorted(glob.glob(os.path.join(OUT, "DQ-*.dxf"))):
    base = os.path.splitext(dxf)[0]
    render(dxf, base + "_A3.pdf", base + "_A3.png")
