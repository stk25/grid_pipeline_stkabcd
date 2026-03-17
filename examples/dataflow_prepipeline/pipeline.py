#!/usr/bin/env python3
"""
GRID Pre-Pipeline (Dataflow API)
================================

This module implements the GRID pre-pipeline using the dataflow Python frontend API.
It replicates the functionality of the original grid_pre_pipline using a declarative
pipeline style with multiple processing nodes.

Pipeline Structure:

Part 1 - Packet Extraction:
    read from file 
        --> ProcessNode (file_reader)
        --> ProcessNode (lvds_unpacker)
        --> ProcessNode (app_unpacker)
        --> ProcessNode (tte_classifier)
        --> ProcessNode (spec_classifier)
        --> ProcessNode (hk_handler)
        --> ProcessNode (packet_saver)
        --> save to FITS (packets)

Part 2 - Data Unpacker:
    read from FITS (packets)
        --> ProcessNode (event_unpacker)
        --> ProcessNode (spec_unpacker)
        --> ProcessNode (hk_unpacker)
        --> ProcessNode (unpacked_data_saver)
        --> save to FITS (unpacked data)

Part 3 - Event Reconstructor:
    read from FITS (unpacked data)
        --> ProcessNode (ec_coef_loader)
        --> ProcessNode (event_data_reader)
        --> ProcessNode (utc_refiner)
        --> ProcessNode (adc_calibrator)
        --> ProcessNode (energy_converter)
        --> ProcessNode (event_writer)
        --> ProcessNode (event_saver)
        --> save to FITS (reconstructed events)

Part 4 - File Formatter:
    read from FITS (reconstructed events)
        --> ProcessNode (evt_reader)
        --> ProcessNode (metadata_builder)
        --> ProcessNode (ebounds_builder)
        --> ProcessNode (gti_builder)
        --> ProcessNode (events_formatter)
        --> ProcessNode (evt_writer)
        --> save to FITS (EVT files)

Usage:
    python pipeline.py --input <path_pattern> --output <output_dir>

Example:
    python pipeline.py --input "/data/GRID/11B/*.dat" --output "./output"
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

# Add parent directory to path for grid_pipeline import
# sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'python'))

try:
    import grid_pipeline as gp
except ImportError:
    print("Warning: grid_pipeline module not available. Using mock implementation.")
    gp = None

from detectors_b import GRIDBDetectorNew
from detector_11b import GRID11BDetectorNew

# ============================================================================
# Configuration
# ============================================================================

class PipelineConfig:
    """Configuration for the GRID pre-pipeline."""
    
    def __init__(
        self,
        input_pattern: str = "*.dat",
        output_path: str = "./output",
        detector_type: str = "11B",
        processed_log: str = None
    ):
        self.input_pattern = input_pattern
        self.output_path = output_path
        self.detector_type = detector_type
        self.processed_log = processed_log or os.path.join(
            output_path, 'log', 'processed_raw_data.log'
        )
    
    def get_unpacker_log(self) -> str:
        """Get the processed log path for the unpacker pipeline."""
        log_dir = os.path.join(self.output_path, 'log')
        return os.path.join(log_dir, 'processed_packets.log')

    def get_reconstructor_log(self) -> str:
        """Get the processed log path for the reconstructor pipeline."""
        log_dir = os.path.join(self.output_path, 'log')
        return os.path.join(log_dir, 'processed_unpacked_data.log')

    def get_formatter_log(self) -> str:
        """Get the processed log path for the formatter pipeline."""
        log_dir = os.path.join(self.output_path, 'log')
        return os.path.join(log_dir, 'processed_events.log')


# ============================================================================
# Utility Functions
# ============================================================================

def find_unprocessed_files(path_pattern: str, processed_log: str) -> List[str]:
    """
    Find files matching pattern that haven't been processed yet.
    
    Args:
        path_pattern: Glob pattern for input files
        processed_log: Path to log file containing processed file paths
        
    Returns:
        List of unprocessed file paths
    """
    processed_files = []
    if os.path.exists(processed_log):
        with open(processed_log, 'r') as f:
            processed_files = [line.strip() for line in f.readlines()]
    
    files = glob.glob(path_pattern)
    unprocessed_files = sorted([f for f in files if f not in processed_files])
    return unprocessed_files


def record_processed_file(file_path: str, processed_log: str):
    """Record a file as processed in the log."""
    os.makedirs(os.path.dirname(processed_log), exist_ok=True)
    with open(processed_log, 'a') as f:
        f.write(file_path + '\n')


def load_packets_from_fits(
    file_path: str
) -> Dict[str, List]:
    """
    Load extracted packets from a FITS file.
    
    Args:
        file_path: Path to the FITS file containing packets
        
    Returns:
        dict with packet types as keys and [utcs, timestamps, packets, packet_length] as values
    """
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
            timestamps = data['TIMESTAMP'].tolist() if 'TIMESTAMP' in data.columns.names else []
            
            # Convert PACKET column to list of bytes
            packets = [pkt.tobytes() for pkt in data['PACKET']]
            packet_length = len(packets[0]) if packets else 0
            
            packets_all_info[packet_type] = [utcs, timestamps, packets, packet_length]
    
    return packets_all_info


def save_packets_to_fits(
    packets_all_info: Dict[str, List],
    output_path: str,
    filename: str
):
    """
    Save extracted packets to a FITS file.
    
    Args:
        packets_all_info: Dict with packet types as keys and 
                         [utcs, timestamps, packets, packet_length] as values
        output_path: Directory to save the FITS file
        filename: Output filename
    """
    hdu_primary = fits.PrimaryHDU()
    all_hdus = [hdu_primary]
    
    for packet_type in packets_all_info.keys():
        packet_utc = packets_all_info[packet_type][0]
        packet_timestamp = packets_all_info[packet_type][1]
        packets = packets_all_info[packet_type][2]
        packet_length = packets_all_info[packet_type][3]
        
        if len(packets) == 0:
            packet_utc = np.array([], dtype=np.int32)
            packet_timestamp = np.array([], dtype=np.int64)
            packets_arr = np.array([], dtype=np.uint8).reshape(0, packet_length)
        else:
            packet_utc = np.array(packet_utc, dtype=np.int32)
            packet_timestamp = np.array(packet_timestamp, dtype=np.int64)
            # Vectorized: concatenate all packet bytes and reshape in one operation
            # instead of creating N separate numpy arrays via np.frombuffer
            packets_arr = np.frombuffer(
                b''.join(packets), dtype=np.uint8
            ).reshape(-1, packet_length)
        
        column_utc = fits.Column(
            name='UTC', format='J', unit='s', array=packet_utc
        )
        column_timestamp = fits.Column(
            name='TIMESTAMP', format='K', array=packet_timestamp
        )
        column_packet = fits.Column(
            name='PACKET', format=f'{packet_length}B', array=packets_arr
        )
        
        hdu_packet = fits.BinTableHDU.from_columns(
            [column_utc, column_timestamp, column_packet],
            name=packet_type
        )
        all_hdus.append(hdu_packet)
    
    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved: {save_path}")


def save_unpacked_data(
    unpacked_data_all_info: Dict[str, Dict[str, List]],
    output_path: str,
    filename: str
):
    """
    Save unpacked data to a FITS file.
    
    Args:
        unpacked_data_all_info: Dict with packet types as keys and
                               field dicts as values. Each field is
                               {field_name: [format, unit, data_list]}
        output_path: Directory to save the FITS file
        filename: Output filename
    """
    hdu_primary = fits.PrimaryHDU()
    all_hdus = [hdu_primary]
    
    for data_type in unpacked_data_all_info.keys():
        all_columns = []
        for key in unpacked_data_all_info[data_type].keys():
            if key in ['LONG_SPECTRA', 'SHORT_SPECTRA']:
                # Special handling for spectrum arrays
                column = create_spectrum_column(
                    field_name=key,
                    data_type=data_type,
                    all_info=unpacked_data_all_info
                )
            else:
                # Regular scalar fields
                array_data = unpacked_data_all_info[data_type][key][2]
                array_data = np.array(array_data)
                # FITS format codes: J=signed 32-bit, K=signed 64-bit, I=signed 16/32-bit,
                # E=float32, D=float64. Map to NumPy dtypes for array creation.
                dtype_map = {
                    'J': np.int32, 'K': np.int64, 'I': np.int32,
                    'E': np.float32, 'D': np.float64
                }
                col_format = unpacked_data_all_info[data_type][key][0]
                dtype_t = dtype_map.get(col_format, np.float64)
                
                if len(array_data) == 0:
                    array_data = np.zeros((0,), dtype=dtype_t)
                
                column = fits.Column(
                    name=key,
                    format=col_format,
                    unit=unpacked_data_all_info[data_type][key][1],
                    array=array_data
                )
            all_columns.append(column)
        
        if len(all_columns) == 0:
            continue
        
        hdu_unpacked_data = fits.BinTableHDU.from_columns(
            all_columns, name=data_type
        )
        all_hdus.append(hdu_unpacked_data)
    
    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved unpacked data: {save_path}")


def save_reconstructed_events(
    events: List[Dict[str, List]],
    output_path: str,
    filename: str
):
    """
    Save reconstructed events to a FITS file.
    
    Events are organized per channel (0-3), each channel stored as a
    separate FITS binary table extension (EVENTS0, EVENTS1, EVENTS2, EVENTS3).
    
    This matches the output format of the original event_reconstructor.py.
    
    Args:
        events: List of 4 dicts (one per channel), each containing:
                'UTC' (list of float), 'ENERGY' (list of float),
                'ADC_VALUE' (list of int), 'ADC_CALIBRATED' (list of float)
        output_path: Directory to save the FITS file
        filename: Output filename
    """
    hdu_primary = fits.PrimaryHDU()
    all_hdus = [hdu_primary]
    
    for channel in range(4):
        column_utc = fits.Column(
            name='UTC', format='D', unit='s',
            array=events[channel]['UTC']
        )
        column_energy = fits.Column(
            name='ENERGY', format='D', unit='keV',
            array=events[channel]['ENERGY']
        )
        column_adc_value = fits.Column(
            name='ADC_VALUE', format='I',
            array=events[channel]['ADC_VALUE']
        )
        column_adc_calibrated = fits.Column(
            name='ADC_CALIBRATED', format='D',
            array=events[channel]['ADC_CALIBRATED']
        )
        hdu_events = fits.BinTableHDU.from_columns(
            [column_utc, column_energy, column_adc_value, column_adc_calibrated],
            name='EVENTS' + str(channel)
        )
        all_hdus.append(hdu_events)
    
    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved reconstructed events: {save_path}")


def load_energy_edges() -> np.ndarray:
    """
    Load energy bin edges from the G02_output_bound_v03.npy file.
    
    Returns:
        numpy array of energy bin edges (keV)
    """
    edges_path = os.path.join(
        os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
        'src', 'G02_output_bound_v03.npy'
    )
    return np.load(edges_path)


def save_evt_data(
    all_hdus: list,
    output_path: str,
    filename: str
):
    """
    Save EVT formatted data to a FITS file.
    
    The HDU list is expected to contain:
    - PrimaryHDU
    - EBOUNDS extension (energy bin edges)
    - GTI extension (good time intervals)
    - EVENTS0-N extensions (per-channel formatted events)
    
    Args:
        all_hdus: List of FITS HDUs to write
        output_path: Directory to save the FITS file
        filename: Output filename
    """
    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved EVT file: {save_path}")


def create_spectrum_column(
    field_name: str,
    data_type: str,
    all_info: Dict[str, Dict[str, List]]
) -> fits.Column:
    """
    Create a FITS column for spectrum data (LONG_SPECTRA or SHORT_SPECTRA).
    
    Args:
        field_name: 'LONG_SPECTRA' or 'SHORT_SPECTRA'
        data_type: The packet type key in all_info
        all_info: Full unpacked data structure
        
    Returns:
        fits.Column object for the spectrum data
    """
    base_format = all_info[data_type][field_name][0]
    unit = all_info[data_type][field_name][1]
    data = all_info[data_type][field_name][2]
    
    data = np.array(data)
    
    if len(data) == 0:
        # Empty data: create empty column with correct shape
        if field_name == 'LONG_SPECTRA':
            n_channels = 82
            col = fits.Column(
                name=field_name,
                format=f'{n_channels}{base_format}',
                unit=unit,
                array=np.zeros((0, n_channels), dtype=np.int32)
            )
        elif field_name == 'SHORT_SPECTRA':
            total_elements = 160  # 20x8
            col = fits.Column(
                name=field_name,
                format=f'{total_elements}{base_format}',
                unit=unit,
                array=np.zeros((0, total_elements), dtype=np.int32)
            )
        return col
    
    if field_name == 'LONG_SPECTRA':
        n_rows, n_channels = data.shape
        col = fits.Column(
            name=field_name,
            format=f'{n_channels}{base_format}',
            unit=unit,
            array=data,
            dim=f'({n_channels})'
        )
    elif field_name == 'SHORT_SPECTRA':
        n_rows, dim1, dim2 = data.shape
        total_elements = dim1 * dim2
        data_reshaped = data.reshape(n_rows, total_elements)
        col = fits.Column(
            name=field_name,
            format=f'{total_elements}{base_format}',
            unit=unit,
            array=data_reshaped,
            dim=f'({dim2}, {dim1})'  # FITS dimension order is reversed
        )
    
    return col


def create_detector(detector_type: str) -> GRIDBDetectorNew:
    """
    Factory function to create detector instances.
    
    Args:
        detector_type: Type of detector ('11B', 'ground', etc.)
        
    Returns:
        Detector instance
    """
    if detector_type == '11B':
        return GRID11BDetectorNew()
    else:
        raise ValueError(f"Unknown detector type: {detector_type}")


# ============================================================================
# Dataflow Pipeline Implementation
# ============================================================================

class DataflowPipeline:
    """
    GRID Pre-Pipeline using the dataflow API.
    
    This class implements the pipeline with multiple ProcessNodes,
    supporting packet extraction, data unpacking, and event reconstruction modes.
    """
    
    def __init__(self, config: PipelineConfig, mode: str = 'merged'):
        """
        Initialize the pipeline.
        
        Args:
            config: Pipeline configuration
            mode: Pipeline mode - runs all four stages in a single merged workflow
        """
        self.config = config
        self.detector = create_detector(config.detector_type)
        self.workflow = None
        self.mode = mode
        
    def build_workflow(self):
        """
        Build the merged dataflow workflow containing all four pipeline stages.
        """
        return self._build_merged_workflow()
    
    def _build_merged_workflow(self):
        """
        Build a single merged dataflow workflow containing all nodes from
        the four pipeline stages (extract, unpack, reconstruct, format)
        connected in sequence.
        
        This consolidation is a preparatory step for future I/O optimizations
        that will eliminate intermediate file roundtrips by passing data
        directly in memory between stages. Currently, inter-stage data still
        flows through intermediate FITS files (written by saver nodes and
        read by reader nodes), preserving the original processing logic.
        
        Stage connections via bridge nodes:
            packet_saver -> bridge_extract_to_unpack -> packet_reader
            unpacked_data_saver -> bridge_unpack_to_reconstruct -> ec_coef_loader
            event_saver -> bridge_reconstruct_to_format -> evt_reader
        """
        if gp is None:
            raise RuntimeError(
                "grid_pipeline module not available. Cannot build workflow.\n"
                "Please build and install the grid_pipeline C++ extension using:\n"
                "  pip install .\n"
                "from the repository root directory."
            )
        
        self.workflow = gp.Workflow("grid-prepipeline-merged")
        
        # Configure workflow
        wf_config = gp.WorkflowConfig()
        wf_config.execution_mode = "sequential"
        wf_config.metrics_enabled = True
        self.workflow.configure(wf_config)
        
        # Capture references for closures
        detector = self.detector
        output_path = self.config.output_path
        processed_log = self.config.processed_log
        
        # ================================================================
        # Stage 1: Packet Extraction
        # ================================================================
        
        # Node: file_reader
        def file_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read raw data from file."""
            results = []
            for item in batch.data:
                file_path = item
                try:
                    with open(file_path, 'rb') as f:
                        data_lvds = f.read()
                    results.append({
                        'file_path': file_path,
                        'data_lvds': data_lvds
                    })
                except Exception as e:
                    print(f"ERROR in file_reader for file {file_path}: {e}", file=sys.stderr)
                    raise
            return gp.DataBatch(batch.id, results)
        
        file_reader = gp.ProcessNode("file_reader", file_reader_func)
        
        # Node: lvds_unpacker
        def lvds_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack LVDS packets from raw data."""
            results = []
            for item in batch.data:
                try:
                    data_app = detector.find_and_unpack_lvds_packets(item['data_lvds'])
                    results.append({
                        'file_path': item['file_path'],
                        'data_app': data_app
                    })
                except Exception as e:
                    print(f"ERROR in lvds_unpacker for file {item['file_path']}: {e}", file=sys.stderr)
                    raise
            return gp.DataBatch(batch.id, results)
        
        lvds_unpacker = gp.ProcessNode("lvds_unpacker", lvds_unpacker_func)
        
        # Node: app_unpacker
        def app_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack application layer packets."""
            results = []
            for item in batch.data:
                data_frame = detector.find_and_unpack_app_packets(item['data_app'])
                results.append({
                    'file_path': item['file_path'],
                    'data_frame': data_frame
                })
            return gp.DataBatch(batch.id, results)
        
        app_unpacker = gp.ProcessNode("app_unpacker", app_unpacker_func)
        
        # Node: tte_classifier
        def tte_classifier_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Classify TTE (event) frames."""
            results = []
            for item in batch.data:
                valid_frame_data = item.get('valid_frame_data', {})
                detector.find_and_classify_tte_frames(item['data_frame']['sci'], valid_frame_data)
                results.append({
                    'file_path': item['file_path'],
                    'data_frame': item['data_frame'],
                    'valid_frame_data': valid_frame_data
                })
            return gp.DataBatch(batch.id, results)
        
        tte_classifier = gp.ProcessNode("tte_classifier", tte_classifier_func)
        
        # Node: spec_classifier
        def spec_classifier_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Classify SPEC (spectra) frames."""
            results = []
            for item in batch.data:
                valid_frame_data = item['valid_frame_data']
                detector.find_and_classify_spec_frames(item['data_frame']['sci'], valid_frame_data)
                results.append({
                    'file_path': item['file_path'],
                    'data_frame': item['data_frame'],
                    'valid_frame_data': valid_frame_data
                })
            return gp.DataBatch(batch.id, results)
        
        spec_classifier = gp.ProcessNode("spec_classifier", spec_classifier_func)
        
        # Node: hk_handler
        def hk_handler_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Handle HK (housekeeping) frames."""
            results = []
            for item in batch.data:
                valid_frame_data = item['valid_frame_data']
                detector.find_and_handle_hk_frames(item['data_frame']['hk'], valid_frame_data)
                results.append({
                    'file_path': item['file_path'],
                    'valid_frame_data': valid_frame_data
                })
            return gp.DataBatch(batch.id, results)
        
        hk_handler = gp.ProcessNode("hk_handler", hk_handler_func)
        
        # Node: packet_saver
        def packet_saver_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Save extracted packet data to FITS file."""
            results = []
            for item in batch.data:
                valid_frame_data = item['valid_frame_data']
                file_path = item['file_path']
                basename = os.path.basename(file_path)
                base_name = basename.split('.')[0] if '.' in basename else basename
                output_filename = f"{detector.short_name}_pac_{base_name}.fits"
                save_packets_to_fits(valid_frame_data, output_path, output_filename)
                record_processed_file(file_path, processed_log)
                results.append({
                    'file_path': file_path,
                    'output_file': output_filename,
                    'packets': valid_frame_data
                })
            return gp.DataBatch(batch.id, results)
        
        packet_saver = gp.ProcessNode("packet_saver", packet_saver_func)
        
        # ================================================================
        # Bridge: Extract -> Unpack
        # Transforms packet_saver output dicts into file path strings
        # expected by packet_reader.
        # ================================================================
        
        def bridge_extract_to_unpack_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Bridge from extraction stage to unpacking stage.
            
            Converts packet_saver output (dict with output_file) into
            the full file path string expected by packet_reader.
            """
            results = []
            for item in batch.data:
                packet_fits_path = os.path.join(output_path, item['output_file'])
                results.append(packet_fits_path)
            return gp.DataBatch(batch.id, results)
        
        bridge_extract_to_unpack = gp.ProcessNode(
            "bridge_extract_to_unpack", bridge_extract_to_unpack_func
        )
        
        # ================================================================
        # Stage 2: Data Unpacker
        # ================================================================
        
        unpacker_processed_log = self.config.get_unpacker_log()
        
        # Node: packet_reader
        def packet_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read packet data from FITS file."""
            results = []
            for item in batch.data:
                file_path = item
                try:
                    packets_all_info = load_packets_from_fits(file_path)
                    results.append({
                        'file_path': file_path,
                        'packets_all_info': packets_all_info
                    })
                except Exception as e:
                    print(f"ERROR in packet_reader for file {file_path}: {e}", file=sys.stderr)
                    raise
            return gp.DataBatch(batch.id, results)
        
        packet_reader = gp.ProcessNode("packet_reader", packet_reader_func)
        
        # Node: event_unpacker
        def event_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack EVENT packets."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked_data_all_info = item.get('unpacked_data_all_info', {})
                if 'EVENTS' in packets_all_info:
                    packets = packets_all_info['EVENTS'][2]
                    if packets:
                        unpacked_data = detector.unpack_packets('EVENTS', packets)
                        unpacked_data_all_info['EVENTS'] = unpacked_data
                results.append({
                    'file_path': item['file_path'],
                    'packets_all_info': packets_all_info,
                    'unpacked_data_all_info': unpacked_data_all_info
                })
            return gp.DataBatch(batch.id, results)
        
        event_unpacker = gp.ProcessNode("event_unpacker", event_unpacker_func)
        
        # Node: spec_unpacker
        def spec_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack SPECTRA packets."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked_data_all_info = item['unpacked_data_all_info']
                if 'SPECTRA' in packets_all_info:
                    packets = packets_all_info['SPECTRA'][2]
                    if packets:
                        unpacked_data = detector.unpack_packets('SPECTRA', packets)
                        unpacked_data_all_info['SPECTRA'] = unpacked_data
                results.append({
                    'file_path': item['file_path'],
                    'packets_all_info': packets_all_info,
                    'unpacked_data_all_info': unpacked_data_all_info
                })
            return gp.DataBatch(batch.id, results)
        
        spec_unpacker = gp.ProcessNode("spec_unpacker", spec_unpacker_func)
        
        # Node: hk_unpacker
        def hk_unpacker_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack HOUSEKEEPING packets."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked_data_all_info = item['unpacked_data_all_info']
                if 'HOUSEKEEPING' in packets_all_info:
                    packets = packets_all_info['HOUSEKEEPING'][2]
                    if packets:
                        unpacked_data = detector.unpack_packets('HOUSEKEEPING', packets)
                        unpacked_data_all_info['HOUSEKEEPING'] = unpacked_data
                results.append({
                    'file_path': item['file_path'],
                    'unpacked_data_all_info': unpacked_data_all_info
                })
            return gp.DataBatch(batch.id, results)
        
        hk_unpacker = gp.ProcessNode("hk_unpacker", hk_unpacker_func)
        
        # Node: unpacked_data_saver
        def unpacked_data_saver_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Save unpacked data to FITS file."""
            results = []
            for item in batch.data:
                unpacked_data_all_info = item['unpacked_data_all_info']
                file_path = item['file_path']
                basename = os.path.basename(file_path)
                if basename.startswith(f"{detector.short_name}_pac_"):
                    output_filename = basename.replace('_pac_', '_unp_')
                else:
                    base_name = basename.split('.')[0] if '.' in basename else basename
                    output_filename = f"{detector.short_name}_unp_{base_name}.fits"
                unpacked_output_path = os.path.join(output_path, 'unpacked_data')
                save_unpacked_data(
                    unpacked_data_all_info, unpacked_output_path, output_filename
                )
                record_processed_file(file_path, unpacker_processed_log)
                results.append({
                    'file_path': file_path,
                    'output_file': output_filename,
                    'unpacked_data': unpacked_data_all_info
                })
            return gp.DataBatch(batch.id, results)
        
        unpacked_data_saver = gp.ProcessNode("unpacked_data_saver", unpacked_data_saver_func)
        
        # ================================================================
        # Bridge: Unpack -> Reconstruct
        # Transforms unpacked_data_saver output dicts into file path
        # strings expected by event_data_reader. Also triggers loading
        # of energy calibration coefficients.
        # ================================================================
        
        def bridge_unpack_to_reconstruct_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Bridge from unpacking stage to reconstruction stage.
            
            Converts unpacked_data_saver output (dict with output_file)
            into the full file path string expected by event_data_reader.
            """
            results = []
            for item in batch.data:
                unpacked_fits_path = os.path.join(
                    output_path, 'unpacked_data', item['output_file']
                )
                results.append(unpacked_fits_path)
            return gp.DataBatch(batch.id, results)
        
        bridge_unpack_to_reconstruct = gp.ProcessNode(
            "bridge_unpack_to_reconstruct", bridge_unpack_to_reconstruct_func
        )
        
        # ================================================================
        # Stage 3: Event Reconstructor
        # ================================================================
        
        reconstructor_processed_log = self.config.get_reconstructor_log()
        mean_value = 99998665  # Crystal oscillator frequency (Hz)
        
        # Node: ec_coef_loader
        def ec_coef_loader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Load energy calibration coefficients."""
            detector.read_ec_coef()
            return batch
        
        ec_coef_loader = gp.ProcessNode("ec_coef_loader", ec_coef_loader_func)
        
        # Node: event_data_reader
        def event_data_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read unpacked event data from FITS file."""
            results = []
            for item in batch.data:
                file_path = item
                try:
                    with fits.open(file_path) as hdu_list:
                        events_hdu = hdu_list['EVENTS']
                        utcs = np.array(events_hdu.data['UTC'])
                        timestamp_refs = np.array(events_hdu.data['TIMESTAMP_REF'])
                        timestamp_offsets = np.array(events_hdu.data['TIMESTAMP_OFFSET'])
                        channels = np.array(events_hdu.data['CHANNEL'])
                        adc_values = np.array(events_hdu.data['ADC_VALUE'])
                    results.append({
                        'file_path': file_path,
                        'utcs': utcs,
                        'timestamp_refs': timestamp_refs,
                        'timestamp_offsets': timestamp_offsets,
                        'channels': channels,
                        'adc_values': adc_values
                    })
                except Exception as e:
                    print(f"ERROR in event_data_reader for file {file_path}: {e}",
                          file=sys.stderr)
                    raise
            return gp.DataBatch(batch.id, results)
        
        event_data_reader = gp.ProcessNode("event_data_reader", event_data_reader_func)
        
        # Node: utc_refiner
        def utc_refiner_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Refine UTC timestamps using crystal oscillator frequency."""
            results = []
            for item in batch.data:
                utc_accurate = item['utcs'] + item['timestamp_offsets'] / mean_value
                results.append({
                    'file_path': item['file_path'],
                    'utc_accurate': utc_accurate,
                    'channels': item['channels'],
                    'adc_values': item['adc_values']
                })
            return gp.DataBatch(batch.id, results)
        
        utc_refiner = gp.ProcessNode("utc_refiner", utc_refiner_func)
        
        # Node: adc_calibrator
        def adc_calibrator_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Calibrate ADC values per channel using vectorized operations."""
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
                    'adc_calibrated': adc_calibrated
                })
            return gp.DataBatch(batch.id, results)
        
        adc_calibrator = gp.ProcessNode("adc_calibrator", adc_calibrator_func)
        
        # Node: energy_converter
        def energy_converter_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Convert calibrated ADC values to energy (keV)."""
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
                    'energies': energies
                })
            return gp.DataBatch(batch.id, results)
        
        energy_converter = gp.ProcessNode("energy_converter", energy_converter_func)
        
        # Node: event_writer
        def event_writer_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Group events by channel and generate filename."""
            from astropy.time import Time
            results = []
            for item in batch.data:
                channels_arr = item['channels']
                utc_arr = item['utc_accurate']
                energy_arr = item['energies']
                adc_arr = item['adc_values']
                adc_cal_arr = item['adc_calibrated']
                events = []
                for channel in range(4):
                    mask = channels_arr == channel
                    events.append({
                        'UTC': utc_arr[mask],
                        'ENERGY': energy_arr[mask],
                        'ADC_VALUE': adc_arr[mask],
                        'ADC_CALIBRATED': adc_cal_arr[mask]
                    })
                utc_all = np.concatenate([events[ch]['UTC'] for ch in range(4)])
                if len(utc_all) > 0:
                    isot_min = Time(np.min(utc_all), format='unix', scale='utc').isot
                    isot_max = Time(np.max(utc_all), format='unix', scale='utc').isot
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
                    'events': events
                })
            return gp.DataBatch(batch.id, results)
        
        event_writer = gp.ProcessNode("event_writer", event_writer_func)
        
        # Node: event_saver
        def event_saver_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Save reconstructed events to FITS file."""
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
                    'events': item['events']
                })
            return gp.DataBatch(batch.id, results)
        
        event_saver = gp.ProcessNode("event_saver", event_saver_func)
        
        # ================================================================
        # Bridge: Reconstruct -> Format
        # Transforms event_saver output dicts into file path strings
        # expected by evt_reader.
        # ================================================================
        
        def bridge_reconstruct_to_format_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Bridge from reconstruction stage to formatting stage.
            
            Converts event_saver output (dict with output_file) into
            the full file path string expected by evt_reader.
            """
            results = []
            for item in batch.data:
                events_fits_path = os.path.join(
                    output_path, 'events', item['output_file']
                )
                results.append(events_fits_path)
            return gp.DataBatch(batch.id, results)
        
        bridge_reconstruct_to_format = gp.ProcessNode(
            "bridge_reconstruct_to_format", bridge_reconstruct_to_format_func
        )
        
        # ================================================================
        # Stage 4: File Formatter
        # ================================================================
        
        formatter_processed_log = self.config.get_formatter_log()
        t_ref = Time('2018-01-01T00:00:00.000', format='isot', scale='utc')
        edges = load_energy_edges()
        
        # Node: evt_reader
        def evt_reader_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read per-channel UTC and ENERGY from reconstructed event FITS."""
            results = []
            for item in batch.data:
                file_path = item
                try:
                    events_dict = {}
                    with fits.open(file_path) as hdu_list:
                        for channel in detector.gagg_channels:
                            ext_name = 'EVENTS' + str(channel)
                            events_dict[channel] = {
                                'UTC': hdu_list[ext_name].data['UTC'],
                                'ENERGY': hdu_list[ext_name].data['ENERGY'],
                            }
                    results.append({
                        'file_path': file_path,
                        'events_dict': events_dict
                    })
                except Exception as e:
                    print(f"ERROR in evt_reader for file {file_path}: {e}",
                          file=sys.stderr)
                    raise
            return gp.DataBatch(batch.id, results)
        
        evt_reader = gp.ProcessNode("evt_reader", evt_reader_func)
        
        # Node: metadata_builder
        def metadata_builder_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Build standard FITS header with mission metadata and time range."""
            results = []
            for item in batch.data:
                events_dict = item['events_dict']
                utc_all = np.concatenate([
                    events_dict[ch]['UTC'] for ch in detector.gagg_channels
                ])
                utc_min = np.min(utc_all)
                utc_max = np.max(utc_all)
                header = fits.Header()
                header['DATE'] = Time.now().isot
                header['FILE_VER'] = 'PRELIMINARY'
                header['MISSION'] = 'GRID'
                header['CUBESAT'] = 'GRID-GROUND'
                header['DATE_OBS'] = Time(utc_min, format='unix', scale='utc').isot
                header['DATE_END'] = Time(utc_max, format='unix', scale='utc').isot
                header['DATE_REF'] = '2018-01-01T00:00:00.000'
                results.append({
                    'file_path': item['file_path'],
                    'events_dict': events_dict,
                    'header': header,
                    'utc_min': utc_min,
                    'utc_max': utc_max
                })
            return gp.DataBatch(batch.id, results)
        
        metadata_builder = gp.ProcessNode("metadata_builder", metadata_builder_func)
        
        # Node: ebounds_builder
        def ebounds_builder_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Create EBOUNDS extension with energy channel boundaries."""
            results = []
            for item in batch.data:
                col0 = fits.Column(
                    name='Channel', format='I',
                    array=np.arange(1, len(edges))
                )
                col1 = fits.Column(
                    name='E_MIN', format='D', unit='keV',
                    array=edges[:-1]
                )
                col2 = fits.Column(
                    name='E_MAX', format='D', unit='keV',
                    array=edges[1:]
                )
                hdu_ebounds = fits.BinTableHDU.from_columns(
                    [col0, col1, col2], name='EBOUNDS',
                    header=item['header']
                )
                results.append({
                    'file_path': item['file_path'],
                    'events_dict': item['events_dict'],
                    'header': item['header'],
                    'utc_min': item['utc_min'],
                    'utc_max': item['utc_max'],
                    'hdu_ebounds': hdu_ebounds
                })
            return gp.DataBatch(batch.id, results)
        
        ebounds_builder = gp.ProcessNode("ebounds_builder", ebounds_builder_func)
        
        # Node: gti_builder
        def gti_builder_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Create GTI extension with start/stop times relative to reference."""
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
                    'hdu_gti': hdu_gti
                })
            return gp.DataBatch(batch.id, results)
        
        gti_builder = gp.ProcessNode("gti_builder", gti_builder_func)
        
        # Node: events_formatter
        def events_formatter_func(batch: gp.DataBatch) -> gp.DataBatch:
            """Format per-channel events with PI binning, dead time, and event type."""
            N_bins = len(edges) - 1
            results = []
            for item in batch.data:
                hdu_events_list = []
                for channel in detector.gagg_channels:
                    channel_dict = item['events_dict'][channel]
                    t = np.array(channel_dict['UTC']) - t_ref.unix
                    pi = np.digitize(channel_dict['ENERGY'], edges)
                    n = len(t)
                    below_mask = pi <= 0
                    above_mask = pi >= N_bins + 1
                    e_type = np.ones(n)
                    e_type[below_mask] = 0
                    e_type[above_mask] = 2
                    pi[below_mask] = 1
                    pi[above_mask] = N_bins
                    dead_time = np.ones(n) * 4
                    col0 = fits.Column(
                        name='TIME', format='D', unit='s', array=t
                    )
                    col1 = fits.Column(
                        name='PI', format='I', array=pi
                    )
                    col2 = fits.Column(
                        name='DEAD_TIME', format='B', unit='us',
                        array=dead_time
                    )
                    col3 = fits.Column(
                        name='EVT_TYPE', format='B', array=e_type
                    )
                    hdu_evt = fits.BinTableHDU.from_columns(
                        [col0, col1, col2, col3],
                        name='EVENTS' + str(channel),
                        header=item['header']
                    )
                    hdu_events_list.append(hdu_evt)
                results.append({
                    'file_path': item['file_path'],
                    'hdu_ebounds': item['hdu_ebounds'],
                    'hdu_gti': item['hdu_gti'],
                    'hdu_events_list': hdu_events_list
                })
            return gp.DataBatch(batch.id, results)
        
        events_formatter = gp.ProcessNode("events_formatter", events_formatter_func)
        
        # Node: evt_writer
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
                record_processed_file(item['file_path'], formatter_processed_log)
                results.append({
                    'file_path': item['file_path'],
                    'output_file': save_filename
                })
            return gp.DataBatch(batch.id, results)
        
        evt_writer = gp.ProcessNode("evt_writer", evt_writer_func)
        
        # ================================================================
        # Build the unified workflow graph
        # ================================================================
        
        # Add all nodes
        all_nodes = [
            # Stage 1: Packet Extraction
            file_reader, lvds_unpacker, app_unpacker,
            tte_classifier, spec_classifier, hk_handler, packet_saver,
            # Bridge: Extract -> Unpack
            bridge_extract_to_unpack,
            # Stage 2: Data Unpacker
            packet_reader, event_unpacker, spec_unpacker,
            hk_unpacker, unpacked_data_saver,
            # Bridge: Unpack -> Reconstruct
            bridge_unpack_to_reconstruct,
            # Stage 3: Event Reconstructor
            ec_coef_loader, event_data_reader, utc_refiner,
            adc_calibrator, energy_converter, event_writer, event_saver,
            # Bridge: Reconstruct -> Format
            bridge_reconstruct_to_format,
            # Stage 4: File Formatter
            evt_reader, metadata_builder, ebounds_builder,
            gti_builder, events_formatter, evt_writer,
        ]
        for node in all_nodes:
            self.workflow.add_node(node)
        
        # Connect all nodes sequentially across all stages
        # Stage 1
        self.workflow.connect("file_reader", "lvds_unpacker", gp.EdgeMode.STREAM)
        self.workflow.connect("lvds_unpacker", "app_unpacker", gp.EdgeMode.STREAM)
        self.workflow.connect("app_unpacker", "tte_classifier", gp.EdgeMode.STREAM)
        self.workflow.connect("tte_classifier", "spec_classifier", gp.EdgeMode.STREAM)
        self.workflow.connect("spec_classifier", "hk_handler", gp.EdgeMode.STREAM)
        self.workflow.connect("hk_handler", "packet_saver", gp.EdgeMode.STREAM)
        # Bridge 1
        self.workflow.connect("packet_saver", "bridge_extract_to_unpack", gp.EdgeMode.STREAM)
        # Stage 2
        self.workflow.connect("bridge_extract_to_unpack", "packet_reader", gp.EdgeMode.STREAM)
        self.workflow.connect("packet_reader", "event_unpacker", gp.EdgeMode.STREAM)
        self.workflow.connect("event_unpacker", "spec_unpacker", gp.EdgeMode.STREAM)
        self.workflow.connect("spec_unpacker", "hk_unpacker", gp.EdgeMode.STREAM)
        self.workflow.connect("hk_unpacker", "unpacked_data_saver", gp.EdgeMode.STREAM)
        # Bridge 2
        self.workflow.connect("unpacked_data_saver", "bridge_unpack_to_reconstruct", gp.EdgeMode.STREAM)
        # Stage 3
        self.workflow.connect("bridge_unpack_to_reconstruct", "ec_coef_loader", gp.EdgeMode.STREAM)
        self.workflow.connect("ec_coef_loader", "event_data_reader", gp.EdgeMode.STREAM)
        self.workflow.connect("event_data_reader", "utc_refiner", gp.EdgeMode.STREAM)
        self.workflow.connect("utc_refiner", "adc_calibrator", gp.EdgeMode.STREAM)
        self.workflow.connect("adc_calibrator", "energy_converter", gp.EdgeMode.STREAM)
        self.workflow.connect("energy_converter", "event_writer", gp.EdgeMode.STREAM)
        self.workflow.connect("event_writer", "event_saver", gp.EdgeMode.STREAM)
        # Bridge 3
        self.workflow.connect("event_saver", "bridge_reconstruct_to_format", gp.EdgeMode.STREAM)
        # Stage 4
        self.workflow.connect("bridge_reconstruct_to_format", "evt_reader", gp.EdgeMode.STREAM)
        self.workflow.connect("evt_reader", "metadata_builder", gp.EdgeMode.STREAM)
        self.workflow.connect("metadata_builder", "ebounds_builder", gp.EdgeMode.STREAM)
        self.workflow.connect("ebounds_builder", "gti_builder", gp.EdgeMode.STREAM)
        self.workflow.connect("gti_builder", "events_formatter", gp.EdgeMode.STREAM)
        self.workflow.connect("events_formatter", "evt_writer", gp.EdgeMode.STREAM)
        
        return self.workflow
    
    def run(self):
        """
        Execute the pipeline using the dataflow API with StepByStepExecutor.
        
        The StepByStepExecutor performs sequential step-by-step execution of
        the workflow, processing each file through all nodes before moving to
        the next file.
        
        If the grid_pipeline module is not available or execution fails,
        the program will report the error and exit.
        """
        # Find unprocessed files
        files = find_unprocessed_files(
            self.config.input_pattern,
            self.config.processed_log
        )
        
        if not files:
            print("No unprocessed files found.")
            return
        
        print(f"Found {len(files)} unprocessed files")
        
        # Build workflow
        try:
            workflow = self.build_workflow()
        except Exception as e:
            print(f"ERROR: Failed to build workflow: {e}")
            sys.exit(1)
        
        # Validate workflow
        validation = workflow.validate()
        if not validation.valid:
            print(f"ERROR: Workflow validation failed: {validation.message}")
            sys.exit(1)
        
        # Compile workflow
        try:
            plan = workflow.compile()
            print(f"Compiled workflow with {plan.num_stages} stages")
        except Exception as e:
            print(f"ERROR: Failed to compile workflow: {e}")
            sys.exit(1)
        
        # Execute using StepByStepExecutor
        try:
            executor = gp.StepByStepExecutor()
            result = executor.execute(workflow, files)
            
            if result.success:
                print(f"\nPipeline completed successfully!")
                print(f"Total processed: {result.total_processed}")
                print(f"Duration: {result.duration_seconds:.2f}s")
                
                # Print node timing report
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
    """Main entry point for the GRID pre-pipeline."""
    parser = argparse.ArgumentParser(
        description='GRID Pre-Pipeline (Dataflow API)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example:
  %(prog)s --input "/data/GRID/11B/*.dat" --output "./output"
        """
    )
    
    parser.add_argument(
        '--input', '-i',
        type=str,
        default="*.dat",
        help='Input file pattern (glob pattern)'
    )
    
    parser.add_argument(
        '--output', '-o',
        type=str,
        default="./output",
        help='Output directory'
    )
    
    parser.add_argument(
        '--detector', '-d',
        type=str,
        default="11B",
        help='Detector type (default: 11B)'
    )
    
    parser.add_argument(
        '--log',
        type=str,
        default=None,
        help='Path to processed files log'
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("GRID Pre-Pipeline (Dataflow API)")
    print("=" * 60)
    print(f"Mode:          merged")
    print(f"Input pattern: {args.input}")
    print(f"Output path:   {args.output}")
    print(f"Detector:      {args.detector}")
    print("=" * 60)
    
    # Create configuration
    config = PipelineConfig(
        input_pattern=args.input,
        output_path=args.output,
        detector_type=args.detector,
        processed_log=args.log
    )
    
    # Create and run pipeline
    pipeline = DataflowPipeline(config, mode='merged')
    pipeline.run()
    
    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
