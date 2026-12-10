# -*- coding: utf-8 -*-
"""Render DQ-01..04 DXF to PNG/PDF for inspection."""
import os
import glob
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import ezdxf
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")

for path in sorted(glob.glob(os.path.join(OUT, "DQ-*.dxf"))):
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    fig = plt.figure(figsize=(420 / 25.4, 297 / 25.4), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ctx = RenderContext(doc)
    backend = MatplotlibBackend(ax)
    Frontend(ctx, backend).draw_layout(msp, finalize=True)
    base = os.path.splitext(path)[0]
    fig.savefig(base + ".png", dpi=200)
    fig.savefig(base + ".pdf")
    plt.close(fig)
    print("rendered", base)
