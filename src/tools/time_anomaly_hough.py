from __future__ import annotations

import argparse
import json
import re
import struct
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Literal

import numpy as np


# 11B science frame markers (same as quick-look notebooks)
TTE_HEAD = b"\x1c\x1c\x22\x88"
TTE_TAIL = b"\xcc\x11\x88\x22"
SPEC_HEAD = b"\x3f\x3f\x44\xcc"
SPEC_TAIL = b"\x33\xff\xcc\x44"
SCI_PACKET_LEN = 528


@dataclass
class TimingPoint:
    pps_for_utc: int
    timestamp_for_pps: int
    utc: int
    source: Literal["tte", "spec"]


@dataclass
class WindowDetectionResult:
    start_index: int
    end_index: int
    line_k: float
    line_b: float
    residual_scale: float
    threshold: float
    anomaly_local_indices: list[int]
    method: str
    status: Literal["ok", "skip"]
    reason: str = ""


@dataclass
class DetectionSummary:
    total_points: int
    total_windows: int
    processed_windows: int
    total_anomalies: int
    anomaly_global_indices: list[int]
    anomaly_pps_for_utc: list[int]
    anomaly_timestamps: list[int]
    windows: list[WindowDetectionResult]


def _scan_packets(data: bytes, head: bytes, tail: bytes) -> list[bytes]:
    """Extract fixed-length science packets by head/tail markers."""
    starts = [m.start() for m in re.finditer(re.escape(head), data)]
    packets: list[bytes] = []
    for start in starts:
        if start + SCI_PACKET_LEN > len(data):
            continue
        pkt = data[start : start + SCI_PACKET_LEN]
        if pkt[524:528] == tail:
            packets.append(pkt)
    return packets


def scan_sci_file(sci_file: str | Path) -> tuple[list[bytes], list[bytes]]:
    """Read one SCI raw file and return (tte_packets, spec_packets)."""
    raw = Path(sci_file).read_bytes()
    tte_packets = _scan_packets(raw, TTE_HEAD, TTE_TAIL)
    spec_packets = _scan_packets(raw, SPEC_HEAD, SPEC_TAIL)
    return tte_packets, spec_packets


def parse_sci_timing(packet: bytes, source: Literal["tte", "spec"]) -> TimingPoint:
    """Parse timing fields used by hough anomaly detection."""
    utc = struct.unpack(">I", packet[4:8])[0]
    pps_for_utc = struct.unpack(">I", packet[8:12])[0]
    timestamp_for_pps = struct.unpack(">Q", packet[12:20])[0]
    return TimingPoint(
        pps_for_utc=pps_for_utc,
        timestamp_for_pps=timestamp_for_pps,
        utc=utc,
        source=source,
    )


def _to_unique_sorted(points: Iterable[TimingPoint]) -> list[TimingPoint]:
    """Keep first point for each pps_for_utc and sort by pps_for_utc."""
    by_pps: dict[int, TimingPoint] = {}
    for p in points:
        if p.pps_for_utc not in by_pps:
            by_pps[p.pps_for_utc] = p
    return [by_pps[k] for k in sorted(by_pps.keys())]


def build_merged_timing_series(
    tte_packets: Iterable[bytes],
    spec_packets: Iterable[bytes],
) -> list[TimingPoint]:
    """
    Build one monotonic timing series from TTE/SPEC packets.

    - Deduplicate by `pps_for_utc` inside each source.
    - Merge and sort globally by `pps_for_utc`.
    - Deduplicate again by `pps_for_utc` across sources (keep first after sort).
    """
    tte_points = [parse_sci_timing(pkt, "tte") for pkt in tte_packets]
    spec_points = [parse_sci_timing(pkt, "spec") for pkt in spec_packets]

    unique_tte = _to_unique_sorted(tte_points)
    unique_spec = _to_unique_sorted(spec_points)

    merged = sorted(unique_tte + unique_spec, key=lambda p: p.pps_for_utc)
    return _to_unique_sorted(merged)


def _pairwise_kb(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pairwise line parameters from point pairs, with stability guards."""
    # n <= ~520 in typical usage, O(n^2) is acceptable.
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


def _robust_scale(v: np.ndarray, eps: float = 1e-12) -> float:
    """Median absolute deviation based scale, with std fallback."""
    if v.size == 0:
        return eps
    med = np.median(v)
    mad = np.median(np.abs(v - med))
    # 1.4826 converts MAD to sigma-equivalent for normal distribution
    scale = 1.4826 * mad
    if not np.isfinite(scale) or scale < eps:
        scale = float(np.std(v))
    if not np.isfinite(scale) or scale < eps:
        scale = eps
    return scale


def _fit_line_hough_like(
    x: np.ndarray,
    y: np.ndarray,
    histogram_bins: int = 200,
    clip_ratio: float = 0.2,
) -> tuple[float, float, str]:
    """
    Fit dominant line using a robust hough-like approach.

    Returns:
        (k, b, method)
    """
    k_all, b_all = _pairwise_kb(x, y)

    # Fallback directly if pairwise samples are insufficient.
    if k_all.size < 8:
        k, b = np.polyfit(x, y, 1)
        return float(k), float(b), "polyfit_fallback"

    k_med = np.median(k_all)
    k_span = float(np.max(k_all) - np.min(k_all))
    if not np.isfinite(k_span) or k_span <= 0:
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
    if not np.isfinite(b_span) or b_span <= 0:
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

    h, k_edges, b_edges = np.histogram2d(k_norm, b_norm, bins=[histogram_bins, histogram_bins])

    if h.size == 0 or np.max(h) <= 0:
        return float(np.median(k_2)), float(np.median(b_2)), "median_fallback"

    peak_i, peak_j = np.unravel_index(np.argmax(h), h.shape)
    k_peak = k_edges[peak_i]
    b_peak = b_edges[peak_j]

    k_fit = k_min + k_peak * (k_max - k_min)
    b_fit = b_min + b_peak * (b_max - b_min)
    return float(k_fit), float(b_fit), "hough_hist2d"


def detect_time_anomalies_hough(
    pps_for_utc: Iterable[int],
    timestamp_for_pps: Iterable[int],
    *,
    window_size: int = 520,
    step: int = 500,
    sigma: float = 10.0,
    timestamp_scale: float = 1e8,
    min_points: int = 32,
    max_windows: int | None = None,
) -> DetectionSummary:
    """
    Detect timing anomalies by windowed hough-like linear fitting.

    Inputs are one merged monotonic sequence:
      - pps_for_utc[i]
      - timestamp_for_pps[i]

    Output is stable and integration-friendly (dataclass -> dict/json).
    """
    pps = np.asarray(list(pps_for_utc), dtype=np.float64)
    ts = np.asarray(list(timestamp_for_pps), dtype=np.float64)

    n = int(min(len(pps), len(ts)))
    if n == 0:
        return DetectionSummary(
            total_points=0,
            total_windows=0,
            processed_windows=0,
            total_anomalies=0,
            anomaly_global_indices=[],
            anomaly_pps_for_utc=[],
            anomaly_timestamps=[],
            windows=[],
        )

    pps = pps[:n]
    ts = ts[:n]

    starts = list(range(0, n, step))
    if max_windows is not None:
        starts = starts[: max(0, max_windows)]

    windows: list[WindowDetectionResult] = []
    anomaly_global_idx: set[int] = set()

    for w_idx, start in enumerate(starts):
        end = min(start + window_size, n)
        count = end - start

        if count < min_points:
            windows.append(
                WindowDetectionResult(
                    start_index=start,
                    end_index=end,
                    line_k=float("nan"),
                    line_b=float("nan"),
                    residual_scale=float("nan"),
                    threshold=float("nan"),
                    anomaly_local_indices=[],
                    method="skip",
                    status="skip",
                    reason=f"too_few_points:{count}",
                )
            )
            continue

        x = pps[start:end] - pps[start]
        y = (ts[start:end] - ts[start]) / float(timestamp_scale)

        if np.allclose(x, x[0]):
            windows.append(
                WindowDetectionResult(
                    start_index=start,
                    end_index=end,
                    line_k=float("nan"),
                    line_b=float("nan"),
                    residual_scale=float("nan"),
                    threshold=float("nan"),
                    anomaly_local_indices=[],
                    method="skip",
                    status="skip",
                    reason="x_constant",
                )
            )
            continue

        try:
            k_fit, b_fit, method = _fit_line_hough_like(x, y)
            residual = y - (k_fit * x + b_fit)
            scale = _robust_scale(residual)
            threshold = float(abs(sigma) * scale)
            local_idx = np.where(np.abs(residual) > threshold)[0].astype(int).tolist()

            for local in local_idx:
                anomaly_global_idx.add(start + local)

            windows.append(
                WindowDetectionResult(
                    start_index=start,
                    end_index=end,
                    line_k=float(k_fit),
                    line_b=float(b_fit),
                    residual_scale=float(scale),
                    threshold=threshold,
                    anomaly_local_indices=local_idx,
                    method=method,
                    status="ok",
                )
            )
        except Exception as exc:  # defensive: never crash pipeline caller
            windows.append(
                WindowDetectionResult(
                    start_index=start,
                    end_index=end,
                    line_k=float("nan"),
                    line_b=float("nan"),
                    residual_scale=float("nan"),
                    threshold=float("nan"),
                    anomaly_local_indices=[],
                    method="error",
                    status="skip",
                    reason=f"exception:{type(exc).__name__}",
                )
            )

    sorted_idx = sorted(anomaly_global_idx)
    anomaly_pps = [int(pps[i]) for i in sorted_idx]
    anomaly_ts = [int(ts[i]) for i in sorted_idx]

    return DetectionSummary(
        total_points=n,
        total_windows=len(starts),
        processed_windows=sum(1 for w in windows if w.status == "ok"),
        total_anomalies=len(sorted_idx),
        anomaly_global_indices=sorted_idx,
        anomaly_pps_for_utc=anomaly_pps,
        anomaly_timestamps=anomaly_ts,
        windows=windows,
    )


def detect_from_sci_file(
    sci_file: str | Path,
    *,
    window_size: int = 520,
    step: int = 500,
    sigma: float = 10.0,
    max_windows: int | None = None,
) -> DetectionSummary:
    """Convenience wrapper: raw SCI file -> merged series -> anomaly summary."""
    tte_packets, spec_packets = scan_sci_file(sci_file)
    series = build_merged_timing_series(tte_packets, spec_packets)

    return detect_time_anomalies_hough(
        [p.pps_for_utc for p in series],
        [p.timestamp_for_pps for p in series],
        window_size=window_size,
        step=step,
        sigma=sigma,
        max_windows=max_windows,
    )


def summary_to_dict(summary: DetectionSummary) -> dict:
    return {
        "total_points": summary.total_points,
        "total_windows": summary.total_windows,
        "processed_windows": summary.processed_windows,
        "total_anomalies": summary.total_anomalies,
        "anomaly_global_indices": summary.anomaly_global_indices,
        "anomaly_pps_for_utc": summary.anomaly_pps_for_utc,
        "anomaly_timestamps": summary.anomaly_timestamps,
        "windows": [asdict(w) for w in summary.windows],
    }


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Detect timing anomalies from GRID-11B SCI raw file via hough-like fitting."
    )
    p.add_argument("sci_file", help="Path to one *_sci_*.raw file")
    p.add_argument("--window-size", type=int, default=520)
    p.add_argument("--step", type=int, default=500)
    p.add_argument("--sigma", type=float, default=10.0)
    p.add_argument("--max-windows", type=int, default=None)
    p.add_argument(
        "--json-out",
        default="",
        help="If provided, write full summary JSON to this path.",
    )
    return p


def main() -> int:
    args = _build_arg_parser().parse_args()

    summary = detect_from_sci_file(
        args.sci_file,
        window_size=args.window_size,
        step=args.step,
        sigma=args.sigma,
        max_windows=args.max_windows,
    )

    print(f"total_points={summary.total_points}")
    print(f"total_windows={summary.total_windows}")
    print(f"processed_windows={summary.processed_windows}")
    print(f"total_anomalies={summary.total_anomalies}")

    if summary.total_anomalies > 0:
        preview = summary.anomaly_pps_for_utc[:20]
        print(f"anomaly_pps_preview={preview}")

    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary_to_dict(summary), indent=2), encoding="utf-8")
        print(f"json_written={out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
