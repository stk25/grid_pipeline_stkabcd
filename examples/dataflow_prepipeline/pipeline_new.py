#!/usr/bin/env python3
"""
GRID Pre-Pipeline Re-implemented with Pattern APIs
====================================================

This module re-implements the GRID pre-pipeline from ``pipeline.py`` using
the pattern APIs defined in ``pattern_api.py``.  Each pipeline node expresses
its computation declaratively through ``ElementWise``, ``Aggregate``,
``GroupBy``, ``Classifier``, ``BulkIO``, and other pattern API classes, rather
than hand-coding NumPy operations and FITS I/O in each node function.

The pipeline structure (4 stages, bridge nodes, sequential dataflow) is
identical to the original; only the *internal implementation* of each node is
replaced by pattern-API calls.

Usage:
    python pipeline_new.py --input <path_pattern> --output <output_dir>

Example:
    python pipeline_new.py --input "/data/GRID/11B/*.dat" --output "./output"
"""

import os
import sys
import glob
import argparse
import time
from typing import Dict, List, Any

import numpy as np
from astropy.io import fits
from astropy.time import Time

try:
    import grid_pipeline as gp
except ImportError:
    print("Warning: grid_pipeline module not available. Using mock implementation.")
    gp = None

from detectors_new import GRID11BDetectorNew
from detectors_new import GRID14BDetectorNew
from time_model import create_time_model
from pattern_api import (
    BulkIO,
    ElementWise,
    Aggregate,
    GroupBy,
    LookupTable,
    Classifier,
)


# ============================================================================
# Configuration (unchanged from pipeline.py)
# ============================================================================

class PipelineConfig:
    """Configuration for the GRID pre-pipeline."""

    def __init__(
        self,
        input_pattern: str = "*.dat",
        output_path: str = "./output",
        detector_type: str = "11B",
        processed_log: str = None,
    ):
        self.input_pattern = input_pattern
        self.output_path = output_path
        self.detector_type = detector_type
        self.processed_log = processed_log or os.path.join(
            output_path, 'log', 'processed_raw_data.log'
        )

    def get_unpacker_log(self) -> str:
        return os.path.join(self.output_path, 'log', 'processed_packets.log')

    def get_reconstructor_log(self) -> str:
        return os.path.join(self.output_path, 'log', 'processed_unpacked_data.log')

    def get_formatter_log(self) -> str:
        return os.path.join(self.output_path, 'log', 'processed_events.log')

    def get_spectrum_formatter_log(self) -> str:
        return os.path.join(self.output_path, 'log', 'processed_spectrum_events.log')


# ============================================================================
# Utility Functions (re-used from pipeline.py)
# ============================================================================

def find_unprocessed_files(path_pattern: str, processed_log: str) -> List[str]:
    """Find files matching pattern that haven't been processed yet."""
    processed_files = []
    if os.path.exists(processed_log):
        with open(processed_log, 'r') as f:
            processed_files = [line.strip() for line in f.readlines()]
    files = glob.glob(path_pattern)
    return sorted([f for f in files if f not in processed_files])


def record_processed_file(file_path: str, processed_log: str):
    """Record a file as processed in the log."""
    os.makedirs(os.path.dirname(processed_log), exist_ok=True)
    with open(processed_log, 'a') as f:
        f.write(file_path + '\n')


# ============================================================================
# FITS I/O helpers (same output format as pipeline.py)
# ============================================================================

def save_packets_to_fits(packets_all_info, output_path, filename):
    """Save extracted packets to a FITS file."""
    hdu_primary = fits.PrimaryHDU()
    all_hdus = [hdu_primary]

    for packet_type in packets_all_info:
        packet_utc = packets_all_info[packet_type][0]
        packet_timestamp = packets_all_info[packet_type][1]
        packets = packets_all_info[packet_type][2]
        packet_length = packets_all_info[packet_type][3]

        if not packets:
            packet_utc_arr = np.array([], dtype=np.int32)
            packet_timestamp_arr = np.array([], dtype=np.int64)
            packets_arr = np.array([], dtype=np.uint8).reshape(0, packet_length)
        else:
            packet_utc_arr = np.array(packet_utc, dtype=np.int32)
            packet_timestamp_arr = np.array(packet_timestamp, dtype=np.int64)
            packets_arr = np.frombuffer(
                b''.join(packets), dtype=np.uint8
            ).reshape(-1, packet_length)

        col_utc = fits.Column(name='UTC', format='J', unit='s', array=packet_utc_arr)
        col_ts = fits.Column(name='TIMESTAMP', format='K', array=packet_timestamp_arr)
        col_pkt = fits.Column(
            name='PACKET', format=f'{packet_length}B', array=packets_arr
        )
        hdu = fits.BinTableHDU.from_columns(
            [col_utc, col_ts, col_pkt], name=packet_type
        )
        all_hdus.append(hdu)

    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved: {save_path}")


def load_packets_from_fits(file_path: str) -> dict:
    """Load extracted packets from a FITS file."""
    packets_all_info = {}
    with fits.open(file_path) as hdul:
        for hdu in hdul:
            if hdu.name == 'PRIMARY':
                continue
            packet_type = hdu.name
            data = hdu.data
            if len(data) == 0:
                packets_all_info[packet_type] = [[], [], [], 0]
                continue
            utcs = data['UTC'].tolist()
            timestamps = (
                data['TIMESTAMP'].tolist()
                if 'TIMESTAMP' in data.columns.names else []
            )
            packets = [pkt.tobytes() for pkt in data['PACKET']]
            packet_length = len(packets[0]) if packets else 0
            packets_all_info[packet_type] = [utcs, timestamps, packets, packet_length]
    return packets_all_info


def save_unpacked_data(unpacked_data_all_info, output_path, filename):
    """Save unpacked data to a FITS file."""
    from pipeline import save_unpacked_data as _save
    _save(unpacked_data_all_info, output_path, filename)


def save_reconstructed_events(events, output_path, filename):
    """Save reconstructed events to a FITS file."""
    from pipeline import save_reconstructed_events as _save
    _save(events, output_path, filename)


def save_evt_data(all_hdus, output_path, filename):
    """Save EVT formatted data to a FITS file."""
    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved EVT file: {save_path}")


def save_spectrum_data(all_hdus, output_path, filename):
    """Save formatted spectrum-mode data to a FITS file."""
    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved SPEC file: {save_path}")


def load_energy_edges() -> np.ndarray:
    """Load energy bin edges."""
    edges_path = os.path.join(
        os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
        'src', 'G02_output_bound_v03.npy'
    )
    return np.load(edges_path)


def create_detector(detector_type: str):
    """Factory function to create detector instances."""
    if detector_type == '11B':
        return GRID11BDetectorNew()
    elif detector_type == '14B':
        return GRID14BDetectorNew()
    else:
        raise ValueError(f"Unknown detector type: {detector_type}")


# ============================================================================
# Pattern-API constants
# ============================================================================

CRYSTAL_FREQ = 99998665  # Crystal oscillator frequency (Hz)
T_REF_ISOT = '2018-01-01T00:00:00.000'


# ============================================================================
# Dataflow Pipeline — Pattern-API Implementation
# ============================================================================

class DataflowPipelineNew:
    """GRID Pre-Pipeline re-implemented with pattern APIs.

    Each ProcessNode's internal logic is expressed using ``ElementWise``,
    ``Aggregate``, ``GroupBy``, ``Classifier``, ``BulkIO``, and other
    pattern-API building blocks.
    """

    def __init__(self, config: PipelineConfig, mode: str = 'merged'):
        self.config = config
        self.detector = create_detector(config.detector_type)
        self.workflow = None
        self.mode = mode

    def build_workflow(self):
        """Build the merged dataflow workflow."""
        return self._build_merged_workflow()

    def _build_merged_workflow(self):
        if gp is None:
            raise RuntimeError(
                "grid_pipeline module not available. Cannot build workflow.\n"
                "Please build and install the grid_pipeline C++ extension."
            )

        self.workflow = gp.Workflow("grid-prepipeline-merged-new")
        wf_config = gp.WorkflowConfig()
        wf_config.execution_mode = "sequential"
        wf_config.metrics_enabled = True
        self.workflow.configure(wf_config)

        detector = self.detector
        output_path = self.config.output_path
        processed_log = self.config.processed_log

        # ================================================================
        # Stage 1: Packet Extraction
        #   Uses ProtocolParser via detector methods
        # ================================================================

        def file_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read raw data from file using BulkIO."""
            results = []
            for item in batch.data:
                file_path = item
                data_lvds = BulkIO.read(file_path, fmt='binary')
                results.append({
                    'file_path': file_path,
                    'data_lvds': data_lvds,
                })
            return gp.DataBatch(batch.id, results)

        file_reader = gp.ProcessNode("file_reader", file_reader_func)

        def lvds_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack LVDS packets using ProtocolParser."""
            results = []
            for item in batch.data:
                data_app = detector.find_and_unpack_lvds_packets(item['data_lvds'])
                results.append({
                    'file_path': item['file_path'],
                    'data_app': data_app,
                })
            return gp.DataBatch(batch.id, results)

        lvds_unpacker = gp.ProcessNode("lvds_unpacker", lvds_unpacker_func)

        def app_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack application-layer packets using ProtocolParser."""
            results = []
            for item in batch.data:
                data_frame = detector.find_and_unpack_app_packets(item['data_app'])
                results.append({
                    'file_path': item['file_path'],
                    'data_frame': data_frame,
                })
            return gp.DataBatch(batch.id, results)

        app_unpacker = gp.ProcessNode("app_unpacker", app_unpacker_func)

        def tte_classifier_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Classify TTE frames using ProtocolParser.parse_batch."""
            results = []
            for item in batch.data:
                valid_frame_data = item.get('valid_frame_data', {})
                detector.find_and_classify_tte_frames(
                    item['data_frame']['sci'], valid_frame_data
                )
                results.append({
                    'file_path': item['file_path'],
                    'data_frame': item['data_frame'],
                    'valid_frame_data': valid_frame_data,
                })
            return gp.DataBatch(batch.id, results)

        tte_classifier = gp.ProcessNode("tte_classifier", tte_classifier_func)

        def spec_classifier_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Classify SPEC frames using ProtocolParser.parse_batch."""
            results = []
            for item in batch.data:
                valid_frame_data = item['valid_frame_data']
                detector.find_and_classify_spec_frames(
                    item['data_frame']['sci'], valid_frame_data
                )
                results.append({
                    'file_path': item['file_path'],
                    'data_frame': item['data_frame'],
                    'valid_frame_data': valid_frame_data,
                })
            return gp.DataBatch(batch.id, results)

        spec_classifier = gp.ProcessNode("spec_classifier", spec_classifier_func)

        def hk_handler_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Handle HK frames using ProtocolParser.parse_batch."""
            results = []
            for item in batch.data:
                valid_frame_data = item['valid_frame_data']
                detector.find_and_handle_hk_frames(
                    item['data_frame']['hk'], valid_frame_data
                )
                results.append({
                    'file_path': item['file_path'],
                    'valid_frame_data': valid_frame_data,
                })
            return gp.DataBatch(batch.id, results)

        hk_handler = gp.ProcessNode("hk_handler", hk_handler_func)

        def packet_saver_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Save packets to FITS using BulkIO."""
            results = []
            for item in batch.data:
                file_path = item['file_path']
                basename = os.path.basename(file_path)
                base_name = basename.split('.')[0] if '.' in basename else basename
                output_filename = f"{detector.short_name}_pac_{base_name}.fits"
                save_packets_to_fits(
                    item['valid_frame_data'], output_path, output_filename
                )
                record_processed_file(file_path, processed_log)
                results.append({
                    'file_path': file_path,
                    'output_file': output_filename,
                    'packets': item['valid_frame_data'],
                })
            return gp.DataBatch(batch.id, results)

        packet_saver = gp.ProcessNode("packet_saver", packet_saver_func)

        # ── Bridge: Extract → Unpack ────────────────────────────────────

        def bridge_extract_to_unpack_func(batch: gp.DataBatch) -> gp.DataBatch:
            results = []
            for item in batch.data:
                results.append(os.path.join(output_path, item['output_file']))
            return gp.DataBatch(batch.id, results)

        bridge_extract_to_unpack = gp.ProcessNode(
            "bridge_extract_to_unpack", bridge_extract_to_unpack_func
        )

        # ================================================================
        # Stage 2: Data Unpacker
        #   Uses PacketDecoder via detector.unpack_packets
        # ================================================================

        unpacker_processed_log = self.config.get_unpacker_log()

        def packet_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read packets from FITS using BulkIO helpers."""
            results = []
            for item in batch.data:
                file_path = item
                packets_all_info = load_packets_from_fits(file_path)
                results.append({
                    'file_path': file_path,
                    'packets_all_info': packets_all_info,
                })
            return gp.DataBatch(batch.id, results)

        packet_reader = gp.ProcessNode("packet_reader", packet_reader_func)

        def event_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack EVENT packets using PacketDecoder."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked = item.get('unpacked_data_all_info', {})
                if 'EVENTS' in packets_all_info:
                    pkts = packets_all_info['EVENTS'][2]
                    if pkts:
                        unpacked['EVENTS'] = detector.unpack_packets('EVENTS', pkts)
                results.append({
                    'file_path': item['file_path'],
                    'packets_all_info': packets_all_info,
                    'unpacked_data_all_info': unpacked,
                })
            return gp.DataBatch(batch.id, results)

        event_unpacker = gp.ProcessNode("event_unpacker", event_unpacker_func)

        def spec_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack SPECTRA packets using PacketDecoder."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked = item['unpacked_data_all_info']
                if 'SPECTRA' in packets_all_info:
                    pkts = packets_all_info['SPECTRA'][2]
                    if pkts:
                        unpacked['SPECTRA'] = detector.unpack_packets('SPECTRA', pkts)
                results.append({
                    'file_path': item['file_path'],
                    'packets_all_info': packets_all_info,
                    'unpacked_data_all_info': unpacked,
                })
            return gp.DataBatch(batch.id, results)

        spec_unpacker = gp.ProcessNode("spec_unpacker", spec_unpacker_func)

        def hk_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack HOUSEKEEPING packets using PacketDecoder."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked = item['unpacked_data_all_info']
                if 'HOUSEKEEPING' in packets_all_info:
                    pkts = packets_all_info['HOUSEKEEPING'][2]
                    if pkts:
                        unpacked['HOUSEKEEPING'] = detector.unpack_packets(
                            'HOUSEKEEPING', pkts
                        )
                results.append({
                    'file_path': item['file_path'],
                    'unpacked_data_all_info': unpacked,
                })
            return gp.DataBatch(batch.id, results)

        hk_unpacker = gp.ProcessNode("hk_unpacker", hk_unpacker_func)

        def unpacked_data_saver_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Save unpacked data to FITS."""
            results = []
            for item in batch.data:
                file_path = item['file_path']
                basename = os.path.basename(file_path)
                if basename.startswith(f"{detector.short_name}_pac_"):
                    output_filename = basename.replace('_pac_', '_unp_')
                else:
                    base_name = basename.split('.')[0] if '.' in basename else basename
                    output_filename = f"{detector.short_name}_unp_{base_name}.fits"
                unpacked_output_path = os.path.join(output_path, 'unpacked_data')
                # Ensure empty EVENTS extension exists so downstream readers
                # (which expect an 'EVENTS' table) do not raise KeyError.
                u = item.get('unpacked_data_all_info', {})
                if 'EVENTS' not in u:
                    u['EVENTS'] = {
                        'UTC': ['J', 's', []],
                        'TIMESTAMP_REF': ['K', '', []],
                        'TIMESTAMP_OFFSET': ['J', '', []],
                        'CHANNEL': ['I', '', []],
                        'ADC_VALUE': ['I', '', []],
                    }
                save_unpacked_data(
                    u,
                    unpacked_output_path, output_filename,
                )
                record_processed_file(file_path, unpacker_processed_log)
                results.append({
                    'file_path': file_path,
                    'output_file': output_filename,
                    'unpacked_data': item['unpacked_data_all_info'],
                })
            return gp.DataBatch(batch.id, results)

        unpacked_data_saver = gp.ProcessNode(
            "unpacked_data_saver", unpacked_data_saver_func
        )

        # ── Bridge: Unpack → Reconstruct ────────────────────────────────

        def bridge_unpack_to_reconstruct_func(batch: gp.DataBatch) -> gp.DataBatch:
            results = []
            for item in batch.data:
                results.append(
                    os.path.join(output_path, 'unpacked_data', item['output_file'])
                )
            return gp.DataBatch(batch.id, results)

        bridge_unpack_to_reconstruct = gp.ProcessNode(
            "bridge_unpack_to_reconstruct", bridge_unpack_to_reconstruct_func
        )

        # ================================================================
        # Stage 3S: Spectrum Formatter (14B only)
        #   Uses detector.format_spectrum_data with Pattern APIs
        # ================================================================

        spectrum_processed_log = self.config.get_spectrum_formatter_log()
        spec_t_ref = Time(T_REF_ISOT, format='isot', scale='utc')
        spec_edges = load_energy_edges()

        def bridge_unpack_to_spectrum_func(batch: gp.DataBatch) -> gp.DataBatch:
            results = []
            for item in batch.data:
                results.append(
                    {
                        'file_path': item['file_path'],
                        'unpacked_output_file': item['output_file'],
                        'unpacked_file_path': os.path.join(
                            output_path, 'unpacked_data', item['output_file']
                        ),
                    }
                )
            return gp.DataBatch(batch.id, results)

        bridge_unpack_to_spectrum = gp.ProcessNode(
            "bridge_unpack_to_spectrum", bridge_unpack_to_spectrum_func
        )

        def spectrum_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read SPECTRA extension from unpacked FITS files."""
            results = []
            for item in batch.data:
                file_path = item['unpacked_file_path']
                if detector.short_name != '14B':
                    results.append({**item, 'skip': True})
                    continue

                with fits.open(file_path) as hdu_list:
                    if 'SPECTRA' not in hdu_list:
                        results.append({**item, 'skip': True})
                        continue

                    table = hdu_list['SPECTRA'].data
                    long_spectra = np.asarray(table['LONG_SPECTRA'])
                    short_spectra = np.asarray(table['SHORT_SPECTRA'])
                    if short_spectra.ndim == 2 and short_spectra.shape[1] == 160:
                        short_spectra = short_spectra.reshape(-1, 20, 8)

                    unpacked_spectra = {
                        'UTC': ['J', 's', np.asarray(table['UTC'])],
                        'CHANNEL': ['I', '', np.asarray(table['CHANNEL'])],
                        'LONG_SPECTRA': ['I', '', long_spectra],
                        'SHORT_SPECTRA': ['I', '', short_spectra],
                    }
                    results.append({**item, 'skip': False, 'unpacked_spectra': unpacked_spectra})

            return gp.DataBatch(batch.id, results)

        spectrum_reader = gp.ProcessNode("spectrum_reader", spectrum_reader_func)

        def spectrum_formatter_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Format 14B spectrum-mode data using detector pattern APIs."""
            results = []
            for item in batch.data:
                if item.get('skip', False):
                    results.append(item)
                    continue

                formatted = detector.format_spectrum_data(
                    unpacked_spectra=item['unpacked_spectra'],
                    energy_edges=spec_edges,
                    t_ref_unix=spec_t_ref.unix,
                )

                summary = formatted['summary']
                if summary['record_count'] > 0:
                    isot_min = Time(summary['utc_min'], format='unix', scale='utc').isot
                    isot_max = Time(summary['utc_max'], format='unix', scale='utc').isot
                    filename_time = (
                        isot_min[2:4] + isot_min[5:7] + isot_min[8:10]
                        + isot_min[11:13] + isot_min[14:16]
                        + '_'
                        + isot_max[2:4] + isot_max[5:7] + isot_max[8:10]
                        + isot_max[11:13] + isot_max[14:16]
                    )
                else:
                    filename_time = 'empty'

                output_file = f"{detector.short_name}_spec_{filename_time}_preliminary.fits"
                results.append({
                    **item,
                    'skip': False,
                    'spectrum_output_file': output_file,
                    'formatted_spectrum': formatted,
                })

            return gp.DataBatch(batch.id, results)

        spectrum_formatter = gp.ProcessNode(
            "spectrum_formatter", spectrum_formatter_func
        )

        def spectrum_writer_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Write formatted 14B spectrum-mode FITS files."""
            results = []
            for item in batch.data:
                if item.get('skip', False):
                    results.append({
                        'file_path': item['file_path'],
                        'output_file': item['unpacked_output_file'],
                    })
                    continue

                formatted = item['formatted_spectrum']
                summary = formatted['summary']

                header = fits.Header()
                header['DATE'] = Time.now().isot
                header['FILE_VER'] = 'PRELIMINARY'
                header['MISSION'] = 'GRID'
                header['CUBESAT'] = 'GRID-GROUND'
                header['OBS_MODE'] = 'SPECTRUM'
                header['DATE_REF'] = T_REF_ISOT
                header['DATE_OBS'] = Time(
                    summary['utc_min'], format='unix', scale='utc'
                ).isot
                header['DATE_END'] = Time(
                    summary['utc_max'], format='unix', scale='utc'
                ).isot

                all_hdus = [fits.PrimaryHDU(header=header)]

                eb = formatted['ebounds']
                hdu_ebounds = fits.BinTableHDU.from_columns([
                    fits.Column(name='Channel', format='I', array=eb['Channel']),
                    fits.Column(name='E_MIN', format='D', unit='keV', array=eb['E_MIN']),
                    fits.Column(name='E_MAX', format='D', unit='keV', array=eb['E_MAX']),
                ], name='EBOUNDS', header=header)
                all_hdus.append(hdu_ebounds)

                start = np.array([summary['utc_min'] - spec_t_ref.unix], dtype=np.float64)
                stop = np.array([summary['utc_max'] - spec_t_ref.unix], dtype=np.float64)
                hdu_gti = fits.BinTableHDU.from_columns([
                    fits.Column(name='START', format='D', unit='s', array=start),
                    fits.Column(name='STOP', format='D', unit='s', array=stop),
                ], name='GTI', header=header)
                all_hdus.append(hdu_gti)

                channel_rows = []
                for ch in detector.gagg_channels:
                    ch_data = formatted['per_channel'][ch]
                    long_spec = np.asarray(ch_data['LONG_SPECTRA'], dtype=np.int32)
                    short_spec = np.asarray(ch_data['SHORT_SPECTRA'], dtype=np.int32)
                    if short_spec.size == 0:
                        short_flat = np.zeros((0, 160), dtype=np.int32)
                    else:
                        short_flat = short_spec.reshape(short_spec.shape[0], 160)

                    hdu_spec = fits.BinTableHDU.from_columns([
                        fits.Column(name='TIME', format='D', unit='s', array=np.asarray(ch_data['TIME'], dtype=np.float64)),
                        fits.Column(name='LONG_SPECTRA', format='82J', array=long_spec, dim='(82)'),
                        fits.Column(name='SHORT_SPECTRA', format='160J', array=short_flat, dim='(8,20)'),
                    ], name=f'SPECTRUM{ch}', header=header)
                    all_hdus.append(hdu_spec)

                    channel_rows.append((
                        ch,
                        ch_data['RECORD_COUNT'],
                        ch_data['LONG_TOTAL'],
                        ch_data['SHORT_TOTAL'],
                    ))

                summary_arr = np.asarray(channel_rows, dtype=np.int32)
                hdu_summary = fits.BinTableHDU.from_columns([
                    fits.Column(name='CHANNEL', format='I', array=summary_arr[:, 0]),
                    fits.Column(name='N_RECORDS', format='J', array=summary_arr[:, 1]),
                    fits.Column(name='LONG_TOTAL', format='J', array=summary_arr[:, 2]),
                    fits.Column(name='SHORT_TOTAL', format='J', array=summary_arr[:, 3]),
                ], name='SPECTRUM_SUMMARY', header=header)
                all_hdus.append(hdu_summary)

                spec_output_path = os.path.join(output_path, 'spec_files')
                save_spectrum_data(
                    all_hdus, spec_output_path, item['spectrum_output_file']
                )
                record_processed_file(item['file_path'], spectrum_processed_log)
                results.append({
                    'file_path': item['file_path'],
                    'output_file': item['unpacked_output_file'],
                    'spectrum_output_file': item['spectrum_output_file'],
                })

            return gp.DataBatch(batch.id, results)

        spectrum_writer = gp.ProcessNode("spectrum_writer", spectrum_writer_func)

        # ================================================================
        # Stage 3: Event Reconstructor
        #   Uses Calibrator (via detector) + ElementWise + GroupBy + Aggregate
        # ================================================================

        reconstructor_processed_log = self.config.get_reconstructor_log()
        time_model = create_time_model(
            self.config.detector_type,
            default_crystal_freq=CRYSTAL_FREQ,
        )

        # GroupBy: partition events by channel
        channel_grouper = GroupBy(key_field='channels', key_values=[0, 1, 2, 3])

        # Aggregate: compute time range
        time_range_agg = Aggregate(reducers={
            'utc_min': ('utc_all', 'min'),
            'utc_max': ('utc_all', 'max'),
        })

        def ec_coef_loader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Load calibration coefficients using BulkIO."""
            detector.read_ec_coef()
            return batch

        ec_coef_loader = gp.ProcessNode("ec_coef_loader", ec_coef_loader_func)

        def event_data_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read unpacked event data from FITS."""
            results = []
            for item in batch.data:
                file_path = item
                with fits.open(file_path) as hdu_list:
                    events_hdu = hdu_list['EVENTS']
                    columns = set(events_hdu.columns.names)

                    def _optional_col(name: str):
                        if name in columns:
                            return np.array(events_hdu.data[name])
                        return np.array([])

                    results.append({
                        'file_path': file_path,
                        'utcs': np.array(events_hdu.data['UTC']),
                        'timestamp_refs': np.array(events_hdu.data['TIMESTAMP_REF']),
                        'timestamp_offsets': np.array(events_hdu.data['TIMESTAMP_OFFSET']),
                        'pps_counts': _optional_col('PPS_COUNT'),
                        'timestamp_packets': _optional_col('TIMESTAMP_PACKET'),
                        'event_timestamps': _optional_col('EVENT_TIMESTAMP'),
                        'channels': np.array(events_hdu.data['CHANNEL']),
                        'adc_values': np.array(events_hdu.data['ADC_VALUE']),
                    })
            return gp.DataBatch(batch.id, results)

        event_data_reader = gp.ProcessNode(
            "event_data_reader", event_data_reader_func
        )

        def utc_refiner_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Refine UTC timestamps via detector-specific time model."""
            results = []
            for item in batch.data:
                time_result = time_model.reconstruct(item)
                results.append({
                    'file_path': item['file_path'],
                    'utc_accurate': time_result.utc_accurate,
                    'time_model': time_result.model_name,
                    'time_diagnostics': time_result.diagnostics,
                    'channels': item['channels'],
                    'adc_values': item['adc_values'],
                })
            return gp.DataBatch(batch.id, results)

        utc_refiner = gp.ProcessNode("utc_refiner", utc_refiner_func)

        def adc_calibrator_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Calibrate ADC values using Calibrator."""
            results = []
            for item in batch.data:
                adc_calibrated = detector.calibrate_adc_vectorized(
                    item['adc_values'], item['channels']
                )
                results.append({
                    'file_path': item['file_path'],
                    'utc_accurate': item['utc_accurate'],
                    'channels': item['channels'],
                    'adc_values': item['adc_values'],
                    'adc_calibrated': adc_calibrated,
                })
            return gp.DataBatch(batch.id, results)

        adc_calibrator = gp.ProcessNode("adc_calibrator", adc_calibrator_func)

        def energy_converter_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Convert ADC to energy using Calibrator."""
            results = []
            for item in batch.data:
                energies = detector.adc_to_energy_vectorized(
                    item['adc_calibrated'], item['channels']
                )
                results.append({
                    'file_path': item['file_path'],
                    'utc_accurate': item['utc_accurate'],
                    'channels': item['channels'],
                    'adc_values': item['adc_values'],
                    'adc_calibrated': item['adc_calibrated'],
                    'energies': energies,
                })
            return gp.DataBatch(batch.id, results)

        energy_converter = gp.ProcessNode("energy_converter", energy_converter_func)

        def event_writer_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Group events by channel using GroupBy + Aggregate."""
            results = []
            for item in batch.data:
                # GroupBy: partition by channel
                data = {
                    'channels': item['channels'],
                    'utc_accurate': item['utc_accurate'],
                    'energies': item['energies'],
                    'adc_values': item['adc_values'],
                    'adc_calibrated': item['adc_calibrated'],
                }
                per_ch = channel_grouper.partition(data)

                events = []
                for ch in range(4):
                    ch_data = per_ch.get(ch, {
                        'utc_accurate': np.array([]),
                        'energies': np.array([]),
                        'adc_values': np.array([]),
                        'adc_calibrated': np.array([]),
                    })
                    events.append({
                        'UTC': ch_data['utc_accurate'],
                        'ENERGY': ch_data['energies'],
                        'ADC_VALUE': ch_data['adc_values'],
                        'ADC_CALIBRATED': ch_data['adc_calibrated'],
                    })

                # Aggregate: compute time range across all channels
                utc_all = np.concatenate([events[ch]['UTC'] for ch in range(4)])
                if len(utc_all) > 0:
                    summary = time_range_agg.compute({'utc_all': utc_all})
                    isot_min = Time(summary['utc_min'], format='unix', scale='utc').isot
                    isot_max = Time(summary['utc_max'], format='unix', scale='utc').isot
                    filename_time = (
                        isot_min[2:4] + isot_min[5:7] + isot_min[8:10]
                        + isot_min[11:13] + isot_min[14:16]
                        + '_'
                        + isot_max[2:4] + isot_max[5:7] + isot_max[8:10]
                        + isot_max[11:13] + isot_max[14:16]
                    )
                else:
                    filename_time = 'empty'

                save_filename = (
                    detector.short_name + '_tte_' + filename_time
                    + '_preliminary.fits'
                )
                results.append({
                    'file_path': item['file_path'],
                    'output_file': save_filename,
                    'events': events,
                })
            return gp.DataBatch(batch.id, results)

        event_writer = gp.ProcessNode("event_writer", event_writer_func)

        def event_saver_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Save reconstructed events to FITS."""
            results = []
            for item in batch.data:
                events_output_path = os.path.join(output_path, 'events')
                save_reconstructed_events(
                    item['events'], events_output_path, item['output_file']
                )
                record_processed_file(item['file_path'], reconstructor_processed_log)
                results.append({
                    'file_path': item['file_path'],
                    'output_file': item['output_file'],
                    'events': item['events'],
                })
            return gp.DataBatch(batch.id, results)

        event_saver = gp.ProcessNode("event_saver", event_saver_func)

        # ── Bridge: Reconstruct → Format ────────────────────────────────

        def bridge_reconstruct_to_format_func(batch: gp.DataBatch) -> gp.DataBatch:
            results = []
            for item in batch.data:
                results.append(
                    os.path.join(output_path, 'events', item['output_file'])
                )
            return gp.DataBatch(batch.id, results)

        bridge_reconstruct_to_format = gp.ProcessNode(
            "bridge_reconstruct_to_format", bridge_reconstruct_to_format_func
        )

        # ================================================================
        # Stage 4: File Formatter
        #   Uses Classifier + ElementWise + Aggregate + LookupTable
        # ================================================================

        formatter_processed_log = self.config.get_formatter_log()
        t_ref = Time(T_REF_ISOT, format='isot', scale='utc')
        edges = load_energy_edges()
        n_bins = len(edges) - 1

        # Classifier: bin energy values into PI channels
        pi_classifier = Classifier(bins=edges, n_bins=n_bins)

        # LookupTable: build EBOUNDS from energy edges
        ebounds_table = LookupTable(table=edges, method='edges')

        # ElementWise: compute relative time
        time_offset_op = ElementWise(
            func=lambda utc: utc - t_ref.unix,
            input_fields=['UTC'],
            output_field='TIME',
        )

        # Aggregate: compute time range for metadata
        metadata_agg = Aggregate(reducers={
            'utc_min': ('UTC', 'min'),
            'utc_max': ('UTC', 'max'),
        })

        def evt_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read per-channel events from reconstructed FITS."""
            results = []
            for item in batch.data:
                file_path = item
                events_dict = {}
                with fits.open(file_path) as hdu_list:
                    for ch in detector.gagg_channels:
                        ext_name = 'EVENTS' + str(ch)
                        events_dict[ch] = {
                            'UTC': hdu_list[ext_name].data['UTC'],
                            'ENERGY': hdu_list[ext_name].data['ENERGY'],
                        }
                results.append({
                    'file_path': file_path,
                    'events_dict': events_dict,
                })
            return gp.DataBatch(batch.id, results)

        evt_reader = gp.ProcessNode("evt_reader", evt_reader_func)

        def metadata_builder_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Build FITS header using Aggregate for time range."""
            results = []
            for item in batch.data:
                events_dict = item['events_dict']
                utc_all = np.concatenate([
                    events_dict[ch]['UTC'] for ch in detector.gagg_channels
                ])
                # If no events are present, skip metadata building for this file
                if utc_all.size == 0:
                    print(f"WARN: no events found in {item['file_path']}; skipping metadata_builder")
                    continue

                summary = metadata_agg.compute({'UTC': utc_all})

                header = fits.Header()
                header['DATE'] = Time.now().isot
                header['FILE_VER'] = 'PRELIMINARY'
                header['MISSION'] = 'GRID'
                header['CUBESAT'] = 'GRID-GROUND'
                header['DATE_OBS'] = Time(
                    summary['utc_min'], format='unix', scale='utc'
                ).isot
                header['DATE_END'] = Time(
                    summary['utc_max'], format='unix', scale='utc'
                ).isot
                header['DATE_REF'] = T_REF_ISOT

                results.append({
                    'file_path': item['file_path'],
                    'events_dict': events_dict,
                    'header': header,
                    'utc_min': summary['utc_min'],
                    'utc_max': summary['utc_max'],
                })
            return gp.DataBatch(batch.id, results)

        metadata_builder = gp.ProcessNode(
            "metadata_builder", metadata_builder_func
        )

        def ebounds_builder_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Create EBOUNDS extension using LookupTable."""
            results = []
            for item in batch.data:
                eb = ebounds_table.lookup()
                col0 = fits.Column(
                    name='Channel', format='I', array=eb['Channel']
                )
                col1 = fits.Column(
                    name='E_MIN', format='D', unit='keV', array=eb['E_MIN']
                )
                col2 = fits.Column(
                    name='E_MAX', format='D', unit='keV', array=eb['E_MAX']
                )
                hdu_ebounds = fits.BinTableHDU.from_columns(
                    [col0, col1, col2], name='EBOUNDS', header=item['header']
                )
                results.append({
                    'file_path': item['file_path'],
                    'events_dict': item['events_dict'],
                    'header': item['header'],
                    'utc_min': item['utc_min'],
                    'utc_max': item['utc_max'],
                    'hdu_ebounds': hdu_ebounds,
                })
            return gp.DataBatch(batch.id, results)

        ebounds_builder = gp.ProcessNode(
            "ebounds_builder", ebounds_builder_func
        )

        def gti_builder_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Create GTI extension using ElementWise for time offset."""
            results = []
            for item in batch.data:
                start = np.array([item['utc_min'] - t_ref.unix])
                stop = np.array([item['utc_max'] - t_ref.unix])
                col0 = fits.Column(
                    name='START', format='D', unit='s', array=start
                )
                col1 = fits.Column(
                    name='STOP', format='D', unit='s', array=stop
                )
                hdu_gti = fits.BinTableHDU.from_columns(
                    [col0, col1], name='GTI', header=item['header']
                )
                results.append({
                    'file_path': item['file_path'],
                    'events_dict': item['events_dict'],
                    'header': item['header'],
                    'hdu_ebounds': item['hdu_ebounds'],
                    'hdu_gti': hdu_gti,
                })
            return gp.DataBatch(batch.id, results)

        gti_builder = gp.ProcessNode("gti_builder", gti_builder_func)

        def events_formatter_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Format events using Classifier + ElementWise."""
            results = []
            for item in batch.data:
                hdu_events_list = []
                for ch in detector.gagg_channels:
                    ch_data = item['events_dict'][ch]

                    # ElementWise: relative time
                    time_offset_op.apply(ch_data)
                    t = ch_data['TIME']

                    # Classifier: PI binning
                    pi = pi_classifier.classify(ch_data['ENERGY'])

                    # Classifier: clamp + event type
                    pi, evt_type = pi_classifier.clamp_and_classify_events(pi)

                    n = len(t)
                    dead_time = np.ones(n) * 4

                    col0 = fits.Column(
                        name='TIME', format='D', unit='s', array=t
                    )
                    col1 = fits.Column(name='PI', format='I', array=pi)
                    col2 = fits.Column(
                        name='DEAD_TIME', format='B', unit='us',
                        array=dead_time,
                    )
                    col3 = fits.Column(
                        name='EVT_TYPE', format='B', array=evt_type
                    )
                    hdu_evt = fits.BinTableHDU.from_columns(
                        [col0, col1, col2, col3],
                        name='EVENTS' + str(ch),
                        header=item['header'],
                    )
                    hdu_events_list.append(hdu_evt)

                results.append({
                    'file_path': item['file_path'],
                    'hdu_ebounds': item['hdu_ebounds'],
                    'hdu_gti': item['hdu_gti'],
                    'hdu_events_list': hdu_events_list,
                })
            return gp.DataBatch(batch.id, results)

        events_formatter = gp.ProcessNode(
            "events_formatter", events_formatter_func
        )

        def evt_writer_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Assemble HDUs and write EVT FITS file."""
            results = []
            for item in batch.data:
                all_hdus = [fits.PrimaryHDU()]
                all_hdus.append(item['hdu_ebounds'])
                all_hdus.append(item['hdu_gti'])
                for hdu_evt in item['hdu_events_list']:
                    all_hdus.append(hdu_evt)
                input_basename = os.path.basename(item['file_path'])
                prefix_len = len(detector.short_name) + len('_tte_')
                save_filename = 'ground_test_evt_' + input_basename[prefix_len:]
                evt_output_path = os.path.join(output_path, 'evt_files')
                save_evt_data(all_hdus, evt_output_path, save_filename)
                record_processed_file(
                    item['file_path'], formatter_processed_log
                )
                results.append({
                    'file_path': item['file_path'],
                    'output_file': save_filename,
                })
            return gp.DataBatch(batch.id, results)

        evt_writer = gp.ProcessNode("evt_writer", evt_writer_func)

        # ================================================================
        # Build the unified workflow graph
        # ================================================================

        all_nodes = [
            # Stage 1
            file_reader, lvds_unpacker, app_unpacker,
            tte_classifier, spec_classifier, hk_handler, packet_saver,
            # Bridge 1
            bridge_extract_to_unpack,
            # Stage 2
            packet_reader, event_unpacker, spec_unpacker,
            hk_unpacker, unpacked_data_saver,
            # Spectrum branch (14B)
            bridge_unpack_to_spectrum, spectrum_reader,
            spectrum_formatter, spectrum_writer,
            # Bridge 2
            bridge_unpack_to_reconstruct,
            # Stage 3
            ec_coef_loader, event_data_reader, utc_refiner,
            adc_calibrator, energy_converter, event_writer, event_saver,
            # Bridge 3
            bridge_reconstruct_to_format,
            # Stage 4
            evt_reader, metadata_builder, ebounds_builder,
            gti_builder, events_formatter, evt_writer,
        ]
        for node in all_nodes:
            self.workflow.add_node(node)

        # Connect all nodes sequentially
        connections = [
            # Stage 1
            ("file_reader", "lvds_unpacker"),
            ("lvds_unpacker", "app_unpacker"),
            ("app_unpacker", "tte_classifier"),
            ("tte_classifier", "spec_classifier"),
            ("spec_classifier", "hk_handler"),
            ("hk_handler", "packet_saver"),
            # Bridge 1
            ("packet_saver", "bridge_extract_to_unpack"),
            # Stage 2
            ("bridge_extract_to_unpack", "packet_reader"),
            ("packet_reader", "event_unpacker"),
            ("event_unpacker", "spec_unpacker"),
            ("spec_unpacker", "hk_unpacker"),
            ("hk_unpacker", "unpacked_data_saver"),
            # Spectrum branch (from unpacked data)
            ("unpacked_data_saver", "bridge_unpack_to_spectrum"),
            ("bridge_unpack_to_spectrum", "spectrum_reader"),
            ("spectrum_reader", "spectrum_formatter"),
            ("spectrum_formatter", "spectrum_writer"),
            # Bridge 2
            ("spectrum_writer", "bridge_unpack_to_reconstruct"),
            # Stage 3
            ("bridge_unpack_to_reconstruct", "ec_coef_loader"),
            ("ec_coef_loader", "event_data_reader"),
            ("event_data_reader", "utc_refiner"),
            ("utc_refiner", "adc_calibrator"),
            ("adc_calibrator", "energy_converter"),
            ("energy_converter", "event_writer"),
            ("event_writer", "event_saver"),
            # Bridge 3
            ("event_saver", "bridge_reconstruct_to_format"),
            # Stage 4
            ("bridge_reconstruct_to_format", "evt_reader"),
            ("evt_reader", "metadata_builder"),
            ("metadata_builder", "ebounds_builder"),
            ("ebounds_builder", "gti_builder"),
            ("gti_builder", "events_formatter"),
            ("events_formatter", "evt_writer"),
        ]
        for src, dst in connections:
            self.workflow.connect(src, dst, gp.EdgeMode.STREAM)

        return self.workflow

    def run(self):
        """Execute the pipeline."""
        files = find_unprocessed_files(
            self.config.input_pattern, self.config.processed_log
        )
        if not files:
            print("No unprocessed files found.")
            return

        print(f"Found {len(files)} unprocessed files")

        try:
            workflow = self.build_workflow()
        except Exception as e:
            print(f"ERROR: Failed to build workflow: {e}")
            sys.exit(1)

        validation = workflow.validate()
        if not validation.valid:
            print(f"ERROR: Workflow validation failed: {validation.message}")
            sys.exit(1)

        try:
            plan = workflow.compile()
            print(f"Compiled workflow with {plan.num_stages} stages")
        except Exception as e:
            print(f"ERROR: Failed to compile workflow: {e}")
            sys.exit(1)

        try:
            executor = gp.StepByStepExecutor()
            result = executor.execute(workflow, files)
            if result.success:
                print(f"\nPipeline completed successfully!")
                print(f"Total processed: {result.total_processed}")
                print(f"Duration: {result.duration_seconds:.2f}s")
                timing_monitor = workflow.get_timing_monitor()
                if timing_monitor and timing_monitor.is_enabled():
                    timing_monitor.print_report()
            else:
                print(f"ERROR: Pipeline execution failed: {result.message}")
                sys.exit(1)
        except Exception as e:
            print(f"ERROR: Dataflow execution failed: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)


# ============================================================================
# Main Entry Point
# ============================================================================

def main():
    """Main entry point for the GRID pre-pipeline (pattern-API version)."""
    parser = argparse.ArgumentParser(
        description='GRID Pre-Pipeline (Pattern API)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example:
  %(prog)s --input "/data/GRID/11B/*.dat" --output "./output"
        """,
    )
    parser.add_argument('--input', '-i', type=str, default="*.dat",
                        help='Input file pattern (glob)')
    parser.add_argument('--output', '-o', type=str, default="./output",
                        help='Output directory')
    parser.add_argument('--detector', '-d', type=str, default="11B",
                        help='Detector type (default: 11B)')
    parser.add_argument('--log', type=str, default=None,
                        help='Path to processed files log')
    args = parser.parse_args()

    print("=" * 60)
    print("GRID Pre-Pipeline (Pattern API)")
    print("=" * 60)
    print(f"Input pattern: {args.input}")
    print(f"Output path:   {args.output}")
    print(f"Detector:      {args.detector}")
    print("=" * 60)

    config = PipelineConfig(
        input_pattern=args.input,
        output_path=args.output,
        detector_type=args.detector,
        processed_log=args.log,
    )

    pipeline = DataflowPipelineNew(config, mode='merged')
    pipeline.run()

    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
