"""Draw docs/report/build/arch.png: (a) the testbed, (b) how CA picks an uplink."""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

INK, GREY, RED, BLUE = "#16213A", "#9AA3B2", "#C8333A", "#2F6DB5"


def box(ax, x, y, w, h, text, fc="white", ec=INK, fs=8.5, bold=False, lw=1.0):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec=ec, lw=lw))
    ax.text(x, y, text, ha="center", va="center", fontsize=fs, color=INK,
            fontweight="bold" if bold else "normal", linespacing=1.25)


def arrow(ax, a, b, color=INK, ls="-", lw=1.0, text=None, toff=(0, 0), fs=7.5, rad=0.0):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=9, color=color, lw=lw,
                                 linestyle=ls, connectionstyle="arc3,rad=%s" % rad,
                                 shrinkA=0, shrinkB=0))
    if text:
        ax.text((a[0] + b[0]) / 2 + toff[0], (a[1] + b[1]) / 2 + toff[1], text, fontsize=fs,
                color=color, ha="center", va="center")


def topology(ax):
    ax.set_xlim(0, 9.3)
    ax.set_ylim(-0.75, 5.0)
    ax.axis("off")
    spines = {"spine1": (2.6, 3.0), "spine2": (5.8, 3.0)}
    leaves = {"leaf%d" % i: (1.0 + 2.1 * (i - 1), 1.55) for i in range(1, 5)}
    for sx, sy in spines.values():
        for lx, ly in leaves.values():
            ax.plot([sx, lx], [sy - 0.22, ly + 0.22], color=GREY, lw=1.0, zorder=0)
    # one probe: leaf4 -> spine2 -> leaf1 (each probe also goes up the other uplink)
    l4, l1, s2 = leaves["leaf4"], leaves["leaf1"], spines["spine2"]
    arrow(ax, (l4[0] + 0.12, l4[1] + 0.22), (s2[0] + 0.12, s2[1] - 0.22), color=RED, ls="--", lw=1.6)
    arrow(ax, (s2[0] - 0.12, s2[1] - 0.22), (l1[0] + 0.12, l1[1] + 0.22), color=RED, ls="--", lw=1.6)
    for name, (x, y) in spines.items():
        box(ax, x, y, 1.35, 0.44, name, fc="#EEF0F4")
    for i, (name, (x, y)) in enumerate(leaves.items(), start=1):
        box(ax, x, y, 1.35, 0.44, name, fc="#EEF0F4")
        for j, dx in ((1, -0.36), (2, 0.36)):
            hx, hy = x + dx, 0.25
            ax.plot([x, hx], [y - 0.22, hy + 0.17], color=GREY, lw=0.8, zorder=0)
            box(ax, hx, hy, 0.62, 0.34, "h%d%d" % (i, j), fs=7.5)
    box(ax, 4.2, 4.45, 4.6, 0.55, "P4Runtime controller (Python)", fc="#FBEFEF", ec=RED, fs=8.5, bold=True)
    ax.text(4.2, 3.92, "tables + mode  ·  probe PacketOut every 50 ms  ·  port counters → ECMP failover",
            ha="center", va="center", fontsize=7.2, color=INK)
    ax.text(4.2, 2.35, "fabric links: 500 pkt/s, 64-packet queue", ha="center", fontsize=7.2, color="#555E70",
            bbox=dict(fc="white", ec="none", pad=0.6))
    ax.text(6.75, 3.0, "probe leaf4 → leaf1:\ncarries the max load of\nthe ports on the way", ha="left",
            va="center", fontsize=7.2, color=RED, linespacing=1.2)
    ax.text(0.0, -0.62, "(a) Testbed: bmv2 switches in Mininet, all running one P4 program (lb.p4)",
            fontsize=8, color=INK, ha="left")


def decision(ax):
    ax.set_xlim(0, 7.6)
    ax.set_ylim(-0.75, 5.0)
    ax.axis("off")
    box(ax, 3.9, 4.55, 4.0, 0.5, "data packet arrives at source leaf", fc="#EEF0F4")
    box(ax, 3.9, 3.65, 3.6, 0.55, "gap since last packet of\nthis flow < flowlet timeout?")
    arrow(ax, (3.9, 4.3), (3.9, 3.93))
    box(ax, 1.3, 2.6, 2.4, 0.6, "pinned uplink still\nhears probes?")
    arrow(ax, (3.0, 3.37), (1.7, 2.9), text="yes", toff=(-0.2, 0.15))
    box(ax, 0.75, 1.45, 1.45, 0.48, "keep uplink", fc="#EAF1FA", ec=BLUE)
    arrow(ax, (0.85, 2.3), (0.75, 1.69), text="yes", toff=(-0.3, 0))
    arrow(ax, (2.1, 2.3), (2.9, 1.72), color=RED)
    ax.text(2.62, 2.12, "no → repin\n(data-plane failover)", fontsize=7, color=RED, ha="left", va="center",
            linespacing=1.15)
    arrow(ax, (4.7, 3.37), (5.0, 1.72), text="no: new flowlet", toff=(0.95, 0.25))
    box(ax, 5.0, 1.2, 4.9, 1.0,
        "for each uplink with fresh probes:\n"
        "eff = max(probe cost, local DRE) × link weight\n"
        "pick min eff (ties → flow hash)\n"
        "none fresh → fall back to ECMP table", fc="#FBEFEF", ec=RED, fs=7.6)
    box(ax, 5.0, 0.12, 4.2, 0.44, "reserve 48 KB on chosen uplink's DRE", fc="white", ec=RED, fs=7.6)
    arrow(ax, (5.0, 0.7), (5.0, 0.34))
    ax.text(0.0, -0.62, "(b) Uplink choice in CA mode (HULA-lite)", fontsize=8, color=INK, ha="left")


def main(out):
    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, (a, b) = plt.subplots(1, 2, figsize=(9.2, 3.35), gridspec_kw={"width_ratios": [1.1, 1]})
    topology(a)
    decision(b)
    fig.subplots_adjust(left=0.01, right=0.995, top=0.99, bottom=0.02, wspace=0.04)
    fig.savefig(out, dpi=200)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "build", "arch.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    main(out)
    print(out)
