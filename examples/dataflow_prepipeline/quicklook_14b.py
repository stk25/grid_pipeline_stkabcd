#!/usr/bin/env python3
"""Quick visualization checks for GRID 14B pipeline outputs.

This script scans unpacked FITS files produced by ``pipeline_new.py`` and
creates a lightweight visual QA report focused on:
1. HK trends: temperature, bias voltage, leakage current vs time.
2. Hough-like timing diagnostics: anchor fit and outlier visualization.
3. Spectrum checks: long spectrum shape, rate trend, long/short consistency.

Usage:
    python quicklook_14b.py --output-root ./output --save-dir ./output/quicklook_14b
"""

from __future__ import annotations

import argparse
import glob
import os
from dataclasses import dataclass
from typing import Any

import numpy as np
from astropy.io import fits
from matplotlib import pyplot as plt


def _safe_mkdir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _fit_line_hough_like(
    x: np.ndarray,
    y: np.ndarray,
    histogram_bins: int = 200,
    clip_ratio: float = 0.2,
) -> tuple[float, float, str]:
    """Fit the dominant line in (x, y) using pairwise-voting + histogram peak."""
    if x.size < 8:
        k, b = np.polyfit(x, y, 1)
        return float(k), float(b), "polyfit_small_sample"

    dx = x[:, None] - x[None, :]
    dy = y[:, None] - y[None, :]
    valid = dx != 0
    if not np.any(valid):
        k, b = np.polyfit(x, y, 1)
        return float(k), float(b), "polyfit_dx0"

    k_all = np.divide(dy, dx, out=np.full_like(dy, np.nan, dtype=np.float64), where=valid)
    b_all = y[:, None] - k_all * x[:, None]

    k_flat = k_all[valid]
    b_flat = b_all[valid]
    finite = np.isfinite(k_flat) & np.isfinite(b_flat)
    k_flat = k_flat[finite]
    b_flat = b_flat[finite]

    if k_flat.size < 8:
        k, b = np.polyfit(x, y, 1)
        return float(k), float(b), "polyfit_fallback"

    k_med = float(np.median(k_flat))
    k_span = float(np.max(k_flat) - np.min(k_flat))
    if (not np.isfinite(k_span)) or k_span <= 0:
        return float(np.median(k_flat)), float(np.median(b_flat)), "median_k"

    k_mask = (k_flat > k_med - clip_ratio * k_span) & (k_flat < k_med + clip_ratio * k_span)
    k_1 = k_flat[k_mask]
    b_1 = b_flat[k_mask]
    if k_1.size < 8:
        return float(np.median(k_flat)), float(np.median(b_flat)), "median_clip"

    b_med = float(np.median(b_1))
    b_span = float(np.max(b_1) - np.min(b_1))
    if (not np.isfinite(b_span)) or b_span <= 0:
        return float(np.median(k_1)), float(np.median(b_1)), "median_b"

    b_mask = (b_1 > b_med - clip_ratio * b_span) & (b_1 < b_med + clip_ratio * b_span)
    k_2 = k_1[b_mask]
    b_2 = b_1[b_mask]
    if k_2.size < 8:
        return float(np.median(k_1)), float(np.median(b_1)), "median_clip_b"

    k_min, k_max = float(np.min(k_2)), float(np.max(k_2))
    b_min, b_max = float(np.min(b_2)), float(np.max(b_2))
    if (k_max - k_min) <= 1e-12 or (b_max - b_min) <= 1e-12:
        return float(np.median(k_2)), float(np.median(b_2)), "median_narrow"

    k_norm = (k_2 - k_min) / (k_max - k_min)
    b_norm = (b_2 - b_min) / (b_max - b_min)

    hist, k_edges, b_edges = np.histogram2d(
        k_norm,
        b_norm,
        bins=[histogram_bins, histogram_bins],
    )
    if hist.size == 0 or np.max(hist) <= 0:
        return float(np.median(k_2)), float(np.median(b_2)), "median_hist_empty"

    peak_i, peak_j = np.unravel_index(np.argmax(hist), hist.shape)
    k_fit = k_min + float(k_edges[peak_i]) * (k_max - k_min)
    b_fit = b_min + float(b_edges[peak_j]) * (b_max - b_min)
    return float(k_fit), float(b_fit), "hough_hist2d"


def _inlier_mask_by_mad(residual: np.ndarray, n_sigma: float = 3.5) -> np.ndarray:
    med = np.median(residual)
    mad = np.median(np.abs(residual - med))
    if mad <= 0 or (not np.isfinite(mad)):
        return np.ones_like(residual, dtype=bool)
    robust_sigma = 1.4826 * mad
    return np.abs(residual - med) <= n_sigma * robust_sigma


@dataclass
class HKData:
    utc: np.ndarray
    temp: dict[str, np.ndarray]
    vmon: dict[str, np.ndarray]
    imon: dict[str, np.ndarray]


@dataclass
class TimingData:
    utc: np.ndarray
    anchor: np.ndarray
    anchor_name: str
    timestamp_ref: np.ndarray


@dataclass
class SpectrumData:
    utc: np.ndarray
    channel: np.ndarray
    long_spectra: np.ndarray
    short_spectra: np.ndarray


def _read_unpacked_file(file_path: str) -> tuple[HKData | None, TimingData | None, SpectrumData | None]:
    hk_data: HKData | None = None
    timing_data: TimingData | None = None
    spec_data: SpectrumData | None = None

    with fits.open(file_path) as hdul:
        if "HOUSEKEEPING" in hdul:
            table = hdul["HOUSEKEEPING"].data
            utc = np.asarray(table["UTC"], dtype=np.float64)
            temp = {f"SIPM_TEMP{i}": np.asarray(table[f"SIPM_TEMP{i}"], dtype=np.float64) for i in range(4) if f"SIPM_TEMP{i}" in table.names}
            vmon = {f"VMON{i}": np.asarray(table[f"VMON{i}"], dtype=np.float64) for i in range(4) if f"VMON{i}" in table.names}
            imon = {f"IMON{i}": np.asarray(table[f"IMON{i}"], dtype=np.float64) for i in range(4) if f"IMON{i}" in table.names}
            hk_data = HKData(utc=utc, temp=temp, vmon=vmon, imon=imon)

        if "EVENTS" in hdul:
            table = hdul["EVENTS"].data
            utc = np.asarray(table["UTC"], dtype=np.float64)
            ts_ref = np.asarray(table["TIMESTAMP_REF"], dtype=np.float64)
            if "PPS_COUNT" in table.names:
                anchor = np.asarray(table["PPS_COUNT"], dtype=np.float64)
                anchor_name = "PPS_COUNT"
            else:
                anchor = utc
                anchor_name = "UTC"
            timing_data = TimingData(
                utc=utc,
                anchor=anchor,
                anchor_name=anchor_name,
                timestamp_ref=ts_ref,
            )

        if "SPECTRA" in hdul:
            table = hdul["SPECTRA"].data
            utc = np.asarray(table["UTC"], dtype=np.float64)
            channel = np.asarray(table["CHANNEL"], dtype=np.int16)
            long_spectra = np.asarray(table["LONG_SPECTRA"], dtype=np.float64)
            short_spectra = np.asarray(table["SHORT_SPECTRA"], dtype=np.float64)
            if short_spectra.ndim == 2 and short_spectra.shape[1] == 160:
                short_spectra = short_spectra.reshape(-1, 20, 8)
            spec_data = SpectrumData(
                utc=utc,
                channel=channel,
                long_spectra=long_spectra,
                short_spectra=short_spectra,
            )

    return hk_data, timing_data, spec_data


def _concat_or_empty(parts: list[np.ndarray], dtype: Any = np.float64) -> np.ndarray:
    if not parts:
        return np.array([], dtype=dtype)
    if len(parts) == 1:
        return np.asarray(parts[0], dtype=dtype)
    return np.concatenate([np.asarray(p, dtype=dtype) for p in parts])


def collect_data(unpacked_files: list[str]) -> tuple[HKData, TimingData, SpectrumData]:
    hk_utc, ev_utc, sp_utc = [], [], []
    hk_temp: dict[str, list[np.ndarray]] = {f"SIPM_TEMP{i}": [] for i in range(4)}
    hk_vmon: dict[str, list[np.ndarray]] = {f"VMON{i}": [] for i in range(4)}
    hk_imon: dict[str, list[np.ndarray]] = {f"IMON{i}": [] for i in range(4)}

    ev_anchor_parts, ev_ts_ref_parts = [], []
    anchor_name = "PPS_COUNT"

    sp_ch, sp_long, sp_short = [], [], []

    for file_path in unpacked_files:
        hk, timing, spec = _read_unpacked_file(file_path)

        if hk is not None and hk.utc.size > 0:
            hk_utc.append(hk.utc)
            for key in hk_temp:
                if key in hk.temp:
                    hk_temp[key].append(hk.temp[key])
            for key in hk_vmon:
                if key in hk.vmon:
                    hk_vmon[key].append(hk.vmon[key])
            for key in hk_imon:
                if key in hk.imon:
                    hk_imon[key].append(hk.imon[key])

        if timing is not None and timing.utc.size > 0:
            ev_utc.append(timing.utc)
            ev_anchor_parts.append(timing.anchor)
            ev_ts_ref_parts.append(timing.timestamp_ref)
            anchor_name = timing.anchor_name

        if spec is not None and spec.utc.size > 0:
            sp_utc.append(spec.utc)
            sp_ch.append(spec.channel)
            sp_long.append(spec.long_spectra)
            sp_short.append(spec.short_spectra)

    hk_data = HKData(
        utc=_concat_or_empty(hk_utc),
        temp={k: _concat_or_empty(v) for k, v in hk_temp.items()},
        vmon={k: _concat_or_empty(v) for k, v in hk_vmon.items()},
        imon={k: _concat_or_empty(v) for k, v in hk_imon.items()},
    )

    timing_data = TimingData(
        utc=_concat_or_empty(ev_utc),
        anchor=_concat_or_empty(ev_anchor_parts),
        anchor_name=anchor_name,
        timestamp_ref=_concat_or_empty(ev_ts_ref_parts),
    )

    spectrum_data = SpectrumData(
        utc=_concat_or_empty(sp_utc),
        channel=_concat_or_empty(sp_ch, dtype=np.int16),
        long_spectra=_concat_or_empty(sp_long),
        short_spectra=_concat_or_empty(sp_short),
    )

    return hk_data, timing_data, spectrum_data


def _plot_hk_trends(hk: HKData, save_dir: str) -> dict[str, Any]:
    stats: dict[str, Any] = {"has_data": bool(hk.utc.size > 0)}
    if hk.utc.size == 0:
        return stats

    order = np.argsort(hk.utc)
    t = hk.utc[order]
    t_hours = (t - t.min()) / 3600.0

    fig, axes = plt.subplots(3, 1, figsize=(14, 11), sharex=True)
    groups = [
        ("Temperature (degC)", hk.temp, lambda x: x * 0.01 - 273.15),
        ("Bias Voltage (mV)", hk.vmon, lambda x: x),
        ("Leakage Current (uA)", hk.imon, lambda x: x),
    ]

    for ax, (title, group, transform) in zip(axes, groups):
        for i in range(4):
            key = list(group.keys())[i]
            y = np.asarray(group[key])
            if y.size == 0:
                continue
            y = transform(y[order])
            ax.plot(t_hours, y, linewidth=1.0, alpha=0.8, label=key)
        ax.set_title(title)
        ax.grid(alpha=0.25)
        ax.legend(loc="best", fontsize=9)

    axes[-1].set_xlabel("Hours Since First HK Sample")
    fig.suptitle("14B HK Trends")
    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, "hk_trends.png"), dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(3, 1, figsize=(14, 11), sharex=True)
    for ax, (title, group, transform) in zip(axes, groups):
        for i in range(4):
            key = list(group.keys())[i]
            y = np.asarray(group[key])
            if y.size < 2:
                continue
            y = transform(y[order])
            dt = np.diff(t)
            dy = np.diff(y)
            valid = dt > 0
            if not np.any(valid):
                continue
            slope = dy[valid] / dt[valid]
            ax.plot(t_hours[1:][valid], slope, linewidth=1.0, alpha=0.8, label=f"d/dt {key}")
        ax.set_title(f"Derivative: {title}")
        ax.grid(alpha=0.25)
        ax.legend(loc="best", fontsize=9)

    axes[-1].set_xlabel("Hours Since First HK Sample")
    fig.suptitle("14B HK First-Difference Diagnostics")
    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, "hk_derivatives.png"), dpi=160)
    plt.close(fig)

    stats["hk_points"] = int(t.size)
    stats["utc_min"] = float(np.min(t))
    stats["utc_max"] = float(np.max(t))
    return stats


def _plot_timing_hough(timing: TimingData, save_dir: str) -> dict[str, Any]:
    stats: dict[str, Any] = {"has_data": bool(timing.utc.size > 0), "anchor": timing.anchor_name}
    if timing.utc.size < 8:
        return stats

    valid = (
        np.isfinite(timing.utc)
        & np.isfinite(timing.anchor)
        & np.isfinite(timing.timestamp_ref)
    )
    x = timing.anchor[valid]
    y = timing.timestamp_ref[valid]
    utc = timing.utc[valid]
    if x.size < 8 or np.allclose(x, x[0]):
        return stats

    k, b, fit_method = _fit_line_hough_like(x, y)
    y_hat = k * x + b
    residual = y - y_hat
    inlier = _inlier_mask_by_mad(residual, n_sigma=3.5)

    x_line = np.linspace(float(np.min(x)), float(np.max(x)), 200)
    y_line = k * x_line + b

    fig, ax = plt.subplots(1, 1, figsize=(12, 6))
    ax.scatter(x[inlier], y[inlier], s=4, alpha=0.35, label="inlier")
    ax.scatter(x[~inlier], y[~inlier], s=8, alpha=0.8, label="outlier", color="tab:red")
    ax.plot(x_line, y_line, color="black", linewidth=2, label="fit")
    ax.set_xlabel(timing.anchor_name)
    ax.set_ylabel("TIMESTAMP_REF")
    ax.set_title("14B Hough-like Timing Fit (Inlier vs Outlier)")
    ax.grid(alpha=0.25)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, "timing_hough_fit.png"), dpi=160)
    plt.close(fig)

    utc_hours = (utc - np.min(utc)) / 3600.0
    fig, axes = plt.subplots(2, 1, figsize=(12, 9), sharex=True)
    axes[0].scatter(utc_hours[inlier], residual[inlier], s=4, alpha=0.35, label="inlier")
    axes[0].scatter(utc_hours[~inlier], residual[~inlier], s=8, alpha=0.8, label="outlier", color="tab:red")
    axes[0].axhline(0.0, color="black", linewidth=1.0)
    axes[0].set_ylabel("Residual (ticks)")
    axes[0].set_title("Timing Residual vs Time")
    axes[0].grid(alpha=0.25)
    axes[0].legend(loc="best")

    axes[1].hist(residual, bins=120, alpha=0.8)
    axes[1].set_xlabel("Residual (ticks)")
    axes[1].set_ylabel("Count")
    axes[1].set_title("Residual Distribution")
    axes[1].grid(alpha=0.25)

    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, "timing_hough_residuals.png"), dpi=160)
    plt.close(fig)

    stats.update(
        {
            "fit_method": fit_method,
            "fit_slope": float(k),
            "fit_intercept": float(b),
            "n_points": int(x.size),
            "n_inlier": int(np.sum(inlier)),
            "n_outlier": int(np.sum(~inlier)),
            "outlier_ratio": float(np.mean(~inlier)),
            "residual_median": float(np.median(residual)),
            "residual_std": float(np.std(residual)),
        }
    )
    return stats


def _plot_spectrum_checks(spec: SpectrumData, save_dir: str) -> dict[str, Any]:
    stats: dict[str, Any] = {"has_data": bool(spec.utc.size > 0)}
    if spec.utc.size == 0:
        return stats

    channel = np.asarray(spec.channel, dtype=np.int16)
    utc = np.asarray(spec.utc, dtype=np.float64)
    long_spectra = np.asarray(spec.long_spectra, dtype=np.float64)
    short_spectra = np.asarray(spec.short_spectra, dtype=np.float64)

    if long_spectra.ndim == 1:
        long_spectra = long_spectra.reshape(-1, 82)
    if short_spectra.ndim == 2 and short_spectra.shape[1] == 160:
        short_spectra = short_spectra.reshape(-1, 20, 8)

    fig, axes = plt.subplots(1, 2, figsize=(16, 6))
    x = np.arange(long_spectra.shape[1])
    for ch in [0, 1, 2]:
        mask = channel == ch
        if not np.any(mask):
            continue
        summed = np.sum(long_spectra[mask], axis=0)
        axes[0].step(x, summed, where="mid", label=f"CH{ch}")
        axes[1].step(x, summed, where="mid", label=f"CH{ch}")

    axes[0].set_title("Long Spectrum (Linear)")
    axes[1].set_title("Long Spectrum (Log Y)")
    axes[1].set_yscale("log")
    for ax in axes:
        ax.set_xlabel("Long Spectrum Bin")
        ax.set_ylabel("Counts")
        ax.grid(alpha=0.25)
        ax.legend(loc="best")

    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, "spectrum_long_linear_log.png"), dpi=160)
    plt.close(fig)

    record_counts = np.sum(long_spectra, axis=1)
    u0 = np.min(utc)
    hour_bin = np.floor((utc - u0) / 3600.0).astype(np.int32)
    fig, ax = plt.subplots(1, 1, figsize=(14, 5))
    for ch in [0, 1, 2]:
        mask = channel == ch
        if not np.any(mask):
            continue
        hb = hour_bin[mask]
        rc = record_counts[mask]
        uniq = np.unique(hb)
        trend = np.array([np.sum(rc[hb == h]) for h in uniq], dtype=np.float64)
        ax.plot(uniq, trend, marker="o", linewidth=1.0, label=f"CH{ch}")

    ax.set_xlabel("Hour Bin Since First Spectrum Sample")
    ax.set_ylabel("Summed Long-Spectrum Counts")
    ax.set_title("Spectrum Rate Trend")
    ax.grid(alpha=0.25)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, "spectrum_rate_trend.png"), dpi=160)
    plt.close(fig)

    fig, ax = plt.subplots(1, 1, figsize=(9, 5))
    long_totals = []
    short_totals = []
    labels = []
    for ch in [0, 1, 2]:
        mask = channel == ch
        if not np.any(mask):
            continue
        long_total = float(np.sum(long_spectra[mask]))
        short_total = float(np.sum(short_spectra[mask]))
        long_totals.append(long_total)
        short_totals.append(short_total)
        labels.append(f"CH{ch}")

    x_pos = np.arange(len(labels))
    width = 0.36
    ax.bar(x_pos - width / 2, long_totals, width, label="LONG total")
    ax.bar(x_pos + width / 2, short_totals, width, label="SHORT total")
    ax.set_xticks(x_pos)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Counts")
    ax.set_title("Long vs Short Spectrum Totals")
    ax.grid(alpha=0.25, axis="y")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(os.path.join(save_dir, "spectrum_long_short_totals.png"), dpi=160)
    plt.close(fig)

    stats.update(
        {
            "n_rows": int(len(utc)),
            "utc_min": float(np.min(utc)),
            "utc_max": float(np.max(utc)),
        }
    )
    return stats


def _write_report(save_dir: str, stats: dict[str, Any]) -> None:
    report_txt = os.path.join(save_dir, "summary.txt")
    with open(report_txt, "w", encoding="utf-8") as f:
        f.write("GRID 14B Quicklook Summary\n")
        f.write("=" * 40 + "\n")
        for k, v in stats.items():
            f.write(f"{k}: {v}\n")

    report_html = os.path.join(save_dir, "report.html")
    with open(report_html, "w", encoding="utf-8") as f:
        f.write("""<!doctype html>
<html>
<head>
  <meta charset=\"utf-8\" />
  <title>GRID 14B Quicklook</title>
  <style>
    body { font-family: Segoe UI, Arial, sans-serif; max-width: 1200px; margin: 20px auto; }
    h1, h2 { margin: 0.6em 0 0.3em; }
    .img { margin: 14px 0; }
    img { width: 100%; border: 1px solid #ddd; }
    pre { background: #f6f6f6; padding: 12px; }
  </style>
</head>
<body>
  <h1>GRID 14B Quicklook Report</h1>
  <pre>""")
        for k, v in stats.items():
            f.write(f"{k}: {v}\n")
        f.write("""</pre>
  <h2>HK Trends</h2>
  <div class=\"img\"><img src=\"hk_trends.png\" alt=\"hk trends\"></div>
  <div class=\"img\"><img src=\"hk_derivatives.png\" alt=\"hk derivatives\"></div>
  <h2>Timing / Hough Diagnostics</h2>
  <div class=\"img\"><img src=\"timing_hough_fit.png\" alt=\"timing fit\"></div>
  <div class=\"img\"><img src=\"timing_hough_residuals.png\" alt=\"timing residuals\"></div>
  <h2>Spectrum Checks</h2>
  <div class=\"img\"><img src=\"spectrum_long_linear_log.png\" alt=\"spectrum long\"></div>
  <div class=\"img\"><img src=\"spectrum_rate_trend.png\" alt=\"spectrum trend\"></div>
  <div class=\"img\"><img src=\"spectrum_long_short_totals.png\" alt=\"spectrum long short\"></div>
</body>
</html>
""")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="GRID 14B quicklook visualization")
    parser.add_argument(
        "--output-root",
        type=str,
        default="./output",
        help="Pipeline output root containing unpacked_data/",
    )
    parser.add_argument(
        "--unpacked-pattern",
        type=str,
        default=None,
        help="Optional glob for unpacked FITS; defaults to <output-root>/unpacked_data/*14B*unp*.fits",
    )
    parser.add_argument(
        "--save-dir",
        type=str,
        default=None,
        help="Directory to save figures; defaults to <output-root>/quicklook_14b",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=0,
        help="Limit number of unpacked files (0 means all)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    output_root = os.path.abspath(args.output_root)
    save_dir = os.path.abspath(args.save_dir or os.path.join(output_root, "quicklook_14b"))
    _safe_mkdir(save_dir)

    if args.unpacked_pattern:
        pattern = args.unpacked_pattern
    else:
        pattern = os.path.join(output_root, "unpacked_data", "*14B*unp*.fits")

    files = sorted(glob.glob(pattern))
    if not files:
        fallback = os.path.join(output_root, "unpacked_data", "*_unp_*.fits")
        files = sorted(glob.glob(fallback))

    if args.max_files > 0:
        files = files[: args.max_files]

    if not files:
        print("No unpacked FITS files found.")
        print(f"Tried pattern: {pattern}")
        return 1

    print(f"Found {len(files)} unpacked files")
    hk, timing, spec = collect_data(files)

    stats: dict[str, Any] = {
        "input_files": len(files),
        "save_dir": save_dir,
    }
    stats.update({f"hk_{k}": v for k, v in _plot_hk_trends(hk, save_dir).items()})
    stats.update({f"timing_{k}": v for k, v in _plot_timing_hough(timing, save_dir).items()})
    stats.update({f"spec_{k}": v for k, v in _plot_spectrum_checks(spec, save_dir).items()})

    _write_report(save_dir, stats)

    print("Saved quicklook outputs:")
    print(f"  {save_dir}")
    print("Key files:")
    print("  report.html")
    print("  summary.txt")
    print("  hk_trends.png, hk_derivatives.png")
    print("  timing_hough_fit.png, timing_hough_residuals.png")
    print("  spectrum_long_linear_log.png, spectrum_rate_trend.png, spectrum_long_short_totals.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
