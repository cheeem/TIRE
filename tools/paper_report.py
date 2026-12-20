#!/usr/bin/env python3
"""Paper-oriented figures, LaTeX tables and computed findings from the TIRE benchmark CSVs.

usage: tools/paper_report.py [results_dir=results] [out_dir=<results_dir>/paper]

Inputs (from `make bench-*` / `make report`): quality*.csv (raw, one row per seed), lb.csv, ingest.csv, latency.csv (optional).
Outputs in out_dir:
  fig_*.png / fig_*.pdf      figures (PDF is vector: use it in LaTeX)
  table_*.tex                booktabs tables, \\input{} them
  findings.md                numbers computed from the data (crossovers, win/tie/loss counts)
  captions.md                suggested captions + "how to read" sentences for every figure

Design rules used for every figure: say which direction is better, use plain-language policy names grouped by family
(colour = family), label lines/points directly, and compare policies with PAIRED per-seed ratios (every seed gives all
policies the same cluster and arrival stream), reported with 95% confidence intervals.
"""
import csv
import glob
import math
import os
import sys
from collections import OrderedDict, defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

plt.rcParams.update({"font.size": 10, "axes.titlesize": 11, "axes.labelsize": 10, "figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})

T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23}

# ---------------------------------------------------------------------------------------------------------------
# names, families, colours (Okabe-Ito colour-blind-safe palette)
# ---------------------------------------------------------------------------------------------------------------
LABEL = OrderedDict(
    [
        ("jsq-oracle", "Oracle (perfect global queue info)"),
        ("peak-ewma-p2c", "Linkerd-style peak-EWMA (per proxy)"),
        ("least-request-p2c", "Envoy-style least-request (per proxy)"),
        ("wrr-static", "Static weighted round robin"),
        ("hrw-static", "Static-weight rendezvous hash"),
        ("round-robin", "Round robin"),
        ("random", "Random"),
        ("tire-p2c", "TIRE: power of two choices"),
        ("tire-sp2c", "TIRE: sticky power of two choices"),
        ("tire-wrr", "TIRE: weighted round robin"),
        ("tire-wrand", "TIRE: weighted random"),
        ("tire-wrdv", "TIRE: weighted rendezvous"),
        ("tire-greedy", "TIRE: always best score"),
        ("tire-rr", "TIRE: round robin on eligible"),
        ("tire-random", "TIRE: random on eligible"),
    ]
)
SHORT = {
    "jsq-oracle": "Oracle",
    "peak-ewma-p2c": "Peak-EWMA",
    "least-request-p2c": "Least-request",
    "wrr-static": "Static WRR",
    "hrw-static": "Static hash",
    "round-robin": "Round robin",
    "random": "Random",
    "tire-p2c": "TIRE P2C",
    "tire-sp2c": "TIRE sticky P2C",
    "tire-wrr": "TIRE WRR",
    "tire-wrand": "TIRE w.random",
    "tire-wrdv": "TIRE rendezvous",
    "tire-greedy": "TIRE greedy",
    "tire-rr": "TIRE RR",
    "tire-random": "TIRE random",
}
FAMILY = {
    "jsq-oracle": "Oracle (unrealisable bound)",
    "peak-ewma-p2c": "Local feedback (sidecar-style)",
    "least-request-p2c": "Local feedback (sidecar-style)",
    "wrr-static": "No feedback (static / blind)",
    "hrw-static": "No feedback (static / blind)",
    "round-robin": "No feedback (static / blind)",
    "random": "No feedback (static / blind)",
}
for _p in LABEL:
    FAMILY.setdefault(_p, "TIRE (telemetry-informed)")
COLOR = {
    "jsq-oracle": "#000000",
    "peak-ewma-p2c": "#D55E00",
    "least-request-p2c": "#E69F00",
    "wrr-static": "#7F7F7F",
    "hrw-static": "#A6A6A6",
    "round-robin": "#BDBDBD",
    "random": "#D9D9D9",
    "tire-p2c": "#0072B2",
    "tire-sp2c": "#56B4E9",
    "tire-wrr": "#009E73",
    "tire-wrand": "#66C2A5",
    "tire-wrdv": "#CC79A7",
    "tire-greedy": "#F0E442",
    "tire-rr": "#8DA0CB",
    "tire-random": "#B3CDE3",
}
MARKER = {"jsq-oracle": "*", "peak-ewma-p2c": "s", "least-request-p2c": "D", "wrr-static": "^", "tire-p2c": "o", "tire-sp2c": "v"}
HEADLINE = ["jsq-oracle", "peak-ewma-p2c", "least-request-p2c", "wrr-static", "tire-p2c", "tire-sp2c"]
BASELINES_FOR_COMPARISON = ["peak-ewma-p2c", "least-request-p2c", "wrr-static", "hrw-static", "round-robin", "random"]


# ---------------------------------------------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------------------------------------------
def tcrit(n):
    return T95.get(n - 1, 1.96)


def mean_ci(values):
    v = [x for x in values if x == x]
    n = len(v)
    if n == 0:
        return float("nan"), float("nan"), 0
    m = sum(v) / n
    if n < 2:
        return m, 0.0, n
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1))
    return m, tcrit(n) * sd / math.sqrt(n), n


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


class Data:
    def __init__(self, res):
        self.res = res
        self.raw = defaultdict(lambda: defaultdict(dict))  # case -> policy -> seed -> row
        self.cases = OrderedDict()
        for path in sorted(glob.glob(os.path.join(res, "quality*.csv"))):
            with open(path, newline="") as f:
                for r in csv.DictReader(f):
                    case = (r["scenario"], r["sweep"], r["sweep_value"], r["clients"])
                    self.cases.setdefault(case, None)
                    self.raw[case][r["policy"]][r["seed"]] = {k: fnum(v) for k, v in r.items() if k not in ("scenario", "sweep", "policy", "sweep_value", "seed", "clients", "nodes")}
        self.read_simple("lb.csv", "lb")
        self.read_simple("ingest.csv", "ingest")
        self.read_simple("latency.csv", "latency")

    def read_simple(self, name, attr):
        path = os.path.join(self.res, name)
        rows = []
        if os.path.exists(path):
            with open(path, newline="") as f:
                rows = list(csv.DictReader(f))
        setattr(self, attr, rows)

    def seeds(self, case, policy):
        return sorted(self.raw[case][policy])

    def stat(self, case, policy, metric):
        vals = [self.raw[case][policy][s][metric] for s in self.seeds(case, policy)]
        return mean_ci(vals)

    def ratio(self, case, a, b, metric):
        """paired per-seed ratio a/b: returns (ratio, lo, hi) from a t-interval on log ratios"""
        logs = []
        for s in self.raw[case][a]:
            if s in self.raw[case][b]:
                x, y = self.raw[case][a][s][metric], self.raw[case][b][s][metric]
                if x > 0 and y > 0 and x == x and y == y:
                    logs.append(math.log(x / y))
        m, hw, n = mean_ci(logs)
        if n == 0:
            return float("nan"), float("nan"), float("nan")
        return math.exp(m), math.exp(m - hw), math.exp(m + hw)

    def has(self, case, policy):
        return policy in self.raw[case]


DEFAULTS = {"clients": "16", "report_ms": "50", "rho": "0.8"}


def case_label(case):
    sc, sweep, val, clients = case
    if sweep == "none":
        return {
            "steady": "Steady load (baseline setup)",
            "stale-telemetry": "Stale telemetry (250 ms reports)",
            "gray-failure": "Gray failure (10% of nodes 8x slower)",
            "crash": "Crash (5% of nodes die)",
        }.get(sc, sc)
    if sweep == "clients":
        return f"{int(float(val))} client proxies"
    if sweep == "report_ms":
        return f"Telemetry period {float(val):g} ms"
    if sweep == "rho":
        return f"Offered load {float(val):g}"
    return f"{sc} {val}"


def distinct_cases(data):
    """all conditions, without sweep points that duplicate a base scenario"""
    out = []
    for case in data.cases:
        sc, sweep, val, clients = case
        if sweep in DEFAULTS and float(val) == float(DEFAULTS[sweep]):
            continue
        if sweep == "report_ms" and float(val) == 250:
            continue  # same as the stale-telemetry scenario
        out.append(case)
    return out


def save(fig, out, name):
    fig.savefig(os.path.join(out, name + ".png"), dpi=170, bbox_inches="tight")
    fig.savefig(os.path.join(out, name + ".pdf"), bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------------------------------------------
# label placement helpers
# ---------------------------------------------------------------------------------------------------------------
def direct_labels(ax, series, fontsize=8.5):
    """series: list of (x_last, y_last, text, color). Labels go in the right margin, pushed apart so none overlap."""
    fig = ax.figure
    fig.canvas.draw()
    pts = []
    for x, y, text, color in series:
        _, ydisp = ax.transData.transform((x, y))
        pts.append([ydisp, x, y, text, color])
    pts.sort(key=lambda p: p[0])
    gap = fontsize * 1.9 * fig.dpi / 72.0 / 1.5
    for i in range(1, len(pts)):
        if pts[i][0] - pts[i - 1][0] < gap:
            pts[i][0] = pts[i - 1][0] + gap
    inv = ax.transAxes.inverted()
    for ydisp, x, y, text, color in pts:
        yfrac = inv.transform((0, ydisp))[1]
        ax.annotate(text, xy=(x, y), xycoords="data", xytext=(1.03, yfrac), textcoords="axes fraction", color=color, fontsize=fontsize, va="center", annotation_clip=False, arrowprops=dict(arrowstyle="-", color=color, lw=0.7, shrinkA=0, shrinkB=2))


def spread_labels(ax, xs, ys, texts, colors, fontsize=8.5):
    """Scatter labels with leader lines, positioned greedily so that no two labels overlap."""
    fig = ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    axbox = ax.get_window_extent(renderer)
    placed = []
    candidates = []
    for radius in (18, 34, 52, 72, 96):
        for ang in range(0, 360, 30):
            candidates.append((radius * math.cos(math.radians(ang)), radius * math.sin(math.radians(ang))))
    order = sorted(range(len(xs)), key=lambda i: (ys[i], xs[i]))
    for i in order:
        best = None
        for dx, dy in candidates:
            ann = ax.annotate(texts[i], xy=(xs[i], ys[i]), xytext=(dx, dy), textcoords="offset points", fontsize=fontsize, color=colors[i], ha="left" if dx >= 0 else "right", va="center", arrowprops=dict(arrowstyle="-", color=colors[i], lw=0.6, shrinkA=0, shrinkB=3))
            bb = ann.get_window_extent(renderer).expanded(1.04, 1.25)
            inside = axbox.x0 <= bb.x0 and bb.x1 <= axbox.x1 and axbox.y0 <= bb.y0 and bb.y1 <= axbox.y1
            clash = any(bb.overlaps(p) for p in placed)
            if inside and not clash:
                placed.append(bb)
                best = ann
                break
            ann.remove()
        if best is None:  # give up gracefully: put it at the first candidate
            ax.annotate(texts[i], xy=(xs[i], ys[i]), xytext=(18, 0), textcoords="offset points", fontsize=fontsize, color=colors[i])


def log_ticks(ax, axis, ticks, fmt="{:g}"):
    if axis == "y":
        ax.set_yscale("log")
        ax.set_yticks(ticks)
        ax.set_yticklabels([fmt.format(t) for t in ticks])
        ax.minorticks_off()
    else:
        ax.set_xscale("log")
        ax.set_xticks(ticks)
        ax.set_xticklabels([fmt.format(t) for t in ticks])
        ax.minorticks_off()


def nice_log_ticks(values):
    vals = [v for v in values if v == v and v > 0]
    lo, hi = min(vals), max(vals)
    cands = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000]
    return [c for c in cands if lo / 1.6 <= c <= hi * 1.6]


# ---------------------------------------------------------------------------------------------------------------
# figures
# ---------------------------------------------------------------------------------------------------------------
def fig_policy_key(out):
    fig, ax = plt.subplots(figsize=(9.5, 5.6))
    ax.axis("off")
    desc = {
        "jsq-oracle": "Join-shortest-queue with exact, instantaneous knowledge of every queue and which nodes are dead. Cannot be built; it is the best any policy could do.",
        "peak-ewma-p2c": "Linkerd's approach: each proxy picks 2 random nodes and takes the lower (latency EWMA x in-flight) measured on its OWN requests.",
        "least-request-p2c": "Envoy LEAST_REQUEST (2 choices): each proxy picks the node with fewer of ITS OWN in-flight requests.",
        "wrr-static": "nginx-style smooth weighted round robin using fixed capacity weights; never reacts to load or failures.",
        "hrw-static": "Rendezvous (highest-random-weight) hashing with fixed capacity weights: sticky per session, blind to load (Maglev / ring-hash class).",
        "round-robin": "Cycle through all nodes. No information.",
        "random": "Uniform random node. No information.",
        "tire-p2c": "Pick 2 random ELIGIBLE nodes and take the better TIRE score (scores come from fleet-wide telemetry).",
        "tire-sp2c": "As above, but keep the session's previous node while its score is within a margin of the best candidate (affinity).",
        "tire-wrr": "Smooth weighted round robin where each node's weight is its TIRE score.",
        "tire-wrand": "Random choice with probability proportional to TIRE score.",
        "tire-wrdv": "Weighted rendezvous hashing with weights = TIRE scores; stable per session key.",
        "tire-greedy": "Always the single best-scored node (herds when scores are stale).",
        "tire-rr": "Round robin over TIRE's eligible nodes only (uses liveness/circuit breaker, ignores scores).",
        "tire-random": "Uniform random over TIRE's eligible nodes only (uses liveness/circuit breaker, ignores scores).",
    }
    y = 0.98
    last = None
    for p, name in LABEL.items():
        if FAMILY[p] != last:
            y -= 0.025
            ax.text(0.0, y, FAMILY[p], fontsize=10.5, fontweight="bold", va="top")
            y -= 0.055
            last = FAMILY[p]
        ax.add_patch(plt.Rectangle((0.0, y - 0.022), 0.018, 0.03, color=COLOR[p], transform=ax.transAxes))
        ax.text(0.03, y, name, fontsize=9, fontweight="bold", va="center")
        ax.text(0.33, y, desc[p].replace("TIRE", "TIRE"), fontsize=8.2, va="center", wrap=True)
        y -= 0.052
    ax.set_title("Policy key (colour = family; the same colours are used in every figure)", loc="left")
    save(fig, out, "fig_policy_key")


def sweep_figure(data, out, name, sweep, xlabel, title, xticklabels=None, policies=HEADLINE, logx=False):
    cases = [c for c in data.cases if c[1] == sweep]
    if not cases:
        return
    cases.sort(key=lambda c: float(c[2]))
    xs = [float(c[2]) for c in cases]
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.6))
    for ax, metric, ylabel in zip(axes, ["mean_ms", "p99_ms"], ["Mean response time (ms) - lower is better", "99th-percentile response time (ms) - lower is better"]):
        allv = []
        endpoints = []
        for p in policies:
            if not all(data.has(c, p) for c in cases):
                continue
            ys = [data.stat(c, p, metric)[0] for c in cases]
            cis = [data.stat(c, p, metric)[1] for c in cases]
            allv += ys
            lw = 2.4 if p.startswith("tire") else 1.5
            ls = "-" if p.startswith("tire") or p == "jsq-oracle" else "--"
            ax.plot(xs, ys, color=COLOR[p], marker=MARKER.get(p, "o"), ms=5, lw=lw, ls=ls, label=SHORT[p])
            ax.fill_between(xs, [max(a - b, 1e-3) for a, b in zip(ys, cis)], [a + b for a, b in zip(ys, cis)], color=COLOR[p], alpha=0.13, lw=0)
            endpoints.append((xs[-1], ys[-1], SHORT[p], COLOR[p]))
        log_ticks(ax, "y", nice_log_ticks(allv))
        if logx:
            log_ticks(ax, "x", xs, "{:g}")
        else:
            ax.set_xticks(xs)
            ax.set_xticklabels(xticklabels or [f"{x:g}" for x in xs])
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.3, which="major")
        if metric == "p99_ms":
            direct_labels(ax, endpoints)
        ax.set_title("Mean" if metric == "mean_ms" else "Tail (p99)", loc="left")
    fig.suptitle(title, x=0.01, ha="left", fontsize=12)
    fig.text(0.01, -0.02, "Y axes are logarithmic (each gridline is roughly 2-2.5x the previous one). Lines = mean over seeds, shaded band = 95% CI. Solid = TIRE and oracle, dashed = baselines.", fontsize=8, color="#444444")
    fig.tight_layout(rect=(0, 0, 0.88, 0.95))
    save(fig, out, name)


def fig_bars_slowdown(data, out, name, cases, title, policies=None):
    policies = policies or list(LABEL)
    fig, axes = plt.subplots(1, len(cases), figsize=(7.4 * len(cases), 6.4), sharey=False)
    if len(cases) == 1:
        axes = [axes]
    oracle = "jsq-oracle"
    for ax, case in zip(axes, cases):
        vals = []
        for p in policies:
            if data.has(case, p):
                r = data.ratio(case, p, oracle, "mean_ms")
                vals.append((p, r))
        vals.sort(key=lambda t: t[1][0])
        names = [p for p, _ in vals]
        ax.barh(range(len(vals)), [r[0] for _, r in vals], color=[COLOR[p] for p in names], edgecolor="black", linewidth=0.4)
        for i, (p, r) in enumerate(vals):
            ax.plot([r[1], r[2]], [i, i], color="black", lw=1.2)
            fail = data.stat(case, p, "fail_pct")[0]
            note = f"{r[0]:.1f}x"
            if fail == fail and fail > 1.0:
                note += f"   ({fail:.0f}% of requests FAILED: fast rejects flatter this bar)"
            ax.text(r[2] * 1.1, i, note, va="center", fontsize=8, color="#B00020" if fail > 1.0 else "black")
        ax.set_yticks(range(len(vals)))
        ax.set_yticklabels([LABEL[p] for p in names], fontsize=8.5)
        ax.invert_yaxis()
        ax.axvline(1, color="black", lw=1)
        ax.set_xscale("log")
        ticks = nice_log_ticks([r[0] for _, r in vals] + [1])
        log_ticks(ax, "x", ticks, "{:g}x")
        ax.set_xlim(0.8, max(r[2] for _, r in vals) * 12)
        ax.set_xlabel("Mean response time as a multiple of the oracle (log scale, lower is better)")
        ax.set_title(case_label(case), loc="left", fontsize=10.5)
        ax.grid(axis="x", alpha=0.3)
    fig.suptitle(title, x=0.01, ha="left", fontsize=12)
    handles = [Patch(facecolor=c, edgecolor="black", label=f) for f, c in [("Oracle", "#000000"), ("Local feedback (sidecar-style)", "#D55E00"), ("No feedback (static / blind)", "#7F7F7F"), ("TIRE (telemetry-informed)", "#0072B2")]]
    fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.5, -0.03))
    fig.tight_layout(rect=(0, 0.05, 1, 0.95), w_pad=2.5)
    save(fig, out, name)


def fig_failure_modes(data, out):
    crash = ("crash", "none", "0", "16")
    gray = ("gray-failure", "none", "0", "16")
    if crash not in data.cases:
        return
    pols = [p for p in LABEL if p != "tire-greedy" and data.has(crash, p)]
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.6), sharey=True)
    order = sorted(pols, key=lambda p: data.stat(crash, p, "p99_ms")[0])
    panels = [
        (crash, "fail_pct", "Requests that failed (%) - lower is better", False),
        (crash, "recover_ms", "Time until failures fall below 1% (ms) - lower is better", False),
        (gray, "p99_ms", "p99 response time (ms), 10% of nodes 8x slower - lower is better", True),
    ]
    titles = ["Crash: failed requests", "Crash: time to stop sending to dead nodes", "Gray failure: tail latency"]
    for ax, (case, metric, xlabel, logx), title in zip(axes, panels, titles):
        for i, p in enumerate(order):
            m, ci, n = data.stat(case, p, metric)
            if metric == "recover_ms" and (m != m or n < len(data.seeds(case, p))):
                ax.barh(i, 1, color="white", edgecolor=COLOR[p], hatch="///")
                ax.text(10, i, "did not recover within the run", va="center", fontsize=7.5, color="#555555")
                continue
            ax.barh(i, m, xerr=ci, color=COLOR[p], edgecolor="black", linewidth=0.4, ecolor="black", capsize=2)
            ax.text(m + ci + (m * 0.04 if logx else 0.02 * ax.get_xlim()[1] + 0.02), i, f"{m:,.0f}" if m >= 100 else f"{m:.2f}".rstrip("0").rstrip("."), va="center", fontsize=8)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels([LABEL[p] for p in order], fontsize=8.5)
        ax.invert_yaxis()
        ax.set_xlabel(xlabel)
        ax.set_title(title, loc="left")
        ax.grid(axis="x", alpha=0.3)
        if logx:
            vals = [data.stat(case, p, metric)[0] for p in order]
            log_ticks(ax, "x", [20, 100, 500, 2000, 10000], "{:,}")
    fig.suptitle("How each policy behaves when nodes fail (omits 'TIRE: always best score': it fails 59% of requests in the crash scenario; see fig_strategies)", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    save(fig, out, "fig_failures")


def fig_forest(data, out, tire, name):
    cases = distinct_cases(data)
    rows = [(c, case_label(c)) for c in cases]
    comps = [b for b in ["peak-ewma-p2c", "least-request-p2c", "wrr-static"] if any(data.has(c, b) for c in cases)]
    fig, axes = plt.subplots(2, len(comps), figsize=(5.0 * len(comps) + 3.0, 0.36 * len(rows) * 2 + 2.4), sharey=True)
    for r_i, (metric, mname) in enumerate([("mean_ms", "mean"), ("p99_ms", "p99")]):
        for c_i, b in enumerate(comps):
            ax = axes[r_i][c_i]
            xmin, xmax = 1, 1
            for y, (case, lab) in enumerate(rows):
                if not (data.has(case, tire) and data.has(case, b)):
                    continue
                r, lo, hi = data.ratio(case, tire, b, metric)
                col = "#009E73" if hi < 1 else ("#D55E00" if lo > 1 else "#7F7F7F")
                ax.plot([lo, hi], [y, y], color=col, lw=2)
                ax.plot([r], [y], "o", color=col, ms=6)
                xmin, xmax = min(xmin, lo), max(xmax, hi)
            ax.axvline(1, color="black", lw=1)
            ax.axvspan(0.01, 1, color="#009E73", alpha=0.05)
            ax.axvspan(1, 100, color="#D55E00", alpha=0.05)
            ax.set_xscale("log")
            ticks = [t for t in [0.1, 0.25, 0.5, 1, 2, 4, 8, 16] if xmin / 1.5 <= t <= xmax * 1.5]
            log_ticks(ax, "x", ticks, "{:g}x")
            ax.set_xlim(xmin / 1.3, xmax * 1.3)
            ax.set_yticks(range(len(rows)))
            ax.set_yticklabels([lab for _, lab in rows], fontsize=8.5)
            if r_i == 0 and c_i == 0:
                ax.invert_yaxis()
            ax.grid(axis="x", alpha=0.3)
            ax.set_title(f"{SHORT[tire]} vs {SHORT[b]}: {mname}", loc="left", fontsize=10)
            ax.set_xlabel(f"{mname} response time ratio  (left of 1x = TIRE faster)")
    fig.suptitle(f"{LABEL[tire]}: paired per-seed comparison against each baseline in every condition\n(green = TIRE significantly better, red = significantly worse, grey = no clear difference; bars are 95% CIs)", x=0.01, ha="left", fontsize=11.5)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    save(fig, out, name)


def fig_heatmap(data, out):
    cases = distinct_cases(data)
    pols = [p for p in LABEL if p != "jsq-oracle" and all(data.has(c, p) for c in cases)]
    mat = []
    for p in pols:
        row = []
        for c in cases:
            row.append(data.ratio(c, p, "jsq-oracle", "mean_ms")[0])
        mat.append(row)
    geo = [math.exp(sum(math.log(x) for x in row) / len(row)) for row in mat]
    order = sorted(range(len(pols)), key=lambda i: geo[i])
    import numpy as np

    arr = np.array([mat[i] for i in order])
    fig, ax = plt.subplots(figsize=(0.62 * len(cases) + 5.0, 0.42 * len(pols) + 3.0))
    im = ax.imshow(np.log10(arr), cmap="RdYlGn_r", aspect="auto", vmin=0.3, vmax=2.7)
    for i in range(arr.shape[0]):
        for j in range(arr.shape[1]):
            v = arr[i, j]
            ax.text(j, i, f"{v:.0f}" if v >= 10 else f"{v:.1f}", ha="center", va="center", fontsize=7.5, color="black")
    ax.set_xticks(range(len(cases)))
    ax.set_xticklabels([case_label(c) for c in cases], rotation=55, ha="right", fontsize=8)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([f"{LABEL[pols[i]]}   [geo-mean {geo[i]:.1f}x]" for i in order], fontsize=8.5)
    ax.set_title("Mean response time as a multiple of the oracle, per condition (1x = perfect; greener = better)", loc="left", fontsize=11)
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.02)
    cb.set_ticks([math.log10(v) for v in (2, 5, 10, 30, 100, 300)])
    cb.set_ticklabels(["2x", "5x", "10x", "30x", "100x", "300x"])
    fig.tight_layout()
    save(fig, out, "fig_heatmap_regret")


def fig_strategies(data, out):
    case = ("steady", "none", "0", "16")
    if case not in data.cases:
        return
    tire = [p for p in LABEL if p.startswith("tire-")]
    lb = {}
    for r in data.lb:
        if r["eligible"] == "512" and r["batch"] == "64":
            lb["tire-" + r["strategy"]] = float(r["ns_per_ticket"])
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.4))
    ax = axes[0]
    xs, ys, labs, cols = [], [], [], []
    for p in tire:
        m, ci, _ = data.stat(case, p, "mean_ms")
        if p in lb:
            xs.append(lb[p])
            ys.append(m)
            labs.append(SHORT[p].replace("TIRE ", ""))
            cols.append(COLOR[p])
    ax.scatter(xs, ys, c=cols, s=70, edgecolor="black", zorder=3)
    ax.set_xscale("log")
    ax.set_yscale("log")
    log_ticks(ax, "x", nice_log_ticks(xs), "{:g}")
    log_ticks(ax, "y", nice_log_ticks(ys), "{:g}")
    ax.set_xlabel("Decision cost: ns per ticket, 512 eligible nodes, batch of 64 (log scale, lower is better)")
    ax.set_ylabel("Mean response time in the steady scenario, ms (log, lower is better)")
    ax.grid(alpha=0.3)
    ax.set_title("Quality versus cost of each TIRE selection strategy\n(bottom-left is best)", loc="left")
    spread_labels(ax, xs, ys, labs, ["black"] * len(xs))

    ax = axes[1]
    pairs = []
    for p in tire:
        for case2, key in [(("steady", "none", "0", "16"), "steady"), (("gray-failure", "none", "0", "16"), "gray"), (("crash", "none", "0", "16"), "crash")]:
            pass
    order = sorted(tire, key=lambda p: data.stat(case, p, "p99_ms")[0])
    h = 0.27
    for k, (c2, lab, col) in enumerate([(("steady", "none", "0", "16"), "steady", "#0072B2"), (("gray-failure", "none", "0", "16"), "gray failure", "#E69F00"), (("crash", "none", "0", "16"), "crash", "#CC3311")]):
        vals = [data.ratio(c2, p, "jsq-oracle", "p99_ms")[0] for p in order]
        ax.barh([i + (k - 1) * h for i in range(len(order))], vals, height=h, color=col, label=lab, edgecolor="black", linewidth=0.3)
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([LABEL[p] for p in order], fontsize=8.5)
    ax.invert_yaxis()
    ax.set_xscale("log")
    log_ticks(ax, "x", [1, 2, 5, 10, 20, 50, 100, 200, 500], "{:g}x")
    ax.axvline(1, color="black", lw=1)
    ax.set_xlabel("p99 response time as a multiple of the oracle (log scale, lower is better)")
    ax.set_title("Tail latency of each strategy in three scenarios", loc="left")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    save(fig, out, "fig_strategies")


def fig_affinity(data, out):
    case = ("steady", "none", "0", "16")
    if case not in data.cases:
        return
    pols = ["jsq-oracle", "peak-ewma-p2c", "least-request-p2c", "wrr-static", "hrw-static", "tire-p2c", "tire-sp2c", "tire-wrdv", "tire-wrand", "tire-wrr"]
    pols = [p for p in pols if data.has(case, p)]
    xs = [data.stat(case, p, "switch_pct")[0] for p in pols]
    ys = [data.stat(case, p, "mean_ms")[0] for p in pols]
    fig, ax = plt.subplots(figsize=(8.6, 5.6))
    ax.scatter(xs, ys, c=[COLOR[p] for p in pols], s=80, edgecolor="black", zorder=3)
    ax.set_yscale("log")
    log_ticks(ax, "y", nice_log_ticks(ys))
    ax.set_xlim(-6, 106)
    ax.set_xlabel("Session affinity lost: % of requests sent to a different node than the session's previous request  (0% = perfectly sticky)")
    ax.set_ylabel("Mean response time, ms (log scale, lower is better)")
    ax.grid(alpha=0.3)
    ax.set_title("Affinity versus latency, steady scenario\n(bottom-left is best: sticky AND fast)", loc="left")
    spread_labels(ax, xs, ys, [SHORT[p] for p in pols], [COLOR[p] if p not in ("tire-sp2c", "hrw-static") else "black" for p in pols])
    fig.text(0.01, -0.02, f"Shown: the policies that can offer affinity or are the main comparison points. Others (random, round robin, greedy...) omitted for readability.", fontsize=8, color="#444444")
    save(fig, out, "fig_affinity")


def fig_lb_cost(data, out):
    if not data.lb:
        return
    rows = [r for r in data.lb if r["eligible"] == "512"]
    strategies = list(OrderedDict.fromkeys(r["strategy"] for r in rows))
    names = {"sp2c": "Sticky P2C", "p2c": "P2C", "greedy": "Always best", "random": "Random", "rr": "Round robin", "wrr": "Weighted RR", "wrand": "Weighted random", "wrdv": "Weighted rendezvous"}
    fig, ax = plt.subplots(figsize=(9.6, 4.8))
    w = 0.38
    for j, (batch, col) in enumerate([("1", "#9ecae1"), ("64", "#08519c")]):
        vals = [next(float(r["ns_per_ticket"]) for r in rows if r["strategy"] == s and r["batch"] == batch) for s in strategies]
        bars = ax.bar([i + (j - 0.5) * w for i in range(len(strategies))], vals, w, color=col, label=f"{'one request per call' if batch == '1' else '64 requests per call'}")
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v * 1.08, f"{v:.0f}", ha="center", fontsize=7.5)
    ax.set_yscale("log")
    log_ticks(ax, "y", [5, 10, 20, 50, 100, 200, 500, 1000, 2000], "{:g}")
    ax.set_xticks(range(len(strategies)))
    ax.set_xticklabels([names.get(s, s) for s in strategies], rotation=20, ha="right")
    ax.set_ylabel("Nanoseconds per routing decision (log scale, lower is better)")
    ax.set_title("Cost of the load balancing API on one core (512 eligible nodes)", loc="left")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=0.3)
    fig.text(0.01, -0.03, "For scale: 1000 ns = 1 microsecond. A request that takes 5 ms to serve is 5,000,000 ns, so even the slowest strategy adds well under 0.1% to it.", fontsize=8, color="#444444")
    save(fig, out, "fig_lb_cost")


def fig_ingest(data, out):
    if not data.ingest:
        return
    names = {"original": "Original\n(2 atomic adds)", "aosoa-cas": "Compare-and-swap\n(old layout)", "new-aos-cas": "TIRE\n(CAS + 1 line/node)"}
    rows = data.ingest
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    ax = axes[0]
    vals = [float(r["writes_mps"]) for r in rows]
    bars = ax.bar([names.get(r["variant"], r["variant"]) for r in rows], vals, color=["#999999", "#56B4E9", "#0072B2"][: len(rows)])
    base = vals[0]
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + max(vals) * 0.02, f"{v:.1f} M/s\n({v / base:.1f}x)", ha="center", fontsize=8.5)
    ax.set_ylim(0, max(vals) * 1.25)
    ax.set_ylabel("Telemetry writes per second, millions (higher is better)")
    ax.set_title(f"Write throughput, {rows[0]['writers']} writer threads on {rows[0]['hot_nodes']} nodes", loc="left")
    ax = axes[1]
    torn = [int(float(r["torn_reads"])) for r in rows]
    bars = ax.bar([names.get(r["variant"], r["variant"]) for r in rows], torn, color=["#CC3311", "#56B4E9", "#0072B2"][: len(rows)])
    for b, v in zip(bars, torn):
        ax.text(b.get_x() + b.get_width() / 2, v + max(torn + [1]) * 0.02, f"{v:,}", ha="center", fontsize=9)
    ax.set_ylim(0, max(torn + [1]) * 1.2)
    ax.set_ylabel("Corrupted (torn) node reads observed during the run (lower is better)")
    ax.set_title("Correctness: torn reads seen by the scorer", loc="left")
    fig.tight_layout()
    save(fig, out, "fig_ingest")


def fig_latency(data, out):
    if not data.latency:
        return
    fig, ax = plt.subplots(figsize=(7, 4.4))
    for mode, col in [("sleep-100us", "#E69F00"), ("busy-poll", "#0072B2")]:
        for event, ls in [("trip", "-"), ("recover", "--")]:
            v = sorted(fnum(r["latency_us"]) for r in data.latency if r["mode"] == mode and r["event"] == event)
            if v:
                ax.plot(v, [(i + 1) / len(v) for i in range(len(v))], color=col, ls=ls, label=f"{'busy-poll' if mode == 'busy-poll' else 'fixed 100 us sleep'}, node {'fails' if event == 'trip' else 'recovers'}")
    ax.set_xscale("log")
    ax.set_xlabel("Time from telemetry write to the new score being published (microseconds, log scale)")
    ax.set_ylabel("Fraction of samples at or below")
    ax.grid(alpha=0.3)
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Backend reaction latency (further left = faster)", loc="left")
    save(fig, out, "fig_backend_latency")


# ---------------------------------------------------------------------------------------------------------------
# tables and findings
# ---------------------------------------------------------------------------------------------------------------
def tex(s):
    return s.replace("_", r"\_").replace("%", r"\%").replace("&", r"\&").replace("#", r"\#")


def write_tables(data, out):
    def scenario_table(case, fname, caption, cols):
        pols = sorted([p for p in LABEL if data.has(case, p)], key=lambda p: data.stat(case, p, "mean_ms")[0])
        lines = [r"\begin{table}[t]", r"\centering", r"\small", f"\\caption{{{caption}}}", r"\begin{tabular}{l" + "r" * len(cols) + "}", r"\toprule", "Policy & " + " & ".join(c[1] for c in cols) + r" \\", r"\midrule"]
        last = None
        for p in pols:
            if FAMILY[p] != last and last is not None:
                lines.append(r"\midrule")
            last = FAMILY[p]
            cells = []
            for m, _, fmt in cols:
                v, ci, n = data.stat(case, p, m)
                cells.append("--" if v != v else (fmt.format(v, ci) if ci else fmt.format(v, 0)))
            lines.append(tex(LABEL[p]) + " & " + " & ".join(cells) + r" \\")
        lines += [r"\bottomrule", r"\end{tabular}", f"\\label{{tab:{fname}}}", r"\end{table}"]
        open(os.path.join(out, f"table_{fname}.tex"), "w").write("\n".join(lines) + "\n")

    cols = [("mean_ms", "Mean (ms)", "{:.1f} $\\pm${:.1f}"), ("p99_ms", "p99 (ms)", "{:.0f} $\\pm${:.0f}"), ("fail_pct", "Failed (\\%)", "{:.2f}"), ("switch_pct", "Moves (\\%)", "{:.0f}")]
    n_seeds = max((len(s) for case in data.raw.values() for s in case.values()), default=0)
    for case, fname, label in [(("steady", "none", "0", "16"), "steady", "Steady scenario"), (("gray-failure", "none", "0", "16"), "gray", "Gray failure scenario"), (("crash", "none", "0", "16"), "crash", "Crash scenario")]:
        if case in data.cases:
            c = cols + ([("recover_ms", "Recovery (ms)", "{:.0f}")] if fname == "crash" else [])
            scenario_table(case, fname, f"{label}: mean over {n_seeds} seeds $\\pm$ 95\\% CI. Moves = requests sent to a different node than the session's previous request.", c)
    if data.lb:
        lines = [r"\begin{table}[t]", r"\centering", r"\small", r"\caption{Cost of one routing decision (ns, single core). ``Eligible'' is the number of live nodes to choose from.}", r"\begin{tabular}{lrrrr}", r"\toprule", r"Strategy & 64 elig., 1/call & 64 elig., 64/call & 512 elig., 1/call & 512 elig., 64/call \\", r"\midrule"]
        for s in OrderedDict.fromkeys(r["strategy"] for r in data.lb):
            cells = []
            for e in ("64", "512"):
                for b in ("1", "64"):
                    cells.append(next(f"{float(r['ns_per_ticket']):.0f}" for r in data.lb if r["strategy"] == s and r["eligible"] == e and r["batch"] == b))
            lines.append(tex(s) + " & " + " & ".join(cells) + r" \\")
        lines += [r"\bottomrule", r"\end{tabular}", r"\label{tab:lbcost}", r"\end{table}"]
        open(os.path.join(out, "table_lb.tex"), "w").write("\n".join(lines) + "\n")
    # pairwise win/tie/loss
    cases = distinct_cases(data)
    lines = [r"\begin{table}[t]", r"\centering", r"\small", f"\\caption{{Paired comparison of TIRE against each baseline over {len(cases)} conditions. W/T/L = TIRE significantly faster / no significant difference / significantly slower (95\\% CI of the per-seed latency ratio excludes 1).}}", r"\begin{tabular}{llcc}", r"\toprule", r"TIRE policy & Baseline & Mean latency (W/T/L) & p99 latency (W/T/L) \\", r"\midrule"]
    summary = {}
    for t in ("tire-p2c", "tire-sp2c"):
        for b in BASELINES_FOR_COMPARISON:
            res = {}
            for metric in ("mean_ms", "p99_ms"):
                w = tt = l = 0
                for c in cases:
                    if not (data.has(c, t) and data.has(c, b)):
                        continue
                    r, lo, hi = data.ratio(c, t, b, metric)
                    if hi < 1:
                        w += 1
                    elif lo > 1:
                        l += 1
                    else:
                        tt += 1
                res[metric] = (w, tt, l)
            summary[(t, b)] = res
            lines.append(f"{tex(SHORT[t])} & {tex(SHORT[b])} & {res['mean_ms'][0]}/{res['mean_ms'][1]}/{res['mean_ms'][2]} & {res['p99_ms'][0]}/{res['p99_ms'][1]}/{res['p99_ms'][2]} \\\\")
        lines.append(r"\midrule")
    lines[-1] = r"\bottomrule"
    lines += [r"\end{tabular}", r"\label{tab:pairwise}", r"\end{table}"]
    open(os.path.join(out, "table_pairwise.tex"), "w").write("\n".join(lines) + "\n")
    return summary


def write_findings(data, out, summary):
    L = ["# Findings computed from the data\n", "Every number below is computed by `tools/paper_report.py`; nothing is hand-entered.\n"]
    cases = distinct_cases(data)
    n_seeds = max((len(s) for case in data.raw.values() for s in case.values()), default=0)
    L.append(f"Seeds per condition: {n_seeds}. Conditions compared: {len(cases)}.\n")
    L.append("## Win / tie / loss, paired per-seed ratios, 95% CI\n")
    L.append("| TIRE policy | vs baseline | mean (W/T/L) | p99 (W/T/L) |\n|---|---|---|---|")
    for (t, b), res in summary.items():
        L.append(f"| {SHORT[t]} | {SHORT[b]} | {res['mean_ms'][0]}/{res['mean_ms'][1]}/{res['mean_ms'][2]} | {res['p99_ms'][0]}/{res['p99_ms'][1]}/{res['p99_ms'][2]} |")
    L.append("\n## Where TIRE P2C is significantly better / worse than each main baseline (mean latency)\n")
    for b in ["peak-ewma-p2c", "least-request-p2c", "wrr-static"]:
        win, loss = [], []
        for c in cases:
            if data.has(c, "tire-p2c") and data.has(c, b):
                r, lo, hi = data.ratio(c, "tire-p2c", b, "mean_ms")
                (win if hi < 1 else loss if lo > 1 else []).append((case_label(c), r))
        L.append(f"**vs {SHORT[b]}**")
        L.append("- better in: " + (", ".join(f"{n} ({r:.2f}x)" for n, r in win) or "none"))
        L.append("- worse in: " + (", ".join(f"{n} ({r:.2f}x)" for n, r in loss) or "none") + "\n")
    # crossovers
    L.append("## Crossover points\n")
    for sweep, name in [("clients", "client proxies"), ("report_ms", "telemetry period (ms)"), ("rho", "offered load")]:
        cs = sorted([c for c in data.cases if c[1] == sweep], key=lambda c: float(c[2]))
        for b in ["least-request-p2c", "peak-ewma-p2c"]:
            parts = []
            for c in cs:
                if data.has(c, "tire-p2c") and data.has(c, b):
                    r, lo, hi = data.ratio(c, "tire-p2c", b, "mean_ms")
                    tag = "TIRE better" if hi < 1 else ("TIRE worse" if lo > 1 else "tie")
                    parts.append(f"{float(c[2]):g}: {r:.2f}x ({tag})")
            L.append(f"- {name}, TIRE P2C / {SHORT[b]} mean-latency ratio: " + "; ".join(parts))
    L.append("")
    # headroom
    L.append("## Distance from the oracle (mean latency multiple), geometric mean over all conditions\n")
    rows = []
    for p in LABEL:
        vals = [data.ratio(c, p, "jsq-oracle", "mean_ms")[0] for c in cases if data.has(c, p)]
        vals = [v for v in vals if v == v]
        if vals and p != "jsq-oracle":
            rows.append((math.exp(sum(math.log(v) for v in vals) / len(vals)), max(vals), p))
    for g, mx, p in sorted(rows):
        L.append(f"- {LABEL[p]}: geo-mean {g:.1f}x, worst case {mx:.1f}x")
    open(os.path.join(out, "findings.md"), "w").write("\n".join(L) + "\n")


CAPTIONS = """# Suggested captions and how to read each figure

**fig_policy_key**: Policies compared. Colour encodes family and is identical in every figure. *Read it first.*

**fig_sweep_clients** (headline): Response time as the number of independent client proxies grows (total traffic constant).
Per-proxy feedback policies get slower because each proxy sees a smaller share of traffic; TIRE's decisions use fleet-wide telemetry and stay flat.
*How to read: lower is better; both axes are on a log scale; find where the TIRE lines cross the orange lines.*

**fig_sweep_period**: Response time versus how often nodes report telemetry. Feedback-based and static policies do not use telemetry, so their lines are flat. TIRE degrades as the data it decides on gets older.
**fig_sweep_load**: Response time versus offered load (fraction of total fleet capacity).

**fig_steady_stale / fig_failure_scenarios**: Each bar is the mean response time as a multiple of the oracle (1x = best possible). Whiskers: 95% CI over seeds.
**fig_failures**: What happens when nodes fail: failed requests, how long until the router stops sending traffic to dead nodes, and tail latency under gray failure.
**fig_forest_tire-p2c / fig_forest_tire-sp2c**: One row per condition. Each dot is the ratio of TIRE's latency to the baseline's, paired per seed. Left of the 1x line = TIRE is faster. Green/red = the 95% CI excludes 1.
**fig_heatmap_regret**: The whole evaluation on one page: distance from the oracle for every policy in every condition.
**fig_strategies**: Which TIRE selection strategy is worth using: quality vs per-decision cost, and tail latency across three scenarios.
**fig_affinity**: The price of session affinity: fraction of requests that moved node versus latency.
**fig_lb_cost, fig_ingest, fig_backend_latency**: Component evaluations of the decision path, the ingest protocol and the backend reaction time.
"""


def main():
    res = sys.argv[1] if len(sys.argv) > 1 else "results"
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(res, "paper")
    os.makedirs(out, exist_ok=True)
    data = Data(res)
    if not data.cases:
        print(f"no quality*.csv found in {res}")
        return 1
    fig_policy_key(out)
    sweep_figure(data, out, "fig_sweep_clients", "clients", "Number of independent client proxies K (log scale; total traffic is constant)", "Does the number of client proxies change who wins?  (steady load, 50 ms telemetry)", logx=True)
    sweep_figure(data, out, "fig_sweep_period", "report_ms", "Telemetry reporting period (ms): further right = staler data (log scale)", "How much does telemetry staleness hurt?  (steady load, 16 proxies)", logx=True)
    sweep_figure(data, out, "fig_sweep_load", "rho", "Offered load as a fraction of total capacity", "How do policies behave as the cluster fills up?  (16 proxies, 50 ms telemetry)")
    steady = ("steady", "none", "0", "16")
    stale = ("stale-telemetry", "none", "0", "16")
    gray = ("gray-failure", "none", "0", "16")
    crash = ("crash", "none", "0", "16")
    present = lambda cs: [c for c in cs if c in data.cases]
    fig_bars_slowdown(data, out, "fig_steady_stale", present([steady, stale]), "Healthy cluster: how far is each policy from the best possible (oracle)?")
    fig_bars_slowdown(data, out, "fig_failure_scenarios", present([gray, crash]), "Under failures: how far is each policy from the best possible (oracle)?")
    fig_failure_modes(data, out)
    for t in ("tire-p2c", "tire-sp2c"):
        fig_forest(data, out, t, f"fig_forest_{t}")
    fig_heatmap(data, out)
    fig_strategies(data, out)
    fig_affinity(data, out)
    fig_lb_cost(data, out)
    fig_ingest(data, out)
    fig_latency(data, out)
    summary = write_tables(data, out)
    write_findings(data, out, summary)
    open(os.path.join(out, "captions.md"), "w").write(CAPTIONS)
    print(f"wrote {len(os.listdir(out))} files to {out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
