"""Unified time reconstruction models for GRID pre-pipeline.

This module provides detector-specific time reconstruction backends behind
one shared interface so Stage-3 in ``pipeline_new.py`` can stay stable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


DEFAULT_CRYSTAL_FREQ = 99_998_665.0


def _as_float_array(values: Any) -> np.ndarray:
    if values is None:
        return np.array([], dtype=np.float64)
    return np.asarray(values, dtype=np.float64)


def _pairwise_kb(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    dx = x[:, None] - x[None, :]
    dy = y[:, None] - y[None, :]
    valid = dx != 0
    if not np.any(valid):
        return np.array([], dtype=np.float64), np.array([], dtype=np.float64)

    k = np.divide(dy, dx, out=np.full_like(dy, np.nan, dtype=np.float64), where=valid)
    b = y[:, None] - k * x[:, None]

    k_flat = k[valid]
    b_flat = b[valid]
    finite = np.isfinite(k_flat) & np.isfinite(b_flat)
    return k_flat[finite], b_flat[finite]


def _fit_line_hough_like(
    x: np.ndarray,
    y: np.ndarray,
    histogram_bins: int = 200,
    clip_ratio: float = 0.2,
) -> tuple[float, float, str]:
    """Fit dominant line from anchor pairs with hough-like voting."""
    k_all, b_all = _pairwise_kb(x, y)
    if k_all.size < 8:
        k, b = np.polyfit(x, y, 1)
        return float(k), float(b), "polyfit_fallback"

    k_med = np.median(k_all)
    k_span = float(np.max(k_all) - np.min(k_all))
    if (not np.isfinite(k_span)) or k_span <= 0:
        k, b = np.polyfit(x, y, 1)
        return float(k), float(b), "polyfit_fallback"

    k_mask = (k_all > k_med - clip_ratio * k_span) & (k_all < k_med + clip_ratio * k_span)
    k_1 = k_all[k_mask]
    b_1 = b_all[k_mask]
    if k_1.size < 8:
        k, b = np.polyfit(x, y, 1)
        return float(k), float(b), "polyfit_fallback"

    b_med = np.median(b_1)
    b_span = float(np.max(b_1) - np.min(b_1))
    if (not np.isfinite(b_span)) or b_span <= 0:
        return float(np.median(k_1)), float(np.median(b_1)), "median_fallback"

    b_mask = (b_1 > b_med - clip_ratio * b_span) & (b_1 < b_med + clip_ratio * b_span)
    k_2 = k_1[b_mask]
    b_2 = b_1[b_mask]
    if k_2.size < 8:
        return float(np.median(k_1)), float(np.median(b_1)), "median_fallback"

    k_min, k_max = float(np.min(k_2)), float(np.max(k_2))
    b_min, b_max = float(np.min(b_2)), float(np.max(b_2))
    if (k_max - k_min) <= 1e-12 or (b_max - b_min) <= 1e-12:
        return float(np.median(k_2)), float(np.median(b_2)), "median_fallback"

    k_norm = (k_2 - k_min) / (k_max - k_min)
    b_norm = (b_2 - b_min) / (b_max - b_min)

    hist, k_edges, b_edges = np.histogram2d(k_norm, b_norm, bins=[histogram_bins, histogram_bins])
    if hist.size == 0 or np.max(hist) <= 0:
        return float(np.median(k_2)), float(np.median(b_2)), "median_fallback"

    peak_i, peak_j = np.unravel_index(np.argmax(hist), hist.shape)
    k_peak = k_edges[peak_i]
    b_peak = b_edges[peak_j]

    k_fit = k_min + k_peak * (k_max - k_min)
    b_fit = b_min + b_peak * (b_max - b_min)
    return float(k_fit), float(b_fit), "hough_hist2d"


def _estimate_freq_from_pairs(x: np.ndarray, y: np.ndarray, default_freq: float) -> tuple[float, str]:
    if x.size < 2:
        return float(default_freq), "default_freq"

    dx = np.diff(x)
    dy = np.diff(y)
    valid = (dx != 0) & np.isfinite(dx) & np.isfinite(dy)
    if not np.any(valid):
        return float(default_freq), "default_freq"

    ratio = dy[valid] / dx[valid]
    ratio = ratio[np.isfinite(ratio) & (ratio > 0)]
    if ratio.size == 0:
        return float(default_freq), "default_freq"

    return float(np.median(ratio)), "median_diff"


@dataclass
class TimeModelResult:
    utc_accurate: np.ndarray
    model_name: str
    diagnostics: dict[str, Any]


class BaseTimeModel:
    def reconstruct(self, row: dict[str, Any]) -> TimeModelResult:
        raise NotImplementedError


class CrystalFrequencyTimeModel(BaseTimeModel):
    """Classic UTC reconstruction: UTC + offset / fixed crystal frequency."""

    def __init__(self, crystal_freq: float = DEFAULT_CRYSTAL_FREQ):
        self.crystal_freq = float(crystal_freq)

    def reconstruct(self, row: dict[str, Any]) -> TimeModelResult:
        utcs = _as_float_array(row.get("utcs"))
        offsets = _as_float_array(row.get("timestamp_offsets"))
        n = min(len(utcs), len(offsets))
        if n == 0:
            return TimeModelResult(
                utc_accurate=np.array([], dtype=np.float64),
                model_name="crystal_11b",
                diagnostics={"used_freq_hz": self.crystal_freq, "points": 0},
            )

        utc_accurate = utcs[:n] + offsets[:n] / self.crystal_freq
        return TimeModelResult(
            utc_accurate=utc_accurate,
            model_name="crystal_11b",
            diagnostics={"used_freq_hz": self.crystal_freq, "points": int(n)},
        )


class HoughTimeModel14B(BaseTimeModel):
    """14B model: estimate timestamp<->PPS mapping, then reconstruct event UTC."""

    def __init__(
        self,
        fallback_freq: float = DEFAULT_CRYSTAL_FREQ,
        min_anchor_points: int = 32,
    ):
        self.fallback_freq = float(fallback_freq)
        self.min_anchor_points = int(min_anchor_points)

    def reconstruct(self, row: dict[str, Any]) -> TimeModelResult:
        utcs = _as_float_array(row.get("utcs"))
        ts_ref = _as_float_array(row.get("timestamp_refs"))
        ts_off = _as_float_array(row.get("timestamp_offsets"))
        pps_counts = _as_float_array(row.get("pps_counts"))
        ts_packet = _as_float_array(row.get("timestamp_packets"))

        n = int(min(len(utcs), len(ts_ref), len(ts_off)))
        if n == 0:
            return TimeModelResult(
                utc_accurate=np.array([], dtype=np.float64),
                model_name="hough_14b",
                diagnostics={"used_freq_hz": self.fallback_freq, "points": 0},
            )

        utcs = utcs[:n]
        ts_ref = ts_ref[:n]
        ts_off = ts_off[:n]

        if len(pps_counts) >= n:
            anchor_x = pps_counts[:n]
            anchor_name = "pps_count"
        else:
            anchor_x = utcs
            anchor_name = "utc"

        valid = np.isfinite(anchor_x) & np.isfinite(ts_ref)
        x = anchor_x[valid]
        y = ts_ref[valid]

        fit_method = "default_freq"
        fit_k = float(self.fallback_freq)
        fit_b = 0.0
        if x.size >= self.min_anchor_points and not np.allclose(x, x[0]):
            try:
                fit_k, fit_b, fit_method = _fit_line_hough_like(x, y)
                if (not np.isfinite(fit_k)) or fit_k <= 0:
                    fit_k, fit_method = _estimate_freq_from_pairs(x, y, self.fallback_freq)
                    fit_b = 0.0
            except Exception:
                fit_k, fit_method = _estimate_freq_from_pairs(x, y, self.fallback_freq)
                fit_b = 0.0
        else:
            fit_k, fit_method = _estimate_freq_from_pairs(x, y, self.fallback_freq)
            fit_b = 0.0

        # Prefer packet-time semantics for 14B when TIMESTAMP_PACKET exists.
        if (
            len(ts_packet) >= n
            and np.any(np.isfinite(ts_packet[:n]))
            and np.isfinite(fit_k)
            and fit_k > 0
            and np.isfinite(fit_b)
        ):
            abs_ticks = ts_packet[:n] + ts_off
            utc_accurate = (abs_ticks - fit_b) / fit_k
            mapping = "(timestamp_packet + event_timestamp) -> utc_by_hough"
        else:
            utc_accurate = utcs + ts_off / fit_k
            mapping = "utc + event_timestamp / fitted_freq"

        return TimeModelResult(
            utc_accurate=utc_accurate,
            model_name="hough_14b",
            diagnostics={
                "anchor": anchor_name,
                "fit_method": fit_method,
                "fit_freq_hz": float(fit_k),
                "fit_intercept": float(fit_b),
                "mapping": mapping,
                "points": int(n),
            },
        )


def create_time_model(
    detector_type: str,
    *,
    default_crystal_freq: float = DEFAULT_CRYSTAL_FREQ,
) -> BaseTimeModel:
    detector_key = str(detector_type).upper()
    if detector_key == "14B":
        return HoughTimeModel14B(fallback_freq=default_crystal_freq)
    return CrystalFrequencyTimeModel(crystal_freq=default_crystal_freq)
